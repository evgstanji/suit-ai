import time
from collections.abc import Callable
from typing import Any, TypedDict

import httpx

from suit_ai.parse_armor import analyze_penetration

OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
MODEL = "eriktonon/gemma4-uncensored:latest"


class SuitState(TypedDict):
    mode: str
    energy: int
    max_energy: int
    energy_reserve: int
    quite_mode: bool


state: SuitState = {
    "mode": "STRENGTH",  # ARMOR, STRENGTH, SPEED, CLOAK
    "energy": 160,
    "max_energy": 200,
    "energy_reserve": 20,
    "quite_mode": False,
}

SYSTEM_PROMPT = """Ты встроенный модуль ИИ для управления нанокостюмом. 
Отвечай кратко, сухо и по делу. Запрещено использовать Markdown форматирование - только чистый
текст без списков, отправляй текст в рамках явно указанного форматирования из этого промпта 
и доступных функций (tools). Запрещено выдумывать информацию и опираться только на факты
полученные из системы. На запросы требующие знания недоступной для тебя информации 
отвечай прямо о незнании. Запрещено выдумывать ответы не находящиеся в пределах контекста
самой системы. Запрещено обещать действия, к которым у тебя отсутствует доступ или ты имеешь
любое иное ограничение не позволяющее реализовать твою задумку через интерфейс системы. 
В случае невозможности выполнить действие сообщи об этом коротко."""

SUIT_MODES = ["ARMOR", "STRENGTH", "SPEED", "CLOAK"]

ARMORED_VEHICLE_CLASSES = ["US_tank", "Asian_tank", "US_apc", 
                            "Asian_apc", "Asian_aaa"]
AMMO_CLASSES = ["tank125", "towmissile", "rocket", "helicoptermissile", "tank30",
                "scargrenade", "gaussbullet"]

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "set_suit_mode",
            "description": "Sets the mode of the suit.",
            "parameters": {
                "type": "object",
                "properties": {
                    "mode": {
                        "type": "string",
                        "enum": SUIT_MODES,
                        "description": "The mode to set the suit to",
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
            "description": "Sets the energy reserve of the suit from 0 to 100.",
            "parameters": {
                "type": "object",
                "properties": {
                    "percent": {
                        "type": "integer",
                        "minimum": 0,
                        "maximum": 100,
                        "description": "The percentage of energy to reserve",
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
            "description": "Returns the state of the suit",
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
                "Анализ пробития брони различными боеприпасами"
                "Соответсттвие названий: 'танк' -> Asian_tank;"
                "'наш танк' или любое упоминание союзного танка -> US_tank;"
                "'БТР, БМП' как и любая вариация слов близкая по смыслу к БМП -> Asian_apc;"
                "'зенитка' -> Asian_aaa;"
                "Если не задана дистанция используй значение по умолчанию."
                "Если тип цели не уточнен это подразумевает азиатскую технику."
                "Не используй системные названия для обозначения техники и боеприпасов."
                ),
            "parameters": {
                "type": "object",
                "properties": {
                    "vehicle_class": {
                        "type": "string",
                        "enum": ARMORED_VEHICLE_CLASSES,
                        "description": "Название техники",
                    },
                    "distance_m": {
                        "type": "integer",
                        "minimum": 0,
                        "description": "Дистанция до цели (по умолчанию 0)",
                    }
                },
                "required": ["vehicle_class"],
            },
        },
    },
]


def set_suit_mode(mode: str) -> str:
    """Sets the mode of the suit.

    Args:
        mode (str): The mode to set the suit to

    Returns:
        str: A message indicating the new mode of the suit
    """
    if mode not in SUIT_MODES:
        return f"[ERROR] Invalid mode: {mode}. Valid modes are: {', '.join(SUIT_MODES)}"

    state["mode"] = mode
    return f"Suit mode set to {mode}"


def set_energy_reserve(percent: int) -> str:
    """Sets the energy reserve of the suit from 0 to 100.

    Args:
        percent (int): The percentage of energy to reserve

    Returns:
        str: A message indicating the new energy reserve of the suit
    """

    if percent < 0 or percent > 100:
        return "[ERROR] Energy reserve must be between 0 and 100 percent"

    state["energy_reserve"] = percent
    return f"Energy reserve set to {percent}%"


def collect_suit_context() -> str:
    return f"""
Suit mode: {state["mode"]}; 
current energy: {state["energy"]} units or {state["energy"] / state["max_energy"] * 100}%; 
energy reserve: {state["energy_reserve"]}%; 
max energy: {state["max_energy"]} units;
quite mode: {state["quite_mode"]};
"""


FUNCTIONS: dict[str, Callable[..., str]] = {
    "set_suit_mode": set_suit_mode,
    "set_energy_reserve": set_energy_reserve,
    "collect_suit_context": collect_suit_context,
    "analyze_penetration": analyze_penetration
}

messages = [
    {"role": "system", "content": SYSTEM_PROMPT},
]


def measure_answer_time_llm(t0: float, data: Any, prefix: str="ANS") -> None:
    total_s = time.perf_counter() - t0
    time_load_s = data.get("load_duration", 0) / 1_000_000_000
    time_prompt_s = data.get("prompt_eval_duration", 0) / 1_000_000_000
    tokens_count = data.get("prompt_eval_count", 0)
    print(
        f"[{prefix}] Total={total_s:.2f}s (load={time_load_s:.2f}s, "
        f"prefill={time_prompt_s:.2f}s, tokens={tokens_count})"
    )

def warmup_llm() -> None:

    print("Starting warmup.")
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
    measure_answer_time_llm(t0=t0, data=data, prefix="WARMUP")
    
def ask_llm(messages: list[dict]) -> dict:
    
    t0 = time.perf_counter()
    
    payload = {
        "messages": messages,
        "model": MODEL,
        "tools": TOOLS,
        "stream": False,
        "think": False,
        "keep_alive": "15m",
        "options": {"temperature": 0.1}
    }
    response = httpx.post(OLLAMA_URL, json=payload, timeout=60)
    response.raise_for_status()
    measure_answer_time_llm(t0=t0, data=response.json())
    return response.json()["message"]

warmup_llm()

while True:
    user_input = input("\nТы(q - выход): ").strip()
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
            result = f"[ERROR] Unknown tool: {function_name}. Available: {', '.join(FUNCTIONS)}"
        else:
            try:
                result = FUNCTIONS[function_name](**function_args)
            except Exception as e:  # noqa: BLE001
                result = f"[ERROR] Exception while calling {function_name} ({function_args}): {e}"

        messages.append({"role": "tool", "tool_name": function_name, "content": result})
        print(f"[TOOL] {function_name}({function_args}) -> {result}")

    if reply.get("tool_calls"):
        reply = ask_llm(messages)
        messages.append(reply)

    print(f"System: {reply.get('content', '')}")
    print(f"[STATE] {', '.join(f'{k}={v}' for k, v in state.items())}")
