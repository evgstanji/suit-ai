"""Map one final utterance to one closed-set local tool. No text from the model is executed."""

import json
import re

import httpx

from .rescue import TOOLS


def normalize(text: str) -> str:
    return " ".join(re.findall(r"[а-яa-z0-9]+", text.lower().replace("ё", "е")))


def rules(text: str) -> str:
    t = normalize(text)
    if re.search(
        r"\b(?:отмени|отставить|забудь|не напоминай|не надо искать|хватит искать)\b", t
    ):
        return "cancel"
    if re.search(
        r"\b(?:не говори|не сообщай|не ищи|не надо|не напоминай|не отвечай)\b", t
    ):
        return "ignore"
    if re.search(r"\bглушил\w*|\bпостановщик помех\b", t) and re.search(
        r"\b(где|куда|далеко|найти|сколько|уничтожена)\b", t
    ):
        return "jammer"
    if re.search(
        r"\b(откуда|кто|где)\b.*\b(стрел\w*|лупит|бьет|попал|палит|херачит|хуярит|огонь|шмаляет)\b|последнее попадание",
        t,
    ):
        return "last_hit"
    if re.search(
        r"\b(что (?:вообще |дальше |теперь )?делать|какая (задача|цель)|куда (?:мы )?(?:идем|идти|дальше)|что по заданию|что дальше|какое задание)\b",
        t,
    ):
        return "mission"
    if re.search(
        r"\b(сколько|как|покажи|доложи)\b.*\b(здоров\w*|хп|жизни|жизней)\b", t
    ):
        return "health"
    if "подствол" in t:
        item = "launcher"
    elif "дробов" in t or "картеч" in t:
        item = "shells" if re.search("патрон|боеприпас|картеч", t) else "shotgun"
    elif re.search(r"\bгранат(?:а|ы|у|ой)?\b", t):
        item = "grenade"
    else:
        return "ignore"
    if re.search(r"\b(напомни|маякни|скажи|сообщи|ищи|отметь|предупреди)\b", t):
        return "watch_" + item
    if re.search(r"\b(где|видел|помнишь|замечал)\b", t):
        return "recall_" + item
    return "ignore"


def route(text: str, model: str | None = None) -> str:
    if not model:
        return rules(text)
    if (
        not re.fullmatch(r"[a-zA-Z0-9._/-]+(?::[a-zA-Z0-9._-]+)?", model)
        or "cloud" in model.lower()
    ):
        raise ValueError("Только локальные модели")
    prompt = (
        "Выбери инструмент игрового нанокостюма по одной русской реплике. "
        "mission — текущая задача, jammer — где глушилка, last_hit — откуда стреляют, "
        "health — здоровье, cancel — отменить напоминания. "
        "watch_ — сообщить в будущем, recall_ — где уже видели. "
        "shells — патроны для дробовика, shotgun — сам дробовик, "
        "launcher — подствольник, grenade — граната. "
        "Ругань сама по себе, эмоции, разговоры с Пророком, неизвестный предмет — ignore. "
        "Мат в настоящем вопросе допустим."
    )
    schema = {
        "type": "object",
        "properties": {"tool": {"type": "string", "enum": list(TOOLS)}},
        "required": ["tool"],
        "additionalProperties": False,
    }
    payload = {
        "model": model,
        "stream": False,
        "think": False,
        "format": schema,
        "messages": [
            {"role": "system", "content": prompt},
            {"role": "user", "content": text[:400]},
        ],
        "options": {"temperature": 0, "num_predict": 40, "num_ctx": 2048},
    }
    with httpx.Client(
        base_url="http://127.0.0.1:11434", trust_env=False, timeout=15
    ) as client:
        meta = client.post("/api/show", json={"model": model}).raise_for_status().json()
        if meta.get("remote_host") or meta.get("remote_model"):
            raise ValueError("Удалённые модели отключены")
        data = client.post("/api/chat", json=payload).raise_for_status().json()
    decision = json.loads(data["message"]["content"])
    if (
        not isinstance(decision, dict)
        or set(decision) != {"tool"}
        or decision["tool"] not in TOOLS
    ):
        raise ValueError("Неизвестный вызов")
    return decision["tool"]
