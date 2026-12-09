import json
import os
from pathlib import Path
from typing import TypeVar

import httpx
from dotenv import load_dotenv
from pydantic import BaseModel

BASE_URL = "https://text.pollinations.ai/v1/chat/completions"
DEFAULT_MODEL = "openai-fast"
Schema = TypeVar("Schema", bound=BaseModel)


class ModelError(ValueError):
    """Ошибка облачного разбора, которую можно показать пользователю."""


class ModelRateLimit(ModelError):
    def __init__(self, retry_after: int):
        super().__init__("Облачная модель временно ограничила частоту запросов.")
        self.retry_after = retry_after


def load_local_env() -> None:
    load_dotenv(Path(__file__).with_name(".env"), override=False)


def configured_model() -> str:
    load_local_env()
    return os.getenv("RENOVATEIQ_MODEL", "").strip() or DEFAULT_MODEL


class ModelClient:
    def request(self, system: str, user: str, schema: type[Schema] | None = None) -> Schema | str:
        if not user.strip():
            raise ModelError("Описание не должно быть пустым.")
        if schema is not None:
            system += "\nВерни JSON по схеме: " + json.dumps(
                schema.model_json_schema(), ensure_ascii=False, separators=(",", ":"),
            )
        if len(system) + len(user) > 15_000:
            raise ModelError("Описание и параметры проекта превышают допустимый объём запроса.")
        payload = {
            "model": configured_model(),
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
            "max_tokens": 1500,
        }
        if schema is not None:
            payload["response_format"] = {"type": "json_object"}
        try:
            response = httpx.post(BASE_URL, json=payload, follow_redirects=False, timeout=22)
            response.raise_for_status()
            message = response.json()["choices"][0]["message"]["content"]
            if not isinstance(message, str) or not message.strip():
                raise ValueError("Empty content")
            return schema.model_validate_json(message) if schema is not None else message
        except httpx.TimeoutException:
            raise ModelError("Облачная модель не ответила вовремя.") from None
        except httpx.HTTPStatusError as error:
            if error.response.status_code in {402, 429}:
                retry = error.response.headers.get("Retry-After", "")
                raise ModelRateLimit(max(1, int(retry)) if retry.isdecimal() else 45) from None
            raise ModelError("Облачная модель сейчас недоступна.") from None
        except httpx.RequestError:
            raise ModelError("Не удалось подключиться к облачной модели.") from None
        except (LookupError, TypeError, ValueError):
            raise ModelError("Модель вернула ответ неподходящего формата.") from None
