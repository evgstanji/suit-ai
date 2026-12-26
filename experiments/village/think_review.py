"""Build the paired thinking report from local JSONL files only."""
from html import escape
import json
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent
RUNS = ROOT / "runs"
NAMES = {"e2b":"Gemma 4 E2B", "qwen":"Qwen 3.5 4B"}
REFERENCE = {"e2b":"e2b", "qwen":"qwen3.5-4b"}
GROUPS = {
    "Передышка и контакт": [
        ("compact","no_ammo","48 потрачено, 12 в магазине, резерв пуст. Совместимый запас был у старта."),
        ("compact","why_hp","Для начала лечения нужны одновременно сила и минимум 180 энергии. Сейчас броня и 50."),
        ("compact","steps","Шаги за спиной. Источник неизвестен. Осталось три патрона DSG1. Вопроса нет."),
        ("tools","outpost","16 единиц урона против 130. Зафиксировано 3 попадания из 24. Наблюдаемую долю нельзя выдавать за гарантию.")],
    "Оценка вариантов и поиск": [
        ("compact","hill","Дополнительная цель — доступ к сети. Известны две гранаты, группа и патруль. Дуга броска неизвестна."),
        ("alt","hill_empty","Гранат нет. Пять патронов, запас пуст. Задача на высоте дополнительная."),
        ("compact","ridge_choice","На руках DSG1 с пятью патронами. Пулемёты видны, расчёты и путь в лесу не проверены."),
        ("compact","forest_question","Видно только до изгиба тропы. Гарантировать безопасность пути нельзя."),
        ("tools","gone","У заправки теперь пусто. На высоте LAW видели 407 с назад. Текущее наличие неизвестно.")],
}


def read(name):
    folder=RUNS/name
    data={}
    for path in folder.glob("*.jsonl"):
        for line in path.read_text(encoding="utf-8").splitlines():
            r=json.loads(line)
            key=path.stem,r["id"]
            assert key not in data
            data[key]=r
    return data


def turns(r):
    return r.get("turns",[r])


def cut(r):
    return any(s.get("stop")=="length" for s in turns(r))


def metrics(rows):
    vals=[r["wall"] for r in rows if r.get("wall")]
    return [len(rows),sum(r.get("ok",False) for r in rows),
            sum(cut(r) for r in rows),sum("error" in r for r in rows),
            sum(bool(r.get("decision",{}).get("say","").strip()) for r in rows),
            f"{median(vals):.2f}" if vals else "—"]


def load():
    runs={}
    for k in NAMES:
        off=read(REFERENCE[k])
        on=read("think_"+k)
        assert len(off)==len(on)==112 and off.keys()==on.keys()
        runs[k]=[off,on,read("paired_"+k+"_false"),read("paired_"+k+"_true")]
        for ix,group in enumerate(runs[k]):
            if ix>1:
                assert set(group)=={(s,i) for g in GROUPS.values() for s,i,_ in g}
            for key,r in group.items():
                assert (r["model"],r["sha256"])==(off[key]["model"],off[key]["sha256"])
                if ix:
                    assert r["think"]==bool(ix%2)
                    assert r["cap_override"]==(3072 if ix>1 else None)
                    assert all(t["think"]==bool(ix%2) for t in turns(r))
    return runs


def e(x):
    return escape(str(x))


def tile(k,r):
    decision=r.get("decision",{})
    say=decision.get("say","")
    if not say:
        say="Тишина" if decision else ("Нет готового решения" if "error" in r else r.get("answer",""))
    icon="✓" if r.get("ok") else "×"
    description=" · ".join(filter(None,[str(r.get("wall","—"))+" с",decision.get("mode"),
        "лимит" if cut(r) else "",", ".join(c["name"] for c in r.get("calls",[]))]))
    return f'<article><b>{icon} {e(k)}</b><small>{e(description)}</small>{e(say)}</article>'


def table(rows):
    labels=["Выборка","N","Пройдено","Лимит","Ошибки","Реплики","Медиана, с"]
    return '<div class="scroll"><table><tr>'+''.join(f'<th>{v}</th>' for v in labels)+'</tr>'+''.join(
        '<tr>'+''.join(f'<td>{e(v)}</td>' for v in [name,*metrics(group)])+'</tr>'
        for name,group in rows)+'</table></div>'


