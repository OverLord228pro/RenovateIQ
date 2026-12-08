import json
import os
import unittest
from unittest.mock import patch

import httpx
from openai import OpenAI
from pydantic import BaseModel

from xai_provider import BASE_URL, GrokClient, GrokError


class Answer(BaseModel):
    answer: str


class GrokTests(unittest.TestCase):
    def make_client(self, handler):
        client = GrokClient(api_key="mock-key")
        self.assertEqual(client.client.max_retries, 1)
        client.client.close()
        client.client = OpenAI(
            api_key="mock-key", base_url=BASE_URL, max_retries=0,
            http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        )
        self.addCleanup(client.client.close)
        return client

    def reply(self, body):
        return {
            "id": "test", "created_at": 0, "model": "grok-test", "object": "response",
            "status": "completed", "output": [{
                "type": "message", "id": "message", "role": "assistant", "status": "completed",
                "content": [{"type": "output_text", "annotations": [], "text": json.dumps(body)}],
            }],
        }

    def test_structured_request(self):
        def handler(request):
            self.assertEqual(str(request.url), "https://api.x.ai/v1/responses")
            body = json.loads(request.content)
            self.assertEqual(body["model"], "grok-test")
            self.assertFalse(body["store"])
            self.assertEqual(body["text"]["format"]["type"], "json_schema")
            self.assertEqual(body["text"]["format"]["schema"]["required"], ["answer"])
            return httpx.Response(200, json=self.reply({"answer": "Да"}))

        with patch.dict(os.environ, {"XAI_MODEL": "grok-test"}):
            self.assertEqual(self.make_client(handler).request("system", "user", Answer).answer, "Да")

    def test_missing_key_and_invalid_input(self):
        with patch("xai_provider.load_dotenv"), patch.dict(os.environ, {"XAI_API_KEY": ""}):
            with self.assertRaisesRegex(GrokError, "XAI_API_KEY"):
                GrokClient()
        client = self.make_client(lambda request: self.fail("Пустой запрос ушёл в сеть"))
        with self.assertRaisesRegex(GrokError, "пустым"):
            client.request("system", " ", Answer)

    def test_invalid_response(self):
        client = self.make_client(lambda request: httpx.Response(200, json=self.reply({"wrong": 1})))
        with self.assertRaisesRegex(GrokError, "неподходящего формата"):
            client.request("system", "user", Answer)

    def test_existing_groq_key_is_rejected_locally(self):
        variables = {"XAI_API_KEY": "mock-legacy-key", "GROQ_API_KEY": "mock-legacy-key"}
        with patch("xai_provider.load_dotenv"), patch.dict(os.environ, variables):
            with self.assertRaisesRegex(GrokError, "одинаковое значение"):
                GrokClient()

    def test_bad_request_distinguishes_invalid_key_from_schema(self):
        for message, hint in (
            ("Incorrect API key provided: PRIVATE", "отклонила API-ключ"),
            ("Invalid JSON schema: PRIVATE", "Проверьте модель"),
        ):
            with self.subTest(message=message):
                client = self.make_client(
                    lambda request: httpx.Response(400, json={"error": {"message": message}})
                )
                with self.assertRaisesRegex(GrokError, hint) as caught:
                    client.request("system", "user", Answer)
                self.assertNotIn("PRIVATE", str(caught.exception))

    def test_rate_limit_auth_and_unavailability(self):
        for status, expected in ((429, "лимит"), (401, "доступ"), (503, "недоступен")):
            with self.subTest(status=status):
                client = self.make_client(
                    lambda request: httpx.Response(status, json={"error": {"message": "PRIVATE"}})
                )
                with self.assertRaisesRegex(GrokError, expected) as caught:
                    client.request("system", "user", Answer)
                self.assertNotIn("PRIVATE", str(caught.exception))

    def test_timeout(self):
        def handler(request):
            raise httpx.ReadTimeout("PRIVATE", request=request)

        with self.assertRaisesRegex(GrokError, "вовремя"):
            self.make_client(handler).request("system", "user", Answer)
