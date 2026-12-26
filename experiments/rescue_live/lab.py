"""Experimental native Ollama tools + guarded report. No game controls."""

import json
import re
import statistics
import sys
import time
from pathlib import Path

import httpx

# Support direct script launches as well as python -m from the repository root.
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from experiments.rescue_proto.intent import rules
from experiments.rescue_proto.rescue import Suit, map_jammer
from experiments.rescue_proto.rescue_demo import ROOT

API = "http://127.0.0.1:11434"
LOG = ROOT / "Game.log"
SAMPLE = Path.home() / "Desktop" / "Game.log"
MODEL = "qwen3:0.6b"
TOOLS = {
    "jammer": "Где глушилка, как далеко до глушилки, статус глушилки",
    "mission": "Что делать дальше, какая текущая задача",
    "health": "Сколько здоровья, сколько HP осталось",
    "last_hit": "Откуда стреляют, сведения о последнем попадании",
    "watch_shells": "Попросили в будущем сообщить о патронах для дробовика",
    "recall_shells": "Где раньше видели патроны для дробовика",
    "cancel": "Отменить напоминание",
    "ignore": "Мат без вопроса, посторонняя речь, нет подходящего инструмента",
}
DEFS = [
    {
        "type": "function",
        "function": {
            "name": key,
            "description": desc,
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    }
    for key, desc in TOOLS.items()
]
PROMPT = "Ты модуль нанокостюма. Выбери ровно один инструмент. Ругань без вопроса — ignore. Вопрос с матом допустим."
REPORT = (
    "Сформулируй один короткий доклад на русском по данным датчика. "
    "Сохрани все числа, объект, неопределённость и смысл. Только эти факты. "
    "Никаких советов, обращений, Markdown или других чисел. До 15 слов."
)
CASES = [
    (439, "Где эта ебаная глушилка?", "jammer"),
    (439, "Костюм, сколько у меня здоровья?", "health"),
    (439, "Что мне сейчас делать?", "mission"),
    (439, "Костюм, увидишь патроны для дробовика — скажи.", "watch_shells"),
    (1554, "Откуда этот долбаеб стреляет?", "last_hit"),
    (1554, "Эээ, блять!", "ignore"),
    (9513, "Где мы видели патроны для дробовика?", "recall_shells"),
    (9608, "Что теперь делать?", "mission"),
    (9608, "Где глушилка?", "jammer"),
    (26905, "Сколько осталось хп?", "health"),
    (26905, "А-а-а, я съебываюсь!", "ignore"),
]


def api():
    return httpx.Client(base_url=API, trust_env=False, timeout=90)


def warm(c, model):
    if model not in (MODEL, "qwen3.5:0.8b", "gemma4:e2b-it-qat", "qwen3.5:4b"):
        raise ValueError(model)
    meta = c.post("/api/show", json={"model": model}).raise_for_status().json()
    if (
        meta.get("remote_host")
        or meta.get("remote_model")
        or "tools" not in meta.get("capabilities", [])
    ):
        raise ValueError("Нужна локальная модель с инструментами")
    chat(c, model, [])
    return next(
        (
            row["size_vram"]
            for row in c.get("/api/ps").json()["models"]
            if row["name"] == model
        ),
        0,
    )


def chat(c, model, messages, functions=False):
    data = {
        "model": model,
        "messages": messages,
        "stream": False,
        "think": False,
        "options": {"temperature": 0, "num_predict": 72, "num_ctx": 2048},
        "keep_alive": "30m",
    }
    if functions:
        data["tools"] = DEFS
    return c.post("/api/chat", json=data).raise_for_status().json().get("message", {})


def pick(c, model, text):
    msg = chat(
        c,
        model,
        [
            {"role": "system", "content": PROMPT},
            {"role": "user", "content": text[:300]},
        ],
        True,
    )
    calls = msg.get("tool_calls") or []
    if len(calls) != 1:
        return "invalid"
    fn = calls[0].get("function", {})
    name = fn.get("name")
    return name if name in TOOLS and not fn.get("arguments") else "invalid"


def generate(c, model, fact):
    return (
        chat(
            c,
            model,
            [{"role": "system", "content": REPORT}, {"role": "user", "content": fact}],
        )
        .get("content", "")
        .strip()
    )


def checked(name, fact, answer):
    # Conservative only. Reject omissions, invented numbers, bearings, extra advice.
    if not answer or len(answer) > 140 or len(answer.split()) > 19 or "\n" in answer:
        return False
    if re.findall(r"\d+", answer) != re.findall(r"\d+", fact):
        return False
    t = answer.lower().replace("ё", "е")
    if re.search(
        r"слева|справа|часов|впереди|сзади|совет|рекоменд|враг|безопас|найден|радус|процент|%|[{}<>*]|метр.*секунд|минус",
        t,
    ):
        return False
    if name == "health":
        return bool(
            re.fullmatch(
                r"(?:(?:последний )?замер )?(?:здоровья|здоровье|хп|hp)(?: игрока)?[ :—-]+\d+\.?",
                t,
            )
        )
    if name == "jammer" and "≈" in fact:
        return bool(
            "глушил" in t
            and re.search(r"≈|примерно|около|приблизительно|ориентировочно", t)
            and re.search(r"\d\s*м", t)
            and not re.search("уничтож|нет|отключ|не |баз", t)
        )
    if name in ("mission", "recall_shells", "jammer"):
        # A goal is not a completion event. Memory can be stale.
        return answer.strip() == fact.strip()
    if name == "last_hit" and "Турель" in fact and "последн" in t:
        return (
            "турел" in t
            and "направлен" in t
            and "неизвест" in t
            and bool(re.search(r"\d\s*м", t))
        )
    return False


def select(raw, text, explicit):
    base = rules(text)
    if not explicit:
        return (
            base
            if base in ("mission", "health", "jammer", "last_hit", "recall_shells")
            and raw == base
            else "ignore"
        )
    if base != "ignore":
        return base
    if raw in (
        "mission",
        "health",
        "jammer",
        "last_hit",
        "recall_shells",
    ) and re.search(
        r"\b(что|где|кто|откуда|куда|как|сколько|далеко|доложи|остаток|цель|задача|дальность)\b",
        text.lower(),
    ):
        return raw
    return "ignore"


def test(model):
    s = Suit(landmark=map_jammer(ROOT / "Game/Levels/rescue/level.pak"))
    rows = []
    with api() as c, SAMPLE.open(encoding="utf-8", errors="replace") as stream:
        print("model", model, "VRAM", warm(c, model), flush=True)
        for i, line in enumerate(stream, 1):
            s.feed(line)
            for n, text, expect in CASES:
                if n != i:
                    continue
                start = time.monotonic()
                raw = pick(c, model, text)
                tool = select(raw, text, True)
                fact = s.call(tool)
                took = round(time.monotonic() - start, 3)
                proposed = (
                    generate(c, model, fact)
                    if fact and tool not in ("watch_shells", "cancel")
                    else ""
                )
                ok = checked(tool, fact, proposed)
                row = {
                    "line": i,
                    "text": text,
                    "target": expect,
                    "raw": raw,
                    "tool": tool,
                    "fact": fact,
                    "generated": proposed,
                    "accepted": ok,
                    "first": took,
                    "wall": round(time.monotonic() - start, 3),
                }
                print(
                    i,
                    expect,
                    raw,
                    tool,
                    round(row["wall"], 2),
                    ok,
                    proposed[:140],
                    flush=True,
                )
                rows.append(row)
    if len(rows) != len(CASES):
        raise ValueError("Нужен исходный журнал Rescue")
    print(
        "raw",
        sum(x["raw"] == x["target"] for x in rows),
        "checked",
        sum(x["tool"] == x["target"] for x in rows),
        "accepted",
        sum(x["accepted"] for x in rows),
        "median",
        statistics.median(x["wall"] for x in rows if x["generated"]),
    )
    path = Path(__file__).parent / (
        model.replace(":", "_") + "-" + str(time.time_ns()) + ".json"
    )
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf8")


if __name__ == "__main__":
    test(sys.argv[1] if len(sys.argv) > 1 else MODEL)
