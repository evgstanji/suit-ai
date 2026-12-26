"""Independent, read-only experimental panel. Does not launch or control Crysis."""

import sys
import tkinter as tk
import traceback
from pathlib import Path
from queue import Empty, Queue
from threading import Event, Thread
from time import monotonic

# Support direct script launches as well as python -m from the repository root.
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from experiments.rescue_live.lab import (
    LOG,
    ROOT,
    SAMPLE,
    Suit,
    api,
    checked,
    generate,
    map_jammer,
    pick,
    rules,
    select,
    warm,
)
from experiments.rescue_proto.intent import normalize
from experiments.rescue_proto.rescue_demo import Tail, microphone

MODEL = sys.argv[1] if len(sys.argv) > 1 else "gemma4:e2b-it-qat"
SMOKE = "--smoke" in sys.argv
INK = "#dbe9e9"
TEAL = "#5bd9bc"
BG = "#101b23"
PANEL = "#1b303c"
DIM = "#a0b7bc"
root = tk.Tk()
root.title("SUIT   /   RESCUE     •     LOCAL")
root.configure(bg=BG)
root.resizable(False, False)
root.attributes("-topmost", True)
root.geometry("+26+56")
root.option_add("*Font", "{Segoe UI} 10")
events = Queue()
data = Queue()
landmark = map_jammer(ROOT / "Game/Levels/rescue/level.pak")


def fresh():
    return Suit("Nomad", landmark)


live = fresh()
tail = Tail(LOG)
list(tail.read(live))
suit = live
serial = 0
ready = False
pending = False
mic_stop = None
audio_epoch = 0

history = Path(__file__).with_name("panel-status.txt")


def status(text):
    # No utterance contents or gameplay data written to disk.
    history.write_text(text, encoding="utf-8")


def post_error(etype, e, tb):
    status("error " + etype.__name__)
    state.config(text="Ошибка интерфейса · " + etype.__name__)
    traceback.print_exception(etype, e, tb)


root.report_callback_exception = post_error


def worker():
    with api() as c:
        while True:
            task = data.get()
            try:
                if task is None:
                    events.put(("ready", warm(c, MODEL)))
                    continue
                tag, snapshot, text, explicit = task
                begin = monotonic()
                raw = pick(c, MODEL, text)
                tool = select(raw, text, explicit)
                fact = snapshot.call(tool, explicit=explicit)
                said = ""
                if fact and tool in (
                    "jammer",
                    "health",
                    "last_hit",
                    "mission",
                    "recall_shells",
                ):
                    answer = generate(c, MODEL, fact)
                    if checked(tool, fact, answer):
                        said = answer
                events.put(
                    (
                        "result",
                        (tag, raw, tool, fact, said, monotonic() - begin, explicit),
                    )
                )
            except Exception as exc:  # noqa: BLE001 - return driver and model errors to the UI
                events.put(("offline", type(exc).__name__))


def row():
    f = tk.Frame(root, bg=BG)
    f.pack(fill="x", padx=13, pady=4)
    return f


def label(parent, text, color=DIM, size=10, bold=False):
    return tk.Label(
        parent,
        bg=BG,
        fg=color,
        text=text,
        font=("Segoe UI", size, "bold" if bold else "normal"),
        anchor="w",
    )


def button(parent, title, action):
    b = tk.Button(
        parent,
        text=title,
        bg=PANEL,
        fg=INK,
        activebackground="#315666",
        activeforeground="white",
        relief="flat",
        cursor="hand2",
        command=action,
        padx=9,
        pady=4,
    )
    b.pack(side="left", padx=(0, 5))
    return b


def say(t, detail=""):
    report.config(text=t)
    trace.config(text=detail)


def active():
    return suit is not live or (
        not live.closed and live.pos is not None and (live.hp is None or live.hp > 0)
    )


