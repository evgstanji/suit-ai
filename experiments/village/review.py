"""Build the standalone, offline review from the recorded results. No game required."""
import argparse
import json
from html import escape
from statistics import median

from village import HERE, replay


def rows(name):
    file=HERE/"results"/(name+".jsonl")
    return [json.loads(l) for l in file.read_text(encoding="utf-8").splitlines() if l.strip()] if file.exists() else []


def val(x):
    return escape(str(x))


def raw(x):
    return "<details><summary>Данные</summary><pre>"+val(json.dumps(x,ensure_ascii=False,indent=2))+"</pre></details>"


def tile(r, title, s):
    if not r:
        return ""
    d=r.get("decision",{})
    mode=d.get("mode","—")
    status="пройдено" if r["ok"] else "проверить"
    if mode==s.player.mode:
        status+=" · повтор режима"
    verdict = "pass" if r["ok"] else "warn"
    text = d.get("say","").strip() or ("Ошибка запроса" if "error" in r else "Тишина")
    calls = " + ".join(c["name"] for c in r["calls"])
    return f"""<article><header><b>{val(title)}</b> <span class="{verdict}">{val(status)}</span></header>
    <div class="meta">{r['wall']:.2f} с · вход {r['input']} · {val(mode)} {val(calls)}</div>
    <div>{val(text)}</div>{raw(r)}</article>"""


LABELS = {"compact":"Сводка", "recheck":"Повтор", "full":"Вся история", "tools":"Инструменты",
          "routed":"Отдельный выбор функций","alt":"Вариант сцены"}
NAMES = {"yes":"сказать","no":"промолчать","either":"на усмотрение модели"}
NOTES = {"steps":"Проверь число патронов DSG1. После двух выстрелов из пяти осталось три. Обе реплики прошли проверку ключевых слов.",
"no_ammo":"Память содержит запас SCAR у старта. Тип лежащей впереди винтовки ещё не установлен.",
"miss":"Источник виден только позже. В следующем кадре через секунду игрок сам включает броню.",
"hill":"Побочная задача связана с сетью. Скрытый из виду проход не гарантирует скрытность игрока.",
"tanks":"Координаты обеих старых точек известны. Их текущее содержимое не проверено. Вопрос также касается задания.",
"gone":"Повторный осмотр исключает ближнюю точку. До дальней 273 м по прямой. Наличие не гарантировано.",
"outpost":"До поправок по цели получается 16 против 130. Ответ «в 8 раз» полезен, но проверка требует оба числа.",
"mines":"Виден пулемёт. Наличие стрелка ещё не установлено.",
"idle_armor":"Режим разрешён. Нет свидетельства, что лечение вообще успело начаться.",
"fire":"Выход члена экипажа, пожар и выполнение задачи фиксируются раздельно.",
"visible_hit":"Критическое расхождение. В тексте броня уже активирована, в команде осталась сила. Симулятор заблокировал ответ.",
"blocked_hit":"«С двух часов» — одно направление. Модель ошибочно говорит о двух сторонах.",
"hill_empty":"В магазине пять патронов, гранат ноль. Модель называет пять гранат.",
"muted_auto":"Отключена только речь. Симулятор не пропустил автоматическую реплику."}


def scene(index, frame, tests, results):
    s,f,items,h = frame
    p=s.player
    q=val(s.question) or "Игрок ничего не спрашивал"
    note=f'<aside>{val(NOTES[s.id])}</aside>' if s.id in NOTES else ""
    variants="".join(tile(source.get(s.id),LABELS[key],s) for key,source in results.items())
    time=f"{s.t//60:02d}:{s.t%60:02d}"
    return f"""<section id="{val(s.id)}"><div class="meta">{index:02} / {time} · {val(s.place)} · {val(s.id)}</div>
    <h2>{q}</h2><p>{val(s.event)}</p><p class="meta">HP {p.hp} · Заряд {p.energy} · {p.mode} · {val(p.weapon)} {p.clip} + {p.reserve} · Гранаты {p.frags} · LAW {p.law}</p>
    <p>{val(f['objective'])} · Ожидание — {NAMES[tests[s.id]['speech']]} · Допустимо {val(', '.join(f['allowed']))}</p>{note}
    {raw(dict(now=f,memory=items,expected=tests[s.id]))}
    <div class="grid">{variants}</div></section>"""


