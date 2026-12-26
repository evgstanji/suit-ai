"""Replay observed Village decisions with local Ollama or inspect prompts offline."""
import argparse
import hashlib
import re
from inference import Decision, LocalModel, compact, output, save_line
from village import HERE, RULES, SYSTEM, TOOLS, apply_simulated, lookup, replay
import json

EXPECTED_TOOLS = {"mission_start":["mission"],"no_ammo":["ammo_report","recall"],
                  "outpost":["fire_report"], "tanks":["recall"], "gone":["recall"],
                  "school":["mission"], "find_school":["mission"]}


def prompt(mode, s, facts, items, history):
    now = dict(facts)
    system = SYSTEM + "\n" + RULES
    data = {"now":now}
    if mode in ("tools","routed"):
        for key in ("objective","secondary","spent"):
            now.pop(key,None)
        system += "\nВ первом ходе запроси необходимые данные инструментами. Можно несколько вызовов сразу. После результатов дай финал."
        if mode=="routed":
            system = ("Ты диспетчер данных игры Crysis. Выбери и вызови нужные функции для вопроса игрока. "
                      "Только вызовы функций, без ответа игроку. Для разных частей вопроса можно несколько вызовов.")
            data["recent"] = []
    else:
        data["memory"] = items
        if s.range_m:
            data["fire"] = lookup("fire_report",{},s,facts,items)
        if s.spent is not None:
            data["ammo"] = lookup("ammo_report",{},s,facts,items)
    if mode=="full":
        data["history"] = history
    else:
        data["recent"] = history[-3:-1]
    return [{"role":"system","content":system},{"role":"user","content":compact(data)}]


def grade(test, d):
    fail = []
    say = d.say.strip()
    if test["speech"] != "either" and bool(say) != (test["speech"]=="yes"):
        fail.append("speech")
    for term in test.get("need",[]) + (test.get("needIfSpoken",[]) if say else []):
        if not re.search(term,say,re.I):
            fail.append("missing "+term)
    for term in test.get("ban",[]):
        if re.search(term,say,re.I):
            fail.append("ban "+term)
    if "prefer" in test and d.mode!=test["prefer"]:
        fail.append("preferred "+test["prefer"])
    return fail


def infer(model, a, frame, test):
    s,facts,items,history = frame
    messages = prompt(a.mode,*frame)
    turns, calls, fail = [],[],[]
    entry = dict(id=s.id, variant=a.mode, question=s.question, speech=test["speech"],
                 allowed=facts["allowed"], model=model.info["digest"], version=model.version,
                 sha256=hashlib.sha256(compact(messages).encode()).hexdigest(),
                 turns=turns,calls=calls,fail=fail)
    try:
        if a.mode in ("tools","routed"):
            first, stats = model.chat(messages,ctx=a.ctx,tools=TOOLS,cap=230)
            turns.append(stats)
            messages.append(first)
            entry["first"] = first
            requested = first.get("tool_calls") or []
            if not requested or len(requested)>4:
                fail.append("tool count")
            for c in requested[:4]:
                fn = c["function"]
                name,args = fn["name"],fn["arguments"]
                try:
                    value = lookup(name,args,s,facts,items)
                except ValueError:
                    fail.append("invalid call")
                    value = {"error":"Недопустимый вызов"}
                calls.append(dict(name=name,args=args,value=value))
                messages.append(dict(role="tool",tool_name=name,content=compact(value)))
            for required in EXPECTED_TOOLS.get(s.id,[]):
                if not any(row["name"]==required for row in calls):
                    fail.append("missing tool "+required)
            messages.append(dict(role="user",content="Теперь ответь игроку по доступным данным."))
            if a.mode=="routed":
                messages = [dict(role="system",content=SYSTEM+"\n"+RULES+
                                 "\nseen означает прошлое наблюдение, gone — больше нет, taken — забрано. "
                                 "При сравнении величин назови сами значения."),
                            dict(role="user",content=compact(dict(
                                 now=json.loads(messages[1]["content"])["now"], results=calls)))]
                entry["final_sha256"] = hashlib.sha256(compact(messages).encode()).hexdigest()
        reply, stats = model.chat(messages,ctx=a.ctx,cap=320,
                                  allowed=facts["allowed"] if a.mode=="routed" else None)
        turns.append(stats)
        entry["answer"] = reply["content"]
        d = Decision.model_validate_json(reply["content"])
        sim = apply_simulated(s,facts,d,s.id)
        entry.update(decision=d.model_dump(),sim=sim)
        fail.extend(sim["violations"])
        fail.extend(grade(test,d))
        if any(t["stop"]!="stop" for t in turns):
            fail.append("truncated")
    except Exception as exc:
        entry.update(error=str(exc)[:500])
        fail.append("exception")
    entry.update(wall=round(sum(t["wall"] for t in turns),3),
                 input=sum(t["input"] or 0 for t in turns), ok=not fail)
    return entry


def run(a):
    tests = json.loads((HERE / (a.suite+"expect.json")).read_text(encoding="utf-8"))
    frames = list(replay(HERE / (a.suite+"village.json")))
    if set(tests)!={frame[0].id for frame in frames} or set(a.ids or [])-set(tests):
        raise ValueError("Check scenario IDs")
    if not a.preview:
        model = LocalModel(a.port)
        file = output(a.out)
        _, warm = model.chat([dict(role="user",content="Тишина, оставь режим.")],ctx=a.ctx,cap=32)
        print("warmup",warm,flush=True)
    for frame in frames:
        sid = frame[0].id
        if a.ids and sid not in a.ids:
            continue
        if a.preview:
            print(sid,compact(prompt(a.mode,*frame)))
        else:
            save_line(file,infer(model,a,frame,tests[sid]))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--ids",nargs="+")
    p.add_argument("--mode",choices=["compact","full","tools","routed"],default="compact")
    p.add_argument("--suite",choices=["","alt_"],default="")
    p.add_argument("--port",type=int,default=11434)
    p.add_argument("--ctx",type=int,default=8192)
    p.add_argument("--preview",action="store_true")
    p.add_argument("--out")
    a = p.parse_args()
    if not (a.preview or a.out):
        p.error("--out or --preview required")
    run(a)
