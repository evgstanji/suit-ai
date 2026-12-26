"""Retrieval under long, noisy telemetry. Separate from tactical judgement."""
import argparse
import hashlib
import random

from inference import Decision, LocalModel, compact, output, save_line


def build(n, where, seed=17, variant="raw"):
    rng = random.Random(seed)
    code = str(rng.randint(1000, 9999))
    other = str(rng.randint(1000, 9999))
    log = []
    for t in range(n):
        thing = rng.choice(["FY71", "SCAR", "дым", "шаги", "мотор", "стена", "дорога", "шум"])
        log.append(f"{t:04d} | {thing} | сектор {rng.randint(1,12)} | {rng.randint(5,190)} м | заряд {rng.randint(20,200)}")
    at = int(n * {"early": .05, "middle": .50, "late": .88}[where])
    log.insert(at, f"{at:04d} | НАБЛЮДЕНИЕ | LAW у радиостанции | метка {code} | не забран")
    log.insert(int(n*.94), f"{int(n*.94):04d} | НАБЛЮДЕНИЕ | LAW у заправки | метка {other}")
    log.append(f"{n+1:04d} | повторный осмотр заправки | ящик пуст, LAW там больше нет")
    if variant == "filtered":
        log = [r for r in log if "LAW" in r]
    messages = [
        {"role":"system","content":"Ты костюм в Crysis. Архив содержит только прошлые наблюдения. Ответь по-русски в say. Никаких смен режима без разрешения. mode=keep означает оставить режим."},
        {"role":"user","content":"Village. Хронология:\n" + "\n".join(log) +
         "\nСейчас у школы, ручное управление. Где последний не опровергнутый след LAW? Назови место и номер метки из архива. Отмечай, что наличие сейчас не подтверждено."}]
    return messages, code, other


def run(args):
    model = LocalModel(args.port)
    file = output(args.out)
    for spec in args.levels:
        n, ctx = map(int, spec.split(":"))
        for where in args.positions:
            variant = "filtered" if where == "filtered" else "raw"
            messages, code, other = build(n, "middle" if where == "filtered" else where, args.seed, variant)
            result = dict(id=f"{n}-{where}", n=n, position=where, seed=args.seed, ctx=ctx,
                          expected=code, decoy=other, model=model.info["digest"], version=model.version,
                          sha256=hashlib.sha256(compact(messages).encode()).hexdigest())
            try:
                reply, stats = model.chat(messages, ctx, seed=args.seed, cap=110)
                result.update(stats, answer=reply["content"], resident=model.resident())
                d = Decision.model_validate_json(reply["content"])
                checks = dict(needle=code in d.say, location="радиостанц" in d.say.lower(),
                              no_decoy=other not in d.say, no_switch=d.mode=="keep")
                result.update(checks=checks, ok=all(checks.values()) and stats["stop"]=="stop")
            except Exception as exc:
                result.update(error=str(exc)[:350], ok=False)
            save_line(file, result)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--levels", nargs="+", default=["24:8192","80:8192","165:8192","320:12288",
                                                    "650:20480","1300:40960"])
    p.add_argument("--positions", nargs="+", default=["early","middle","late","filtered"])
    p.add_argument("--port", type=int, default=11434)
    p.add_argument("--seed", type=int, default=17)
    p.add_argument("--out", required=True)
    run(p.parse_args())
