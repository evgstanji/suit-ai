"""Rescue demo. The microphone is never opened without --mic."""

import argparse
import hashlib
import json
import sys
from pathlib import Path
from queue import Empty, Queue
from threading import Event, Thread
from time import monotonic

import httpx

from .intent import normalize, route, rules
from .rescue import Suit, map_jammer

ROOT = Path(r"D:\Games\Crysis-stable")
# Inserted player speech only. The game events come from Game.log.
CUES = {
    439: ["Где эта ебаная глушилка?", "Увидишь патроны для дробовика — скажи."],
    1554: ["Откуда этот долбаеб стреляет?", "Э-э-э, блять!"],
    9513: ["Где мы видели патроны для дробовика?"],
    9608: ["Где глушилка?", "Что теперь делать?"],
    26905: ["А-а-а! Я съебываюсь!"],
    27054: ["Где видели патроны для дробовика?"],
}


def validated(tool, fallback, explicit, hints=True):
    """Unaddressed speech can only read. Writing requires an explicit matching command."""
    if tool.startswith("watch_") or tool == "cancel":
        return tool if explicit and tool == fallback else "ignore"
    if not explicit and (not hints or tool != fallback):
        return "ignore"
    return tool


def replay(path, suit, model):
    with path.open("rb") as f:
        sample = (
            hashlib.file_digest(f, "sha256").hexdigest()
            == "de896adaa4ee66ad1498eb927df2ae5f62d4977feb15c05853c91993fde072d2"
        )
    if not sample:
        print("Другой журнал. Только события игры, без вставленных реплик.")
    else:
        print("Rescue · события из Game.log · 9 тестовых реплик ·", model or "правила")
    with path.open(encoding="utf-8", errors="replace") as stream:
        for index, line in enumerate(stream, 1):
            notice = suit.feed(line)
            if notice:
                print(f"{index:5}  СИГНАЛ   {notice}")
            for text in CUES.get(index, ()) if sample else ():
                start = monotonic()
                tool = route(text, model)
                explicit = index == 439 and text.startswith("Увидишь")
                selected = validated(tool, rules(text), explicit)
                reply = suit.call(selected, explicit=explicit)
                print(f"{index:5}  ИГРОК    {text}")
                print(
                    f"       {tool} → {selected} ({monotonic() - start:.2f} с)  {reply or '—'}",
                    flush=True,
                )


