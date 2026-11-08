import os
import json
import math

from dotenv import load_dotenv
from groq import Groq
from groq.types.chat import (
    ChatCompletionSystemMessageParam,
    ChatCompletionUserMessageParam,
)


from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / ".env"

load_dotenv(ENV_PATH)


def get_groq_client():
    """Создаёт клиент Groq."""

    api_key = os.getenv("GROQ_API_KEY")

    if not api_key:
        raise ValueError(
            "API-ключ Groq не найден. Проверь файл .env"
        )

    return Groq(api_key=api_key)


def ask_groq(prompt: str) -> str:
    """Отправляет запрос нейросети и возвращает ответ."""

    client = get_groq_client()

    system_message: ChatCompletionSystemMessageParam = {
        "role": "system",
        "content": (
            "Ты интеллектуальный помощник RenovateIQ. "
            "Помогаешь анализировать запросы на ремонт "
            "и извлекать параметры помещений."
        ),
    }

    user_message: ChatCompletionUserMessageParam = {
        "role": "user",
        "content": prompt,
    }

    messages = [system_message, user_message]

    response = client.chat.completions.create(
        model="openai/gpt-oss-20b",
        messages=messages,
        temperature=0.2,
        max_completion_tokens=1000,
    )

    answer = response.choices[0].message.content

    if answer is None:
        raise ValueError("Groq вернул пустой ответ")

    return answer


def extract_room_parameters(description: str) -> dict[str, int | float | None]:
    """Извлекает размеры помещения из описания пользователя."""

    if not isinstance(description, str) or not description.strip():
        raise ValueError("Описание помещения не должно быть пустым")

    client = get_groq_client()

    system_message: ChatCompletionSystemMessageParam = {
        "role": "system",
        "content": (
            "Ты помощник RenovateIQ. "
            "Извлекай из описания размеры помещения. "
            "Возвращай только JSON с полями "
            "length, width, height. "
            "Значения должны быть числами в метрах. "
            "Если параметр неизвестен, верни null. "
            "Не придумывай отсутствующие размеры."
        ),
    }

    user_message: ChatCompletionUserMessageParam = {
        "role": "user",
        "content": description,
    }

    messages = [system_message, user_message]

    response = client.chat.completions.create(
        model="openai/gpt-oss-20b",
        messages=messages,
        response_format={"type": "json_object"},
        temperature=0,
        max_completion_tokens=300,
    )

    content = response.choices[0].message.content

    if content is None:
        raise ValueError("Groq вернул пустой ответ")

    try:
        result = json.loads(content)
    except json.JSONDecodeError as error:
        raise ValueError("Groq вернул некорректный JSON") from error

    if not isinstance(result, dict):
        raise ValueError("Ответ должен быть JSON-объектом")

    required_fields = ("length", "width", "height")

    for field in required_fields:
        if field not in result:
            raise ValueError(f"Отсутствует параметр: {field}")

        value = result[field]

        if value is not None:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"Некорректное значение: {field}")

            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"Некорректный размер: {field}")

    # Проверяем, что все размеры определены
    missing_fields = [
        field
        for field in required_fields
        if result[field] is None
    ]

    if missing_fields:
        raise ValueError(
            "Не удалось определить размеры: "
            + ", ".join(missing_fields)
        )

    return result


if __name__ == "__main__":
    description = (
        "Комната длиной 5 метров, шириной 4 метра, "
        "высота потолка 2.7 метра."
    )

    try:
        parameters = extract_room_parameters(description)

        print("Извлечённые параметры:")
        print(json.dumps(parameters, indent=2, ensure_ascii=False))

    except Exception as error:
        print("Ошибка:", type(error).__name__)
        print(error)
