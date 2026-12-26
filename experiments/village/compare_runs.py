"""Compare two recorded runs from the Village suite."""
from pathlib import Path
import json,sys,statistics
root=Path(__file__).resolve().parent
dest=Path(sys.argv[1])
def read(d):
    return {f.stem:[json.loads(s) for s in f.read_text(encoding="utf-8").splitlines()] for f in d.glob("*.jsonl")}
old,new=read(root/"results"),read(dest)
def table(data):
    for k in ("compact","alt","full","tools","routed","recheck","short","long","control","solo8","solo32"):
        if k not in data:continue
        rows=data[k]
        if k=="compact":
            fixes={r["id"]:r for r in data.get("recheck",[])}
            rows=[fixes.get(r["id"],r) if "error" in r else r for r in rows]
        times=[r["wall"] for r in rows if r.get("wall")]
        print(k,len(rows),sum(r["ok"] for r in rows),round(statistics.median(times),3) if times else "-",sum(bool(r.get("calls")) for r in rows),sum("error" in r for r in rows))
    for k in ("single","raw","filtered","state","open"):
        print(k,sum(r["ok"] for r in data.get("control",[]) if r["variant"]==k))
for d in (old,new):table(d)
output=["# Village · Сравнение моделей","", "Слева прежняя 11.9B Q4_K_M, справа "+json.loads((dest/"model.json").read_text())["name"]+". Время до полного ответа в секундах. ✓ означает прохождение формальных проверок. Показаны исходные ответы до ограничителя. Повтор последних сцен идёт отдельно."]
def show(r):
    text=r.get("decision",{}).get("say",r.get("answer",r.get("error",""))) or "Тишина"
    return ("✓" if r["ok"] else "×")+" "+str(r.get("wall","—"))+" с · "+r.get("decision",{}).get("mode","")+" "+text.replace("|","/").replace("\n"," ")
for k,rows in new.items():
    output.extend(["","## "+k,"","| Сцена | 11.9B | E2B |","|---|---|---|"])
    for a,b in zip(old[k],rows,strict=True):
        assert a["id"]==b["id"] and a["sha256"]==b["sha256"]
        output.append(f'| {a["id"]} | {show(a)} | {show(b)} |')
assert sum(map(len,new.values()))==112
(dest/"comparison.md").open("x",encoding="utf-8").write("\n".join(output))
