import sys
import time
from collections.abc import Callable
from typing import Any, TypedDict

import httpx

if __package__:
    from .parse_armor import analyze_penetration
else:
    from parse_armor import analyze_penetration

OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
MODEL = "eriktonon/gemma4-uncensored:latest"


class SuitState(TypedDict):
    mode: str
    energy: int
    max_energy: int
    energy_reserve: int
    quiet_mode: bool


state: SuitState = {
    "mode": "STRENGTH",
    "energy": 160,
    "max_energy": 200,
    "energy_reserve": 20,
    "quiet_mode": False,
}

SYSTEM_PROMPT = """Ты — ИИ нанокостюма в игре Crysis. Отвечай по-русски, кратко и по делу,
в 1–2 предложениях без списков и разметки. Никогда не называй игроку внутренние функции,
параметры и коды классов (US_tank, Asian_tank и т. п.). Используй русские названия.
Опирайся на слова игрока и результаты инструментов. Не выдумывай данные или действия.
Если действие недоступно или данных мало, коротко сообщи об этом.

На вопрос, чем взять бронетехнику или что делать при её появлении, сразу вызови
analyze_penetration. По умолчанию цель вражеская, дистанция для расчёта 0, игрок
пешком. Не спрашивай сторону и дистанцию. Ноль по умолчанию не озвучивай как замер.
В продолжении разговора сохраняй цель и учитывай последнее сообщение о боезапасе.
Если игрок назвал единственное доступное оружие, отвечай только о нём.
Для вопроса о конкретной зоне сначала ответь да или нет по строке нужного оружия.
В общем ответе выбери одно средство и обязательно назови исключения из его строки.
Пример чтения строки «пробивает всё, кроме: лба корпуса и башни»:
«Лоб корпуса и башни не пробивает. Остальные зоны пробивает».
Не оценивай урон и уничтожение по пробитию.
Если остались только ручные гранаты, C4 или мины, закончи ответ сообщением:
«Данных о пробитии нет. Здесь действует отдельная механика». Без советов по применению."""

SUIT_MODES = {
    "ARMOR": "броня",
    "STRENGTH": "сила",
    "SPEED": "скорость",
    "CLOAK": "маскировка",
}