def ask(text, voice=False):
    global pending, serial
    if not text.strip():
        return
    if not active():
        say("Жду игрока. Для проверки выбери «Снимок».")
        return
    if not ready or pending:
        if not voice:
            trace.config(text="Модель занята. Подожди завершения запроса.")
        return
    explicit = not voice or normalize(text).startswith(("костюм ", "нанокостюм "))
    if not explicit and (not suit.hints or rules(text) == "ignore"):
        return
    if voice:
        transcript.config(text="Микрофон   ·   " + text[:51])
    else:
        transcript.config(text="Запрос   ·   " + text[:55])
    from copy import deepcopy

    serial += 1
    pending = True
    trace.config(text="Модель выбирает инструмент…")
    data.put(((serial, suit.epoch, monotonic()), deepcopy(suit), text, explicit))


def submit(*args):
    text = entry.get()
    if not pending and ready:
        entry.delete(0, "end")
    ask(text)


def choose(index):
    global suit, serial, pending
    serial += 1
    pending = False
    transcript.config(text=" ")
    if index is None:
        suit = live
        say(
            "Слежение за Game.log" if active() else "Ожидаю новую игру. Выбери Rescue.",
            "Задания, попадания и находки · только чтение",
        )
    else:
        snapshot = fresh()
        try:
            with SAMPLE.open(encoding="utf8", errors="replace") as stream:
                for i, line in enumerate(stream, 1):
                    snapshot.feed(line)
                    if i == index:
                        break
            if snapshot.pos is None or not snapshot.mission:
                raise ValueError()
        except (OSError, ValueError):
            say("Нужен исходный Rescue Game.log на рабочем столе.")
            return
        suit = snapshot
        say(
            "Снимок из журнала. Спроси о цели или здоровье.",
            "Остановленный момент · к живой игре вернёт LIVE",
        )
        if ready:
            ask("Откуда стреляют?" if index == 1554 else "Где глушилка?")


def start_audio(stop, version):
    class Source:
        def put(self, pair):
            events.put(("mic_text", (version, pair[1])))

    try:
        microphone(Path(sys.prefix) / "vosk-model-small-ru-0.22", Source(), stop)
    except Exception as e:  # noqa: BLE001 - report mic driver failure
        events.put(("mic_error", (version, type(e).__name__)))


def toggle_mic():
    global mic_stop, audio_epoch, serial, pending
    audio_epoch += 1
    if mic_stop:
        mic_stop.set()
        mic_stop = None
        serial += 1
        pending = False
        mic.config(text="Микрофон выкл.", fg=INK)
        transcript.config(text="Микрофон выключен")
        trace.config(text="")
    else:
        mic_stop = Event()
        mic.config(text="Микрофон вкл.", fg=TEAL)
        transcript.config(text="Локально · скажи «Костюм, где глушилка?»")
        Thread(target=start_audio, args=(mic_stop, audio_epoch), daemon=True).start()


def close():
    if mic_stop:
        mic_stop.set()
    status("closed")
    root.destroy()


def toggle_hints():
    live.hints = not live.hints
    suit.hints = live.hints
    hints.config(text="Сигналы вкл." if live.hints else "Сигналы выкл.")


def retry():
    if not ready:
        data.put(None)
        mode.config(text="Загрузка…")
    choose(None)


