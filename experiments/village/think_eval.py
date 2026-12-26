"""Village runner with explicit thinking setting. Does not log reasoning text."""
import argparse
import json
import runpy
import sys
from pathlib import Path
import httpx
import inference


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model",required=True)
    p.add_argument("--port",type=int,default=11434)
    p.add_argument("--think",choices=["true","false"],default="true")
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--budget",type=int,help="Override generation cap for measured calls")
    p.add_argument("--focus",action="store_true",help="Short pressure and planning subset")
    p.add_argument("--plan",action="store_true",help="Only the Village hill planning question")
    a = p.parse_args()
    a.focus=a.focus or a.plan
    enabled = a.think=="true"
    try:
        model = inference.LocalModel(a.port,a.model)
    except StopIteration:
        p.error("Model not in local Ollama. Check the exact tag with ollama list.")
    except httpx.ConnectError:
        p.error("Cannot reach local Ollama. Check that the server is running and confirm --port.")
    if a.out.exists():
        p.error("Output already exists. Use a new --out path to keep previous measurements.")
    client = model.client
    meta = client.post("/api/show",json={"model":a.model}).raise_for_status().json()
    caps=meta.get("capabilities",[])
    print(a.model, caps,flush=True)
    original=client.post
    def send(url, **kw):
        if url=="/api/chat":
            body=kw["json"]
            body["think"]=enabled
            if a.budget and body["options"]["num_predict"]!=32:
                body["options"]["num_predict"]=a.budget
        r=original(url,**kw)
        if r.is_error:
            raise RuntimeError(f"Ollama {r.status_code}: {r.text[:300]}")
        return r
    client.post=send
    original_chat=model.chat
    def measured(*args,**kwargs):
        reply,stats=original_chat(*args,**kwargs)
        thought=reply.pop("thinking","") or ""
        stats.update(think=enabled,thinking_chars=len(thought),final_chars=len(reply.get("content","")))
        if thought:
            hidden[id(reply)]=(reply,thought)
        return reply,stats
    hidden={}
    def restore(messages,**kwargs):
        # Keep the original in-memory tool conversation for Ollama. Never persist thinking.
        payload=[dict(m,thinking=hidden[id(m)][1]) if id(m) in hidden else m for m in messages]
        hidden.clear()
        return measured(payload,**kwargs)
    def chat(messages,*args,**kw):
        if args:
            kw["ctx"]=args[0]
        return restore(messages,**kw)
    model.chat=chat
    try:
        _,warm=chat([{"role":"user","content":"Тишина, оставь режим."}],ctx=8192,cap=32)
    except RuntimeError as err:
        p.error(str(err))
    print("Probe", warm,flush=True)
    original_line=inference.save_line
    def save(path,row):
        row.update(think=enabled,cap_override=a.budget)
        original_line(path,row)
    inference.save_line=save
    inference.LocalModel=lambda port, model_name=None:model
    base_args=["--port",str(a.port)]
    if not a.focus:
        import run_all
        sys.argv=["run_all.py","--model",a.model,*base_args,"--out",str(a.out)]
        run_all.main()
    else:
        a.out.mkdir(parents=True,exist_ok=False)
        (a.out/"model.json").write_text(json.dumps(model.info),encoding="utf-8")
        jobs=[
            ("compact","no_ammo why_hp steps hill ridge_choice forest_question"),
            ("alt","hill_empty"),
            ("tools","outpost gone")]
        for name,ids in ([("compact","hill")] if a.plan else jobs):
            profile=["--suite","alt_"] if name=="alt" else ["--mode",name]
            sys.argv=["runner.py",*base_args,*profile,"--ids",*ids.split(),"--out",str(a.out/(name+".jsonl"))]
            runpy.run_module("runner",run_name="__main__")
    (a.out/"settings.json").write_text(json.dumps(dict(model=a.model,version=model.version,think=enabled,
        capabilities=caps,override=a.budget,probe=warm,focus=a.focus,plan=a.plan),indent=2),encoding="utf-8")


if __name__=="__main__":
    main()
