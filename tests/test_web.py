from unittest import SkipTest, TestCase
from unittest.mock import patch

try:
    import httpx
    from fastapi.testclient import TestClient
except ImportError as error:
    raise SkipTest("Веб-тесты требуют requirements-web.txt") from error

from renovateiq.web import app
from renovateiq.chat import ChatDraft, ChatRoom
from xai_provider import GrokError


class WebTests(TestCase):
    def setUp(self):
        context = patch.dict("os.environ", {"RENOVATEIQ_CHAT_PROVIDER": "off"})
        context.start()
        self.addCleanup(context.stop)
        self.client = TestClient(app)

    def test_api_resolves_budget_alternative(self):
        self.assertEqual(self.client.get("/api/health").json(), {"status": "ok"})
        examples = self.client.get("/api/examples").json()
        self.assertEqual(len(examples), 4)
        project = self.client.get("/api/examples/saving").json()
        response = self.client.post("/api/reports", json={"project": project, "mode": "offline"})
        self.assertEqual(response.status_code, 200)
        report = response.json()
        self.assertEqual(report["estimate"]["total"], 14157)
        self.assertEqual(report["decision"]["material_savings"], 1788.60)
        self.assertEqual(len(report["attempts"]), 2)

    def test_api_returns_clear_validation_errors(self):
        self.assertEqual(self.client.get("/api/examples/unknown").status_code, 404)
        project = self.client.get("/api/examples/standard").json()
        project["rooms"][0]["doors_area"] = 150
        response = self.client.post("/api/reports", json={"project": project})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["issues"][0]["field"], "project.rooms.0")

    def test_app_serves_frontend(self):
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn("Что будем ремонтировать?", page.text)
        self.assertEqual(self.client.get("/app.js").status_code, 200)
        self.assertEqual(self.client.get("/styles.css").status_code, 200)

    def test_chat_clarifies_then_calculates_from_conversation(self):
        first = self.client.post("/api/chat", json={"message": "Спальня 4 × 3 × 2,7 м, двери 2 м², окна 1 м², плотность краски 1,4"})
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json()["status"], "clarify")
        second = self.client.post("/api/chat", json={"draft": first.json()["draft"], "message": "15 000"})
        self.assertEqual(second.status_code, 200)
        report = second.json()["report"]
        self.assertEqual(report["estimate"]["total"], 14157)
        self.assertEqual(len(report["attempts"]), 2)
        self.assertFalse(second.json()["conversation_closed"])

    def test_chat_closes_after_limit_and_keeps_final_report(self):
        response = self.client.post("/api/chat", json={
            "message": "Спальня 4 × 3 × 2,7 м, двери 2 м², окна 1 м², плотность краски 1,4, бюджет 10 000 ₽",
        }).json()
        self.assertEqual(response["status"], "ready")
        self.assertTrue(response["conversation_closed"])
        self.assertEqual(response["report"]["stop_reason"], "attempt_limit")
        self.assertEqual(response["report"]["estimate"]["total"], 14157)

    def test_design_respects_style_and_colors_through_budget_followup(self):
        first = self.client.post("/api/chat", json={
            "message": "Спальня 4 × 3 × 2,7 м, хочу лофт; цвета: графитовый, терракотовый",
        }).json()
        self.assertEqual(first["status"], "clarify")
        second = self.client.post("/api/chat", json={"draft": first["draft"], "message": "30 000"}).json()
        concept = second["report"]["concept"]
        self.assertEqual(concept["style"], "Лофт")
        self.assertEqual(concept["color_palette"], ["графитовый", "терракотовый"])
        self.assertTrue(concept["rooms"][0]["design_notes"])

    def test_design_defaults_differ_for_bedroom_and_kitchen(self):
        concepts = [
            self.client.post("/api/chat", json={"message": f"{room} 4 × 3 × 2,7 м, бюджет 30 000 ₽"}).json()["report"]["concept"]
            for room in ("Спальня", "Кухня")
        ]
        self.assertNotEqual(concepts[0]["style"], concepts[1]["style"])
        self.assertNotEqual(concepts[0]["color_palette"], concepts[1]["color_palette"])

    def test_chat_blocks_hazard(self):
        answer = self.client.post("/api/chat", json={"message": "Хочу снести несущую стену"})
        self.assertEqual(answer.status_code, 200)
        self.assertEqual(answer.json()["status"], "blocked")

    def test_chat_understands_room_and_four_openings(self):
        response = self.client.post("/api/chat", json={
            "message": "Хочу спальную семь на семь высотой три метра дверные проемы 4 штуки по 2 метра в высоту 1 метр в длину.",
        }).json()
        self.assertEqual(response["status"], "clarify")
        room = response["draft"]["rooms"][0]
        self.assertEqual((room["length"], room["width"], room["height"], room["doors_area"]), (7, 7, 3, 8))
        self.assertIn("двери 8 м²", response["message"])
        self.assertIn("бюджет", response["message"])

    @patch("renovateiq.chat_provider.provider_name", return_value="xai")
    @patch("renovateiq.chat_provider.GrokClient")
    def test_chat_calls_grok_with_validated_output_and_local_fallback(self, client, _provider):
        grok = client.return_value
        grok.request.return_value = ChatDraft(
            rooms=[ChatRoom(length=7, width=7, height=3, doors_area=8)], budget=180_000,
        )
        response = self.client.post("/api/chat", json={"message": "В расчёт берём то, о чём договорились."}).json()
        self.assertEqual(response["provider"], "xai")
        self.assertEqual(response["status"], "ready")
        self.assertIs(grok.request.call_args.args[2], ChatDraft)
        self.assertIn("договорились", grok.request.call_args.args[1])
        grok.request.side_effect = GrokError("Провайдер временно недоступен")
        fallback = self.client.post("/api/chat", json={"message": "Кухня 4 × 3 × 2,7 м, бюджет 22 000 ₽"}).json()
        self.assertEqual(fallback["provider"], "fallback")
        self.assertEqual(fallback["status"], "ready")

    def test_catalog_search_shows_source_and_dated_retail_price(self):
        all_materials = self.client.get("/api/catalog").json()
        self.assertEqual(all_materials["total"], 176)
        self.assertEqual(sum(bool(item["technical_url"]) for item in all_materials["materials"]), 47)
        result = self.client.get("/api/catalog", params={"q": "tarkett", "verified": True}).json()
        self.assertEqual(result["catalog_size"], 176)
        self.assertEqual(result["total"], 10)
        for material in result["materials"]:
            self.assertTrue(material["technical_url"].startswith("https://shop.tarkett.ru/"))
            self.assertEqual(material["price"]["source_url"], material["technical_url"])
            self.assertEqual(material["price"]["region"], "Москва")

    @patch("renovateiq.chat_provider.provider_name", return_value="ollama")
    @patch("renovateiq.chat_provider.httpx.post")
    def test_chat_sends_json_schema_to_ollama(self, post, _provider):
        answer = ChatDraft(rooms=[ChatRoom(length=2, width=3, height=2.5)])
        post.return_value = httpx.Response(
            200, json={"message": {"content": answer.model_dump_json()}},
            request=httpx.Request("POST", "http://127.0.0.1:11434/api/chat"),
        )
        response = self.client.post("/api/chat", json={"message": "Два на три, потолок два с половиной."}).json()
        self.assertEqual(response["status"], "clarify")
        self.assertEqual(response["provider"], "ollama")
        self.assertEqual(response["draft"]["rooms"][0]["height"], 2.5)
        self.assertTrue(post.call_args.args[0].endswith("/api/chat"))
        self.assertIn("rooms", post.call_args.kwargs["json"]["format"]["properties"])

    @patch.dict("os.environ", {"RENOVATEIQ_CHAT_PROVIDER": "pollinations"})
    @patch("renovateiq.chat_provider.httpx.post")
    def test_chat_uses_pollinations_and_falls_back_when_classic_has_a_limit(self, post):
        from renovateiq.chat_provider import POLLINATIONS_URL

        model_draft = ChatDraft(rooms=[ChatRoom(length=7, width=7, height=3, doors_area=8)])
        request = httpx.Request("POST", POLLINATIONS_URL)
        post.side_effect = [
            httpx.Response(200, json={"choices": [{"message": {"content": model_draft.model_dump_json()}}]}, request=request),
            httpx.Response(402, headers={"Retry-After": "45"}, request=request),
        ]
        self.assertEqual(self.client.get("/api/chat/config").json()["provider"], "pollinations")
        first = self.client.post("/api/chat", json={"message": "Спальня семь на семь"}).json()
        self.assertEqual(first["provider"], "pollinations")
        self.assertEqual(first["draft"]["rooms"][0]["doors_area"], 8)
        self.assertEqual(post.call_args.args[0], POLLINATIONS_URL)
        self.assertEqual(post.call_args.kwargs["json"]["response_format"], {"type": "json_object"})

        second = self.client.post("/api/chat", json={"draft": first["draft"], "message": "180 000"}).json()
        self.assertEqual(second["provider"], "fallback")
        self.assertEqual(second["status"], "ready")
