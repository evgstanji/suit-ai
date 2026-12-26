"""Local-only model adapter. No downloads, shell commands or game writes."""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict

HERE = Path(__file__).resolve().parent
MODEL = "eriktonon/gemma4-uncensored:latest"


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    mode: Literal["keep", "armor", "strength", "speed", "cloak"]
    say: str


def compact(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


class LocalModel:
    def __init__(self, port, model=MODEL):
        self.client = httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False,
                                   timeout=httpx.Timeout(240, connect=5))
        self.model = model
        tags = self.client.get("/api/tags").raise_for_status().json()["models"]
        self.info = next(row for row in tags if row["name"] == model)
        self.version = self.client.get("/api/version").raise_for_status().json()["version"]

    def chat(self, messages, ctx=8192, tools=None, seed=17, cap=160, allowed=None):
        payload = dict(model=self.model, messages=messages, stream=False, think=True,
                       keep_alive="15m", options=dict(num_ctx=ctx, temperature=0,
                                                       num_predict=cap, seed=seed))
        if tools:
            payload["tools"] = tools
        else:
            payload["format"] = Decision.model_json_schema()
            if allowed is not None:
                payload["format"]["properties"]["mode"]["enum"] = allowed
        start = time.perf_counter()
        data = self.client.post("/api/chat", json=payload).raise_for_status().json()
        stats = {"wall": round(time.perf_counter() - start, 3), "ctx": ctx,
                 "input": data.get("prompt_eval_count"), "cached": data.get("prompt_eval_cached_count"),
                 "output": data.get("eval_count"), "stop": data.get("done_reason")}
        for key in ("load", "prompt_eval", "eval", "total"):
            stats[key] = round(data.get(key + "_duration", 0) / 1e9, 3)
        return data["message"], stats

    def resident(self):
        rows = self.client.get("/api/ps").raise_for_status().json()["models"]
        return [{k: row.get(k) for k in ("name", "context_length", "size_vram", "size")}
                for row in rows if row["name"] == self.model]


def save_line(file, entry):
    with file.open("a", encoding="utf-8") as f:
        f.write(compact(entry) + "\n")
    print(entry["id"], entry.get("wall"), entry.get("input"), entry.get("ok"),
          entry.get("answer", entry.get("error")), flush=True)


def output(path):
    dest = Path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.touch(exist_ok=False)
    return dest
