import json,statistics as st,collections as c
from pathlib import Path
def read(d):
 return {p.stem:{r['id']:r for r in map(json.loads,p.read_text(encoding="utf-8").splitlines())} for p in Path(d).glob("*.jsonl")}
ds={k:read(v) for k,v in zip(['gem','e2b','min','qwen'],['results','runs/e2b','runs/ministral','runs/qwen3.5-4b'])}
scene={r['id']:r for path in ('village.json','alt_village.json') for r in json.loads(Path(path).read_text(encoding="utf-8"))}

def say(r):return r.get("decision",{}).get("say","")
def mode(r):return r.get("decision",{}).get("mode","")
def base(d):return [d['recheck'].get(k,r) if r.get("error") else r for k,r in d['compact'].items()]
def passed(r):return all(f=="mode" and mode(r)==scene[r["id"]]["player"]["mode"] for f in r["fail"])

from html import escape as h
def report():
 out=['''<!DOCTYPE html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Village · четыре локальные модели</title><style>
body{max-width:1450px;margin:auto;padding:3%;background:#101820;color:#dfebec;font:16px/1.5 system-ui}a,b,summary{color:#7edbc7}nav{display:flex;flex-wrap:wrap;gap:12px;position:sticky;top:0;background:#101820;padding:10px 0}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(290px,100%),1fr));gap:10px}article{padding:14px;background:#1a2934;border-radius:8px;overflow-wrap:anywhere}
small{display:block;color:#a6bbc9;margin:6px 0}section{border-top:1px solid #465763;margin:25px 0;padding-top:12px;scroll-margin-top:100px}
.warn{color:#ffcb8e}table{border-collapse:collapse;min-width:780px}td,th{padding:9px;border-bottom:1px solid #354450;text-align:left}summary{cursor:pointer}pre{white-space:pre-wrap;max-height:300px;overflow:auto}p{max-width:920px}</style>
<h1>Village · четыре локальные модели</h1>
<p>448 записей, включая повторы и контрольные варианты. Совпадение хешей первых сообщений проверено для каждой строки. В карточках приведён исходный ответ до фильтра симулятора. Время включает все ходы до готовой реплики, без озвучки.</p>
<nav><a href="#metrics">Итоги</a><a href="#compact">Маршрут</a><a href="#alt">Развилки</a><a href="#tools">Функции</a><a href="#routed">Выбор функций</a><a href="#control">Память</a><a href="#long">Нагрузка</a></nav>
<section id="metrics"><h2>Первый кандидат для диалога — Ministral 3 8B</h2>
<p>Ministral даёт наиболее ровные формальные результаты на игровых задачах и с функциями. В compact она назвала нулевой остаток SCAR при 12 патронах и прошла проверку. На четырёх сценах ожидаемой тишины промолчала только однажды. На срочные сообщения пока лучше выделить отдельную игровую логику.</p>
<p>Qwen 3.5 4B стоит отдельно проверить с инструментами. На тех же шести вопросах компактный режим и отдельный выбор функций получили 0/6, общий запрос с функциями — 6/6. В последнем случае есть выдуманные объяснения. На подаче двух статусов LAW оценщик штрафует Qwen за номер отменённой метки, хотя она явно исключает её.</p>
<p>Основной маршрут учитывает единственный повтор find_school для старшей Gemma после HTTP 500. Остальные повторы вынесены отдельно. «Мягко» засчитывает повтор текущего режима при отсутствии других ошибок. Медиана compact у Qwen включает 33 пустых реплики. Нельзя считать её временем диалога.</p>
<div style="overflow:auto"><table><tr><th>Модель</th><th>Строго / 34</th><th>Мягко / 34</th><th>Ответы / 17</th><th>Молчание / 4</th><th>Медиана compact</th><th>alt / 11</th><th>full / 11</th><th>tools / 6</th><th>routed / 6</th></tr>''']
 names=dict(gem="Gemma 11.9B",e2b="Gemma E2B",min="Ministral 3 8B",qwen="Qwen 3.5 4B")
 for k,d in ds.items():
  g=base(d)
  vals=[names[k],sum(r['ok'] for r in g),sum(map(passed,g)),sum(bool(say(r).strip()) for r in g if r['question']),sum(not say(r).strip() for r in g if r['speech']=='no'),str(round(st.median(r['wall'] for r in g),3))+' с']+[sum(r['ok'] for r in d[s].values()) for s in ['alt','full','tools','routed']]
  out.append('<tr>'+''.join('<td>'+str(v)+'</td>' for v in vals)+'</tr>')
 out.append('</table></div><p>Длинные журналы различаются после токенизации. На верхней ступени у Ministral в статистике входа только 16 387 токенов. У Ministral 6 обрывов JSON, у Qwen 12. Время и точность сравниваются только для этих сборок и подсказок.</p></section>')
 for s in ('compact','alt','tools','routed','full','recheck','control','short','long','solo8','solo32'):
  out.append(f'<section id="{s}"><h2>{s}</h2>')
  for i,orig in ds['gem'][s].items():
   item=scene.get(i,{})
   out.append('<h3>'+h(i)+' · '+h(item.get("question",""))+'</h3><p>'+h(item.get("event",""))+'</p>')
   if item:out.append('<small>'+h(str(item['player']))+'</small>')
   out.append('<div class="grid">')
   for k,d in ds.items():
    r=d[s][i]
    assert r['sha256']==orig['sha256']
    label='✓' if r['ok'] else '×'
    detail=' · '.join([str(r.get("wall","—"))+" с",str(r.get("input","—"))+" вх.",mode(r)]+[t['name'] for t in r.get("calls",[])])
    txt=(say(r) or "Тишина") if "decision" in r else r.get("answer",r.get("error",""))
    out.append(f'<article><b class="{"" if r["ok"] else "warn"}">{names[k]} {label}</b><small>{h(detail)}</small>{h(txt)}<details><summary>Данные</summary><pre>{h(json.dumps(r,ensure_ascii=False,indent=2))}</pre></details></article>')
   out.append('</div>')
  out.append('</section>')
 return '\n'.join(out)+'</html>'
if __name__=="__main__":
 content=report()
 assert content.count('<article>')==448
 with open("Village-4models.html","x",encoding="utf-8") as file:file.write(content)

