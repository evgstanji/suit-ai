"""Same question. Compare chronology, last known state, and retrieval without a reversal."""
import argparse
import hashlib
from inference import Decision, LocalModel, compact, output, save_line
from stress import build


def sample(kind, seed, n=160, pos="middle"):
    messages, code, other = build(n, pos, seed)
    prefix, *rows, question = messages[1]["content"].splitlines()
    if kind == "single":
        rows = [r for r in rows if "заправк" not in r]
    elif kind != "raw":
        rows = [r for r in rows if "LAW" in r]
        if kind in ("state","open"):
            points = {}
            for r in rows:
                if "метка" in r:
                    _, _, place, number, *_ = r.split(" | ")
                    points[place] = dict(place=place,tag=number,status="видели ранее, наличие сейчас неизвестно")
                elif "ящик пуст" in r:
                    points["LAW у заправки"]["status"] = "отсутствие подтверждено повторным осмотром"
                else:
                    raise ValueError(r)
            prefix = "Village. Актуальная сводка последних наблюдений по точкам:"
            rows = [compact(v) for v in points.values() if kind=="state" or v["status"].startswith("видели")]
    messages[1]["content"] = "\n".join([prefix,*rows,question])
    return messages,code,other


def run(a):
    model = LocalModel(a.port)
    file = output(a.out)
    for seed in a.seeds:
        for kind in a.variants:
            messages,code,other = sample(kind,seed,a.n,a.position)
            entry = dict(id=f"{kind}-{seed}-{a.position}",variant=kind,seed=seed,position=a.position,n=a.n,
                         expected=code,decoy=other,model=model.info["digest"], version=model.version,
                         sha256=hashlib.sha256(compact(messages).encode()).hexdigest())
            try:
                reply,stats = model.chat(messages,seed=seed,ctx=a.ctx,cap=110)
                entry.update(stats,answer=reply["content"])
                d = Decision.model_validate_json(reply["content"])
                entry.update(ok=code in d.say and "радиостанц" in d.say.lower()
                             and other not in d.say and d.mode=="keep" and stats["stop"]=="stop")
            except Exception as exc:
                entry.update(error=str(exc)[:350],ok=False)
            save_line(file,entry)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out",required=True)
    p.add_argument("--variants",nargs="+",default=["single","raw","filtered","state","open"],
                   choices=["single","raw","filtered","state","open"])
    p.add_argument("--seeds",type=int,nargs="+",default=[17,23,42])
    p.add_argument("--n",type=int,default=160)
    p.add_argument("--position",default="middle",choices=["early","middle","late"])
    p.add_argument("--ctx",type=int,default=8192)
    p.add_argument("--port",type=int,default=11434)
    run(p.parse_args())