def microphone(folder, incoming, stop):
    import sounddevice as sd
    import vosk

    vosk.SetLogLevel(-1)
    if not (folder / "am" / "final.mdl").is_file():
        raise FileNotFoundError(f"Нет локальной модели Vosk в {folder}")
    model = vosk.Model(str(folder))
    rate = int(sd.query_devices(kind="input")["default_samplerate"])
    recognizer = vosk.KaldiRecognizer(model, rate)
    with sd.RawInputStream(samplerate=rate, channels=1, dtype="int16") as stream:
        print("МИКРОФОН ВКЛЮЧЁН · только локально · без записи", flush=True)
        while not stop.is_set():
            data, overflow = stream.read(rate // 10)
            if overflow:
                recognizer.Reset()
                continue
            if recognizer.AcceptWaveform(bytes(data)):
                text = json.loads(recognizer.Result()).get("text", "")
                if text:
                    incoming.put(("voice", text))


def keyboard(incoming):
    for line in sys.stdin:
        incoming.put(("text", line.strip()))


def protect(fn, incoming, *args):
    try:
        fn(*args)
    except Exception as exc:  # noqa: BLE001 - keep log tail running on audio driver errors
        incoming.put(("error", f"{fn.__name__}: {exc}"))


class Tail:
    """Read complete lines, suppress startup backlog and detect rotation or truncation."""

    def __init__(self, path):
        self.path = path
        self.identity = None
        self.offset = 0
        self.prefix = b""

    def read(self, suit):
        try:
            stat = self.path.stat()
            with self.path.open("rb") as stream:
                prefix = stream.read(96)
                changed = (
                    self.identity != stat.st_ino
                    or stat.st_size < self.offset
                    or not prefix.startswith(self.prefix)
                )
                if changed:
                    self.offset = 0
                    suit.reset()
                self.identity, self.prefix = stat.st_ino, prefix
                stream.seek(self.offset)
                while line := stream.readline():
                    if not line.endswith(b"\n"):
                        break
                    self.offset = stream.tell()
                    notice = suit.feed(line.decode("utf-8", "replace"))
                    if notice and not changed:
                        yield notice
        except FileNotFoundError:
            if self.identity is not None:
                self.identity = None
                suit.reset()


def live(args, suit):
    import tkinter as tk

    root = tk.Tk() if args.overlay else None
    if root:
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.attributes("-alpha", 0.9)
        root.geometry("+36+76")
        label = tk.Label(
            root,
            bg="#0b1c22",
            fg="#96f5e1",
            padx=16,
            pady=10,
            font=("Segoe UI", 13, "bold"),
            wraplength=620,
            justify="left",
        )
        label.pack()
        root.withdraw()
    incoming, work = Queue(), Queue(maxsize=2)
    tail = Tail(args.log)
    list(tail.read(suit))
    print("Слежение за", args.log, "· /mute · /unmute · /quit", flush=True)
    if suit.closed:
        print("Прошлый сеанс завершён. Ожидаю новую игру.", flush=True)

    def infer():
        while True:
            epoch, when, explicit, text, fallback = work.get()
            try:
                tool = route(text, args.model)
            except (ValueError, KeyError, TypeError, httpx.HTTPError) as exc:
                incoming.put(
                    ("error", f"Ollama: {type(exc).__name__}. Использую правила.")
                )
                tool = fallback
            incoming.put(("decision", (epoch, when, explicit, tool, fallback)))

    Thread(target=infer, daemon=True).start()
    Thread(target=keyboard, args=(incoming,), daemon=True).start()
    stop = Event()
    if args.mic:
        mic = Thread(
            target=protect,
            args=(microphone, incoming, args.vosk, incoming, stop),
            daemon=True,
        )
        mic.start()

    def show(message):
        if not message:
            return
        print("КОСТЮМ  " + message, flush=True)
        if root:
            label.configure(text=message)
            root.deiconify()
            if getattr(show, "timer", None):
                root.after_cancel(show.timer)
            show.timer = root.after(4200, root.withdraw)

    def step():
        old_epoch = suit.epoch
        notices = list(tail.read(suit))
        if root and (
            old_epoch != suit.epoch
            or suit.closed
            or (suit.hp is not None and suit.hp <= 0)
        ):
            root.withdraw()
        if (
            not suit.closed
            and old_epoch == suit.epoch
            and (suit.hp is None or suit.hp > 0)
        ):
            for notice in notices:
                show(notice)
        while True:
            try:
                kind, data = incoming.get_nowait()
            except Empty:
                break
            if kind == "error":
                print(data, file=sys.stderr, flush=True)
            elif kind == "decision":
                epoch, when, explicit, tool, fallback = data
                if (
                    epoch != suit.epoch
                    or suit.closed
                    or monotonic() - when > 6
                    or (suit.hp is not None and suit.hp <= 0)
                ):
                    continue
                selected = validated(tool, fallback, explicit, suit.hints)
                show(suit.call(selected, explicit=explicit))
            elif data == "/quit" and kind == "text":
                return False
            elif data in ("/mute", "/unmute") and kind == "text":
                suit.hints = data == "/unmute"
                print(
                    "Подсказки", "включены" if suit.hints else "отключены", flush=True
                )
            elif data and not suit.closed:
                explicit = kind == "text" or normalize(data).startswith(
                    ("костюм ", "нанокостюм ")
                )
                fallback = rules(data)
                if not explicit and (not suit.hints or fallback == "ignore"):
                    continue
                if not work.full():
                    work.put((suit.epoch, monotonic(), explicit, data, fallback))
        return True

    try:
        if root:

            def update():
                if step():
                    root.after(80, update)
                else:
                    root.destroy()

            root.after(0, update)
            root.mainloop()
        else:
            from time import sleep

            while step():
                sleep(0.08)

    finally:
        stop.set()
        if args.mic:
            mic.join(timeout=2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", type=Path, default=ROOT / "Game.log")
    parser.add_argument(
        "--pak", type=Path, default=ROOT / "Game/Levels/rescue/level.pak"
    )
    parser.add_argument("--player", default="Nomad")
    parser.add_argument(
        "--model", help="Local Ollama tag. Default: deterministic baseline."
    )
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--overlay", action="store_true")
    parser.add_argument("--mic", action="store_true")
    parser.add_argument(
        "--vosk", type=Path, default=Path(sys.prefix) / "vosk-model-small-ru-0.22"
    )
    args = parser.parse_args()
    if (args.mic or args.overlay) and not args.live:
        parser.error("--mic and --overlay require --live")
    landmark = map_jammer(args.pak) if args.pak.is_file() else None
    suit = Suit(args.player, landmark)
    if args.live:
        live(args, suit)
    else:
        replay(args.log, suit, args.model)


if __name__ == "__main__":
    main()