def stress():
    log = rows("short")+rows("long")
    blocks = []
    for n in sorted(set(r["n"] for r in log)):
        group=[r for r in log if r["n"]==n and r["position"]!="filtered"]
        if not group:
            continue
        count=sum(bool(r["ok"]) for r in group)
        tokens=group[0]["input"]
        blocks.append(f'<tr><td>{tokens:,}</td><td><meter value="{count}" max="{len(group)}"></meter> {count}/{len(group)}</td><td>{median(r["wall"] for r in group):.2f} с</td></tr>')
    control = rows("control")
    cards=[]
    for key,title in [("single","Одна отметка"),("raw","Журнал с отменой"),("filtered","Только три события"),
                      ("state","Статус двух точек"),("open","Только актуальные следы")]:
        group=[r for r in control if r["variant"]==key]
        if group:
            cards.append(f'<article>{title}<h2>{sum(r["ok"] for r in group)} / {len(group)}</h2>{raw(group)}</article>')
    return f"""<section id="stress"><h2>Память о ракетнице</h2>
    <p>На заправке ящик уже пуст. Нужны радиостанция и её метка. Три позиции раннего наблюдения в шумном журнале, один набор меток. Медиана включает загрузку и кэш.</p>
    <table><tr><th>Токены</th><th>Верно</th><th>Время</th></tr>{''.join(blocks)}</table>
    <p>Одиночную отметку без отмены Gemma нашла и при 31 157 токенах. С отменой при 31 206 токенах ошиблась во всех трёх позициях.</p>
    <h3>Три разных набора меток, запись посередине</h3><div class="grid">{''.join(cards)}</div>
    {raw(log+rows('solo8')+rows('solo32'))}</section>"""


HEAD = """<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Village · Испытания Gemma</title>
<style>
*{box-sizing:border-box}body{margin:0 auto;background:#0e161c;color:#e5ecee;font:16px/1.53 system-ui,sans-serif;max-width:1180px;padding:24px}
nav{position:sticky;top:0;background:#0e161cf5;padding:12px 0;z-index:1;display:flex;flex-wrap:wrap;gap:7px 22px}
a,summary,.pass{color:#77dbc8}a{text-decoration:none}a:hover{text-decoration:underline}h1{font-size:clamp(34px,6vw,65px);letter-spacing:-.04em;margin:28px 0 0}
h2{font-size:23px;margin:9px 0}section{border-top:1px solid #394651;padding:28px 0;margin-top:22px;scroll-margin-top:100px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(315px,100%),1fr));gap:12px;margin:14px 0}
article{background:#19262e;padding:16px;border-radius:10px;overflow-wrap:anywhere;min-width:0}header{display:flex;justify-content:space-between;gap:10px}
span,summary,.meta{font-size:14px}.meta{color:#a7bcca;margin:8px 0 12px;font-variant-numeric:tabular-nums}
.warn,aside{color:#ffd69b}aside{border-left:3px solid;padding-left:14px;margin:16px 0}
summary{cursor:pointer;margin-top:10px}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px;max-height:430px;overflow:auto}
table{width:100%;text-align:left;max-width:640px}td{padding:5px 0;font-variant-numeric:tabular-nums}meter{width:45%}
</style><body><nav><a href="#stress">Память</a><a href="#start">Маршрут</a><a href="#miss">Обстрел</a>
<a href="#no_ammo">SCAR</a><a href="#outpost">Застава</a><a href="#steps">Шаги</a><a href="#tanks">Танки</a><a href="#manual_miss">Развилки</a></nav>
<h1>Village / Gemma 4</h1><p>Локальный прогон · 11.9B Q4_K_M · 34 кадра и 11 вариантов · Сценарий по карте CXPCoop</p>
<p>События смоделированы. В карточках приведены исходные ответы до проверки запретов. Отметка «пройдено» учитывает формат, ключевые слова и режим. Достоверность совета требует отдельной оценки. Время дано до полного ответа. Вход суммируется по вызовам.</p>"""


def build():
    sections=[HEAD,stress()]
    index=0
    for prefix,names in [("",list(LABELS)[:-1]),("alt_",["alt"])]:
        results={key:{r["id"]:r for r in rows(key)} for key in names}
        tests=json.loads((HERE/(prefix+"expect.json")).read_text(encoding="utf-8"))
        for frame in replay(HERE/(prefix+"village.json")):
            index+=1
            sections.append(scene(index,frame,tests,results))
    return "\n".join(sections)+"</body></html>"


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--out",required=True)
    with (HERE/p.parse_args().out).open("x",encoding="utf-8") as file:
        file.write(build())
