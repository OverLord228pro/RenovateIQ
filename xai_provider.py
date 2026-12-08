"""Общий клиент xAI Responses API для агентов RenovateIQ."""

import os
import re
from pathlib import Path
from typing import TypeVar

from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError

DEFAULT_MODEL = "grok-4.7"
BASE_URL = "https://api.x.ai/v1"
Schema = TypeVar("Schema", bound=BaseModel)
INVALID_KEY = re.compile(
    r"\b(?:incorrect|invalid)\b.{0,30}\bapi[ _-]+key\b"
    r"|\bapi[ _-]+key\b.{0,30}\b(?:incorrect|invalid)\b"
    r"|\b(?:unauthenticated|unauthorized)\b",
    re.IGNORECASE,
)


class GrokError(ValueError):
    """Безопасное сообщение об ошибке провайдера для CLI и отчётов."""


def load_local_env() -> None:
    load_dotenv(Path(__file__).with_name(".env"), override=False)


def configured_model() -> str:
    load_local_env()
    return os.getenv("XAI_MODEL", "").strip() or DEFAULT_MODEL


class GrokClient:
    def __init__(self, *, api_key: str | None = None, timeout: int = 60, max_retries: int = 1):
        self.model = configured_model()
        key = (os.getenv("XAI_API_KEY", "") if api_key is None else api_key).strip()
        if not key:
            raise GrokError("Укажите XAI_API_KEY для живого режима Grok.")
        if key == os.getenv("GROQ_API_KEY", "").strip():
            raise GrokError(
                "В XAI_API_KEY и GROQ_API_KEY записано одинаковое значение. "
                "Для прямого подключения укажите ключ xAI."
            )
        from openai import OpenAI

        self.client = OpenAI(api_key=key, base_url=BASE_URL, timeout=timeout, max_retries=max_retries)

    def request(
        self, system: str, user: str, schema: type[Schema] | None = None
    ) -> Schema | str:
        if not user.strip():
            raise GrokError("Описание для Grok не должно быть пустым.")
        from openai import (
            APIConnectionError,
            APIResponseValidationError,
            APIStatusError,
            APITimeoutError,
            AuthenticationError,
            BadRequestError,
            PermissionDeniedError,
            RateLimitError,
        )

        arguments = {
            "model": self.model,
            "input": [{"role": "system", "content": system},
                      {"role": "user", "content": user}],
            "store": False,
        }
        try:
            if schema is not None:
                response = self.client.responses.parse(**arguments, text_format=schema)
                if response.status != "completed" or not isinstance(response.output_parsed, schema):
                    raise GrokError("Grok не вернул завершённый ответ по заданной схеме.")
                return response.output_parsed
            response = self.client.responses.create(**arguments)
            if response.status != "completed" or not response.output_text.strip():
                raise GrokError("Grok не вернул завершённый текстовый ответ.")
            return response.output_text
        except APITimeoutError:
            raise GrokError("Grok не ответил вовремя.") from None
        except RateLimitError:
            raise GrokError("Достигнут лимит запросов Grok. Повторите позже.") from None
        except (AuthenticationError, PermissionDeniedError):
            raise GrokError("xAI отклонила доступ. Проверьте ключ и разрешения команды.") from None
        except BadRequestError as error:
            if INVALID_KEY.search(str(error.body or "")):
                raise GrokError("xAI отклонила API-ключ. Проверьте XAI_API_KEY.") from None
            raise GrokError("xAI отклонила запрос. Проверьте модель и поддержку схемы.") from None
        except (APIConnectionError, APIStatusError):
            raise GrokError("API Grok недоступен или модель не найдена.") from None
        except (ValidationError, APIResponseValidationError):
            raise GrokError("Grok вернул ответ неподходящего формата.") from None
