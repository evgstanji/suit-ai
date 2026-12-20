import httpx

OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
MODEL = "eriktonon/gemma4-uncensored:latest"

state = {
    "mode": "NEUTRAL", # NEUTRAL, ARMOR, STRENGTH, SPEED, CLOAK
    "energy": 160,
    "max_energy": 200,
    "energy_reserve": 20,
    "quiet_mode": False,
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

SUIT_MODES = ["NEUTRAL", "ARMOR", "STRENGTH", "SPEED", "CLOAK"]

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
                        "description": "The mode to set the suit to"
                    }
                },
                "required": ["mode"]
            }
        }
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
                        "description": "The percentage of energy to reserve"
                    }
                },
                "required": ["percent"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_suit_status",
            "description": "Returns the system state",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": []
            }
        }
    }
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

def get_suit_status() -> str:
    return ", ".join(f'{k}={v}' for k, v in state.items())

FUNCTIONS = {
    "set_suit_mode": set_suit_mode,
    "set_energy_reserve": set_energy_reserve,
    "get_suit_status": get_suit_status
}

def ask_llm(messages: list[dict]) -> dict:
    payload = {
        "messages": messages,
        "model": MODEL,
        "tools": TOOLS,
        "stream": False,
        "think": False,
    }
    response = httpx.post(OLLAMA_URL, json=payload, timeout=60)
    response.raise_for_status()
    return response.json()["message"]

messages = [
    {"role": "system", "content": SYSTEM_PROMPT},
]

while True:
    user_input = input("\nТы(q - выход): ").strip()
    if user_input.lower() == "q":
        break
    if not user_input:
        continue
    
    messages.append({"role": "user", "content": user_input})
    reply = ask_llm(messages)
    print(f"\nGot reply from LLM: {reply}")
    messages.append(reply)
    
    for call in reply.get("tool_calls", []):
        function_name = call["function"]["name"]
        function_args = call["function"]["arguments"]
        
        if function_name not in FUNCTIONS:
            result = f"[ERROR] Unknown tool: {function_name}. Available: {', '.join(FUNCTIONS)}"
        else:
            try:
                result = FUNCTIONS[function_name](**function_args)
            except Exception as e:
                result = f"[ERROR] Exception while calling {function_name} ({function_args}): {e}"
                
        messages.append({"role": "tool", "tool_name": function_name, "content": result})
        print(f"[TOOL] {function_name}({function_args}) -> {result}")
        
    if reply.get("tool_calls"):
        reply = ask_llm(messages)
        messages.append(reply)
    
    print(f"System: {reply.get('content', '')}")
    print(f"[STATE] {', '.join(f'{k}={v}' for k, v in state.items())}")
            
    