header = row()
label(header, "SUIT   /   RESCUE", TEAL, 12, True).pack(side="left")
mode = label(header, "Загрузка " + MODEL, DIM)
mode.pack(side="right")
state = label(row(), "LIVE   ·   ожидаю игру", TEAL, 10, True)
state.pack(fill="x")
report = tk.Label(
    row(),
    text="Ожидаю игрока. Выбери Rescue или снимок.",
    fg=INK,
    bg=PANEL,
    justify="left",
    anchor="w",
    wraplength=415,
    width=42,
    height=4,
    padx=12,
    pady=3,
    font=("Segoe UI", 13, "bold"),
)
report.pack(fill="x")
trace = label(row(), "Прогрев локальной модели…", TEAL, 9)
trace.pack(fill="x")
bar = row()
button(bar, "LIVE", retry)
button(bar, "Снимок 1 · старт", lambda: choose(439))
button(bar, "2 · попадание", lambda: choose(1554))
button(bar, "3 · база", lambda: choose(9608))
transcript = label(row(), "Текстовый ввод доступен без микрофона", DIM, 9)
transcript.pack(fill="x")
bar = row()
entry = tk.Entry(
    bar,
    bg="#091319",
    fg=INK,
    insertbackground=TEAL,
    font=("Segoe UI", 11),
    relief="flat",
    width=28,
)
entry.pack(side="left", fill="x", expand=True, ipady=6, padx=(0, 6))
entry.bind("<Return>", submit)
button(bar, "Спросить", submit)
bar = row()
mic = button(bar, "Микрофон выкл.", toggle_mic)
hints = button(bar, "Сигналы вкл.", toggle_hints)
button(bar, "Где цель?", lambda: ask("Где глушилка?"))
button(bar, "Задача", lambda: ask("Что дальше?"))
tk.Frame(root, bg=BG, height=8).pack()
root.protocol("WM_DELETE_WINDOW", close)


def update():
    global serial, ready, pending
    previous = live.epoch
    try:
        notifications = list(tail.read(live))
    except OSError:
        notifications = []
    if suit is live:
        if live.epoch != previous:
            serial += 1
            pending = False
            say("Новая сессия. Ожидаю данные игрока.")
        if live.closed:
            state.config(text="LIVE   ·   ожидаю запуска Crysis")
        elif live.hp is None:
            state.config(text="LIVE   ·   ожидаю Nomad и данные уровня")
        elif live.hp <= 0:
            state.config(text="LIVE   ·   ожидаю возрождения")
        else:
            state.config(
                text=f"LIVE   ·   Nomad   /   HP {live.hp}     {live.mission or 'нет задачи Rescue'}"
            )
        if active() and live.epoch == previous:
            for notice in notifications:
                serial += 1
                pending = False

                say(notice, "Событие игры   ·   без ожидания модели")
    else:
        state.config(
            text=f"СНИМОК   ·   HP {suit.hp}     {suit.mission}     /     пауза"
        )
    while True:
        try:
            kind, payload = events.get_nowait()
        except Empty:
            break
        if kind == "ready":
            ready = True
            mode.config(text=f"{MODEL}   ·   {payload // 1048576} МиБ")
            status("ready " + MODEL + " mic_off_at_start")
            if not pending:
                trace.config(text="Модель готова   ·   LIVE или один из снимков")
            if SMOKE:
                root.after(200, lambda: choose(439))
        elif kind == "mic_error":
            if payload[0] == audio_epoch:
                toggle_mic()
                trace.config(text="Микрофон недоступен: " + payload[1])
        elif kind == "mic_text":
            if payload[0] == audio_epoch and mic_stop:
                ask(payload[1], True)
        elif kind == "offline":
            pending = False
            ready = False
            mode.config(text="Нет модели")
            say("Ошибка Ollama. Нажми LIVE для повтора.", payload)
            status("offline " + payload)
        elif kind == "result":
            (nonce, epoch, start), raw, tool, fact, answer, sec, explicit = payload
            if serial != nonce:
                continue
            pending = False
            if not active() or epoch != suit.epoch or monotonic() - start > 6:
                trace.config(text="Устаревший ответ отброшен")
                continue
            if not explicit and not suit.hints:
                continue
            current = suit.call(tool, explicit=explicit)
            if not current:
                if explicit:
                    trace.config(text=f"{raw} → пропуск   ·   {sec:.2f} с")
                continue
            if current != fact:
                answer = ""
            method = "LLM" if answer else "факт"
            label_text = tool if raw == tool else f"{raw} → {tool}"
            say(answer or current, f"{label_text}    /    {method}    /    {sec:.2f} с")
            if SMOKE:
                status(
                    "tested " + MODEL + " " + label_text + " " + method + " " + current
                )
                root.after(350, root.destroy)
    root.after(90, update)


if SMOKE:
    root.withdraw()
Thread(target=worker, daemon=True).start()
data.put(None)
root.after(80, update)
root.mainloop()