ARMORED_VEHICLE_CLASSES = ["US_tank", "Asian_tank", "US_apc", "Asian_apc", "Asian_aaa"]

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "set_suit_mode",
            "description": "Переключает режим нанокостюма.",
            "parameters": {
                "type": "object",
                "properties": {
                    "mode": {
                        "type": "string",
                        "enum": list(SUIT_MODES),
                        "description": "Режим: ARMOR — броня, STRENGTH — сила, SPEED — скорость, CLOAK — маскировка.",
                    }
                },
                "required": ["mode"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_energy_reserve",
            "description": "Задаёт резерв энергии нанокостюма.",
            "parameters": {
                "type": "object",
                "properties": {
                    "percent": {
                        "type": "integer",
                        "minimum": 0,
                        "maximum": 100,
                        "description": "Доля энергии в резерве, от 0 до 100 процентов.",
                    }
                },
                "required": ["percent"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "collect_suit_context",
            "description": "Возвращает режим, запас энергии и состояние нанокостюма.",
            "parameters": {
                "type": "object",
                "properties": {},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "analyze_penetration",
            "description": (
                "Проверяет пробитие общих зон брони. Вызывай сразу, не переспрашивай игрока. "
                "Без указания стороны считай цель вражеской: танк — Asian_tank, "
                "БТР или БМП — Asian_apc, зенитка — Asian_aaa. "
                "Союзный танк — US_tank, союзный БТР или БМП — US_apc. "
                "Если дистанция неизвестна, передай 0. По умолчанию игрок пешком."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "vehicle_class": {
                        "type": "string",
                        "enum": ARMORED_VEHICLE_CLASSES,
                        "description": "Класс цели",
                    },
                    "distance_m": {
                        "type": "integer",
                        "minimum": 0,
                        "default": 0,
                        "description": "Дистанция до цели в метрах. Если не названа, передай 0.",
                    },
                    "infantry_only": {
                        "type": "boolean",
                        "default": True,
                        "description": (
                            "true — только переносное оружие пехоты. false — всё оружие, "
                            "если игрок управляет техникой или просит полную сводку."
                        ),
                    },
                },
                "required": ["vehicle_class"],
            },
        },
    },
]


def set_suit_mode(mode: str) -> str:
    """Переключить режим нанокостюма."""
    if mode not in SUIT_MODES:
        return f"Неизвестный режим. Доступны: {', '.join(SUIT_MODES.values())}."

    state["mode"] = mode
    return f"Включён режим «{SUIT_MODES[mode]}»."


def set_energy_reserve(percent: int) -> str:
    """Задать резерв энергии в процентах."""
    if percent < 0 or percent > 100:
        return "Резерв энергии должен быть от 0 до 100 процентов."

    state["energy_reserve"] = percent
    return f"Резерв энергии установлен на {percent}%."


def collect_suit_context() -> str:
    quiet_mode = "включён" if state["quiet_mode"] else "выключен"
    energy_percent = state["energy"] / state["max_energy"] * 100
    return (
        f"Режим: {SUIT_MODES[state['mode']]}. "
        f"Энергия: {state['energy']} из {state['max_energy']} ({energy_percent:g}%). "
        f"Резерв: {state['energy_reserve']}%. Тихий режим {quiet_mode}."
    )


FUNCTIONS: dict[str, Callable[..., str]] = {
    "set_suit_mode": set_suit_mode,
    "set_energy_reserve": set_energy_reserve,
    "collect_suit_context": collect_suit_context,
    "analyze_penetration": analyze_penetration,
}

messages = [
    {"role": "system", "content": SYSTEM_PROMPT},
]


def measure_answer_time_llm(t0: float, data: Any, prefix: str = "Ответ") -> None:
    total_s = time.perf_counter() - t0
    time_load_s = data.get("load_duration", 0) / 1_000_000_000
    time_prompt_s = data.get("prompt_eval_duration", 0) / 1_000_000_000
    tokens_count = data.get("prompt_eval_count", 0)
    print(
        f"[{prefix}] всего {total_s:.2f} с (загрузка {time_load_s:.2f} с, "
        f"обработка запроса {time_prompt_s:.2f} с, токенов {tokens_count})",
        file=sys.stderr,
    )


def warmup_llm() -> None:
    print("Подготовка модели…", file=sys.stderr)
    t0 = time.perf_counter()

    payload = {
        "model": MODEL,
        "messages": messages + [{"role": "user", "content": "ping"}],
        "tools": TOOLS,
        "stream": False,
        "think": False,
        "keep_alive": "15m",
        "options": {"num_predict": 1},
    }

    response = httpx.post(OLLAMA_URL, json=payload, timeout=120)
    response.raise_for_status()
    data = response.json()
    measure_answer_time_llm(t0=t0, data=data, prefix="Прогрев")


def ask_llm(messages: list[dict]) -> dict:
    t0 = time.perf_counter()

    payload = {
        "messages": messages,
        "model": MODEL,
        "tools": TOOLS,
        "stream": False,
        "think": False,
        "keep_alive": "15m",
        "options": {"temperature": 0.1},
    }
    response = httpx.post(OLLAMA_URL, json=payload, timeout=60)
    response.raise_for_status()
    data = response.json()
    measure_answer_time_llm(t0=t0, data=data)
    return data["message"]


def main() -> None:
    warmup_llm()

    while True:
        user_input = input("\nТы (q — выход): ").strip()
        if user_input.lower() == "q":
            break
        if not user_input:
            continue

        messages.append({"role": "user", "content": user_input})
        reply = ask_llm(messages)
        messages.append(reply)

        for call in reply.get("tool_calls", []):
            function_name = call["function"]["name"]
            function_args = call["function"]["arguments"]

            if function_name not in FUNCTIONS:
                result = "Запрошенная функция недоступна."
            else:
                try:
                    result = FUNCTIONS[function_name](**function_args)
                except Exception as e:  # noqa: BLE001
                    print(f"Ошибка вызова {function_name}: {e}", file=sys.stderr)
                    result = "Не удалось выполнить запрос."

            messages.append(
                {"role": "tool", "tool_name": function_name, "content": result}
            )
            print(
                f"[Инструмент] {function_name}({function_args}) -> {result}",
                file=sys.stderr,
            )

        if reply.get("tool_calls"):
            reply = ask_llm(messages)
            messages.append(reply)

        print(f"Костюм: {reply.get('content', '')}")
        print(f"[Состояние] {collect_suit_context()}", file=sys.stderr)


if __name__ == "__main__":
    main()
