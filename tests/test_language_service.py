import unittest
from unittest.mock import patch

import httpx
from pydantic import BaseModel

from language_service import BASE_URL, ModelClient, ModelError


class Parameters(BaseModel):
    width: float


class ModelClientTests(unittest.TestCase):
    @patch("language_service.httpx.post")
    def test_validates_model_output(self, post):
        request = httpx.Request("POST", BASE_URL)
        post.side_effect = [
            httpx.Response(200, json={"choices": [{"message": {"content": '{"width": 3}'}}]}, request=request),
            httpx.Response(200, json={"choices": [{"message": {"content": '{"width": "unknown"}'}}]}, request=request),
        ]
        client = ModelClient()
        self.assertEqual(client.request("Извлеки ширину", "Ширина 3 м", Parameters).width, 3)
        with self.assertRaisesRegex(ModelError, "неподходящего формата"):
            client.request("Извлеки ширину", "Ширина неизвестна", Parameters)

    @patch("language_service.httpx.post", side_effect=httpx.ReadTimeout("internal details"))
    def test_timeout_has_user_facing_message(self, _post):
        with self.assertRaisesRegex(ModelError, "не ответила вовремя"):
            ModelClient().request("Извлеки ширину", "Ширина 3 м", Parameters)
