"""Run all 112 Village checks, preserving original results."""
import argparse, sys, subprocess, json
from pathlib import Path
import inference

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--model", default="gemma4:e2b-it-qat")
    p.add_argument("--port",type=int,default=11434)
    p.add_argument("--out",default="runs/e2b")
    a=p.parse_args()
    base=Path(__file__).resolve().parent
    dest=Path(a.out).resolve()
    server=inference.LocalModel(a.port,a.model)
    print(server.info,server.version,flush=True)
    dest.mkdir(parents=True,exist_ok=False)
    (dest/"model.json").write_text(json.dumps(server.info),encoding="utf-8")
    original=inference.LocalModel
    inference.LocalModel=lambda port:original(port,a.model)
    import runpy
    ids=" --ids mission_start no_ammo outpost school tanks gone"
    jobs=[
    ("compact","runner",""),
    ("alt","runner","--suite alt_"),
    ("tools","runner","--mode tools"+ids),
    ("routed","runner","--mode routed"+ids),
    ("full","runner","--mode full --ids miss no_ammo why_hp outpost secondary steps mines school tanks gone fire"),
    ("recheck","runner","--ids find_school school tanks gone fire tank_credit"),
    ("control","control",""),
    ("short","stress","--levels 24:8192 80:8192 160:8192"),
    ("solo8","control","--variants single --seeds 17 --n 315 --ctx 8192"),
    ("long","stress","--levels 315:8192 640:16384 1290:32768 --positions early middle late"),
    ("solo32","control","--variants single --seeds 17 --n 1290 --ctx 32768")]
    for name,module,args in jobs:
        path=dest/(name+".jsonl")
        sys.argv=[module+".py",*args.split(),"--port",str(a.port),"--out",str(path)]
        runpy.run_module(module,run_name="__main__")
if __name__=="__main__":
    main()