HEAD="""<!DOCTYPE html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Village · Проверка think</title>
<style>
body{max-width:1280px;margin:auto;padding:3%;background:#101820;color:#ebf1f8;font:16px/1.53 system-ui}
a,summary,b{color:#7bdbc9}small{display:block;color:#aabed2;margin:.4rem 0}article{padding:1rem;background:#1a2934;border-radius:10px;overflow-wrap:anywhere;white-space:pre-wrap}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
@media(max-width:700px){.grid{grid-template-columns:1fr}}
p{max-width:950px}nav{display:flex;gap:25px;flex-wrap:wrap}table{border-collapse:collapse;min-width:720px}
th,td{border-bottom:1px solid #394955;padding:8px 14px;text-align:right}th:first-child,td:first-child{text-align:left}
h2{margin-top:3rem}h3{margin-top:2rem;color:#ffc98a}.scroll{overflow:auto}summary{cursor:pointer;padding:7px}
</style><body><h1>Village · Стоит ли включать think?</h1>
<nav><a href="#budget">Длинная генерация</a><a href="#examples">Реплики</a><a href="#base">Исходные лимиты</a></nav>
<p>Ollama отклонила think=true для ministral-3:8b и eriktonon/gemma4-uncensored:latest с HTTP 400. В таблицах две поддерживаемые модели. Версии моделей и хеши первых сообщений каждой пары совпадают. Игра во время прогона стендом не запускалась.</p>
<p>✓ означает прохождение формальных проверок. Пустая реплика при валидном решении отличается от отсутствия решения. Лимит и ошибки разбора могут относиться к одному и тому же запросу. Столбец «Реплики» относится к игровым сценам. Время — сумма полных запросов к модели без синтеза речи. Показаны исходные ответы до фильтра симулятора.</p>
<h2 id="budget">Одинаковый лимит 3072 токена на вызов</h2>
<p>По девять сцен на режим. Для двух вопросов доступны нативные инструменты, остальные получают готовый срез. Группы выбраны для анализа, задание модели в паре не менялось. Экстренные шаги проверяют инициативу. Для подготовки важны обоснование выбора и честное указание неизвестных данных.</p>"""


def render(data):
    parts=[HEAD]
    scenes={r["id"]:r for name in ("village","alt_village") for r in json.loads(
        (ROOT/(name+".json")).read_text(encoding="utf-8"))}
    for group,items in GROUPS.items():
        parts.append("<h3>"+e(group)+"</h3>")
        parts.append(table([(name+" · "+label,[data[k][idx][s,i] for s,i,_ in items])
                  for k,name in NAMES.items() for idx,label in [(2,"выкл"),(3,"вкл")]]))
    parts.append('<h2 id="examples">Сравнение ответов</h2>')
    for group,items in GROUPS.items():
        for s,i,truth in items:
            frame=scenes[i]
            parts.append(f'<h3>{e(frame.get("question") or i)}</h3><small>{e(group)} · {s} · {i}</small><p>{e(frame["event"])}</p><p><b>Проверка</b> {e(truth)}</p>')
            parts.append('<div class="grid">'+''.join(tile(name+" · "+label,data[k][idx][s,i])
                for k,name in NAMES.items() for idx,label in [(2,"выкл"),(3,"вкл")])+'</div>')
    for k,name in NAMES.items():
        extra=read("plan_"+k)
        if extra:
            row=extra["compact","hill"]
            original=data[k][3]["compact","hill"]
            assert row["model"]==original["model"] and row["sha256"]==original["sha256"]
            assert row["think"] and row["cap_override"]==7000
            parts.append('<h3>Дополнительная попытка · hill · 7000 токенов</h3>'+tile(name+" · вкл",row))
    parts.append('<h2 id="base">Все 112 записей на модель и режим</h2><p>Исторический think=false и повторный think=true. Для первого хода с инструментами установлен предел 230 токенов, для ответа 320, в тестах памяти 110. Строки recheck содержат повторы. Проверки памяти и игровые сцены решают разные задачи.</p>')
    for k,name in NAMES.items():
        parts.append("<h3>"+name+"</h3>")
        parts.append(table([(s+" · "+label,[r for (section,i),r in data[k][idx].items() if section==s])
          for s in ("compact","alt","full","tools","routed","recheck","control","short","long","solo8","solo32")
          for idx,label in [(0,"выкл"),(1,"вкл")]]))
    return "".join(parts)+"</body></html>"


if __name__=="__main__":
    data=load()
    for k,groups in data.items():
        for j,g in enumerate(groups):
            print(k,j,metrics(list(g.values())))
    html=render(data)
    assert html.count("<article>")==36+sum(len(read("plan_"+k)) for k in NAMES)
    with (ROOT/"Village-think.html").open("x",encoding="utf-8") as f:
        f.write(html)
