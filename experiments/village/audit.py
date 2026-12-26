"""Verify the bundled runs, prompt digests, raw tool results and main numbers offline."""
from collections import Counter
import hashlib
import json
from statistics import median

from control import sample
from inference import compact
from review import rows, LABELS
from runner import prompt
from stress import build
from village import HERE, replay, lookup


def digest(messages):
    return hashlib.sha256(compact(messages).encode()).hexdigest()


def audit():
    main = {f[0].id:f for f in replay()}
    alt = {f[0].id:f for f in replay(HERE/"alt_village.json")}
    counts = Counter()
    models = set()
    for name in list(LABELS)+["short","long","control","solo8","solo32"]:
        batch = rows(name)
        assert batch, name
        assert len({r["id"] for r in batch})==len(batch)
        for r in batch:
            models.add(r["model"])
            if name in LABELS:
                frame = (alt if name=="alt" else main)[r["id"]]
                messages = prompt(r["variant"],*frame)
                for c in r["calls"]:
                    assert lookup(c["name"],c["args"],*frame[:3])==c["value"]
            elif name in ["short","long"]:
                pos = r["position"]
                messages,code,other = build(r["n"],"middle" if pos=="filtered" else pos,
                                             r["seed"],"filtered" if pos=="filtered" else "raw")
            else:
                messages,code,other = sample(r["variant"],r["seed"],r["n"],r["position"])
            if name not in LABELS:
                assert r["expected"]==code and r["decoy"]==other
            assert digest(messages)==r["sha256"], (name,r["id"])
            counts[name]+=1
    assert len(models)==1
    print(sum(counts.values()),"records",dict(counts))
    baseline={r["id"]:r for r in rows("compact")}
    for r in rows("recheck"):
        if "error" in baseline[r["id"]]:
            baseline[r["id"]]=r
    assert set(baseline)==set(main)
    print("Baseline with retry")
    for group in ("all","question","auto","yes","no","either"):
        selected = [r for r in baseline.values() if group=="all" or
                    (group=="question" and r["question"]) or
                    (not r["question"] and group in ("auto",r["speech"]))]
        print(group, len(selected),"strict",sum(r["ok"] for r in selected),
              "except repeats",sum(all(x=="mode" and main[r["id"]][0].player.mode==r["decision"]["mode"]
              for x in r["fail"]) for r in selected),
              "say",sum(bool(r["decision"]["say"].strip()) for r in selected),
              "median",round(median(r["wall"] for r in selected),3))
    for name in ["tools","routed","full","alt"]:
        batch=rows(name)
        print(name,len(batch),"strict",sum(r["ok"] for r in batch),
              "calls",sum(bool(r["calls"]) for r in batch))
    for variant in ["single","raw","filtered","state","open"]:
        print(variant,sum(r["ok"] for r in rows("control") if r["variant"]==variant))


if __name__=="__main__":
    audit()
