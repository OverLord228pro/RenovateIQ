from unittest import SkipTest, TestCase
from unittest.mock import patch

try:
    import httpx
    from fastapi.testclient import TestClient
except ImportError as error:
    raise SkipTest("Веб-тесты требуют requirements-web.txt") from error

from language_service import BASE_URL
from renovateiq.chat import ChatDraft, ChatRoom, ModelTurn
from renovateiq.web import app


def room(**changes):
    fields = {
        "name": "Спальня", "length": 4, "width": 3, "height": 2.7,
        "doors_area": 2, "windows_area": 1, "paint_density_kg_per_l": 1.4,
    }
    return ChatRoom(**(fields | changes))


class WebTests(TestCase):
    def setUp(self):
        context = patch.dict("os.environ", {"RENOVATEIQ_CHAT_PROVIDER": "pollinations"})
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

    @patch("renovateiq.chat_provider.ModelClient.request")
    def test_chat_asks_optional_details_before_calculation(self, model):
        first_draft = ChatDraft(rooms=[room()], budget=26_000)
        second_draft = ChatDraft(
            rooms=[room(baseboard="yes", baseboard_segments_m=[4, 4, 3, 2], include_laminate_underlay=True)],
            budget=26_000, preferred_styles="лофт", preferred_floor="laminate",
        )
        model.side_effect = [ModelTurn(draft=first_draft), ModelTurn(draft=second_draft)]
        first = self.client.post("/api/chat", json={"message": "Спальня 4 × 3 × 2,7 м, бюджет 26 000 ₽"}).json()
        self.assertEqual(first["status"], "clarify")
        for topic in ("стиль", "покрытие", "плинтусы"):
            self.assertIn(topic, first["message"])
        second = self.client.post("/api/chat", json={
            "draft": first["draft"], "message": "Лофт, ламинат, с подложкой, плинтус 4, 4, 3 и 2 метра.",
        }).json()
        self.assertEqual(second["status"], "ready")
        self.assertEqual(second["report"]["concept"]["style"], "Лофт")
        self.assertEqual(second["report"]["estimate"]["total"], 21973.60)
        self.assertFalse(second["conversation_closed"])
        self.assertIn("previous_question", model.call_args.args[1])
        self.assertIn("стиль", model.call_args.args[1])

    @patch("renovateiq.chat_provider.ModelClient.request")
    def test_chat_closes_after_limit_and_keeps_final_report(self, model):
        model.return_value = ModelTurn(draft=ChatDraft(
            rooms=[room(baseboard="no", include_laminate_underlay=False)],
            budget=10_000, preferred_styles="auto", preferred_floor="laminate",
        ))
        response = self.client.post("/api/chat", json={"message": "Бюджет 10 000 ₽"}).json()
        self.assertTrue(response["conversation_closed"])
        self.assertEqual(response["report"]["stop_reason"], "attempt_limit")
        self.assertEqual(response["report"]["estimate"]["total"], 14157)

    @patch("renovateiq.chat_provider.ModelClient.request")
    def test_chat_blocks_hazard(self, model):
        model.return_value = ModelTurn(draft=ChatDraft(hazards=["load_bearing_wall"]))
        answer = self.client.post("/api/chat", json={"message": "Хочу снести несущую стену"})
        self.assertEqual(answer.status_code, 200)
        self.assertEqual(answer.json()["status"], "blocked")

    def test_catalog_search_shows_source_and_dated_retail_price(self):
        all_materials = self.client.get("/api/catalog").json()
        self.assertEqual(all_materials["total"], 191)
        self.assertEqual(sum(bool(item["technical_url"]) for item in all_materials["materials"]), 62)
        result = self.client.get("/api/catalog", params={"q": "tarkett паркетная", "verified": True}).json()
        self.assertEqual(result["catalog_size"], 191)
        self.assertEqual(result["total"], 15)
        for material in result["materials"]:
            self.assertTrue(material["technical_url"].startswith("https://shop.tarkett.ru/"))
            self.assertEqual(material["price"]["source_url"], material["technical_url"])
            self.assertEqual(material["price"]["region"], "Москва")

    @patch("renovateiq.chat_provider.ModelClient.request")
    def test_catalog_query_uses_the_local_sources(self, model):
        model.return_value = ModelTurn(draft=ChatDraft(), catalog_query="Tarkett паркетная")
        response = self.client.post("/api/chat", json={"message": "Покажите паркетную доску Tarkett"}).json()
        self.assertEqual(response["status"], "catalog")
        self.assertEqual(len(response["materials"]), 6)
        self.assertTrue(all(item["technical_url"] for item in response["materials"]))

    @patch("language_service.httpx.post")
    def test_chat_requires_a_model_response_even_for_simple_budget_followup(self, post):
        parsed = ModelTurn(draft=ChatDraft(rooms=[room(length=7, width=7, height=3, doors_area=8)]))
        request = httpx.Request("POST", BASE_URL)
        post.side_effect = [
            httpx.Response(200, json={"choices": [{"message": {"content": parsed.model_dump_json()}}]}, request=request),
            httpx.Response(402, headers={"Retry-After": "45"}, request=request),
        ]
        self.assertEqual(self.client.get("/api/chat/config").json()["provider"], "pollinations")
        first = self.client.post("/api/chat", json={"message": "Спальня семь на семь"}).json()
        self.assertEqual(first["provider"], "pollinations")
        self.assertEqual(first["draft"]["rooms"][0]["doors_area"], 8)
        self.assertEqual(post.call_args.args[0], BASE_URL)
        second = self.client.post("/api/chat", json={"draft": first["draft"], "message": "180 000"})
        self.assertEqual(second.status_code, 429)
        self.assertEqual(second.headers["Retry-After"], "45")
        self.assertNotIn("draft", second.json())
        self.assertNotIn("report", second.json())

    @patch("renovateiq.chat_provider.ModelClient.request")
    def test_requested_parquet_is_costed_then_substituted(self, model):
        model.return_value = ModelTurn(draft=ChatDraft(
            rooms=[room(baseboard="no")], budget=15_000, preferred_styles="auto",
            preferred_floor="parquet", allow_alternative=True,
        ))
        response = self.client.post("/api/chat", json={"message": "Нужна паркетная доска, но можно заменить."}).json()
        report = response["report"]
        self.assertEqual(report["attempts"][0]["floor_finishes"]["Спальня"], "parquet")
        self.assertGreater(report["attempts"][0]["total"], 15_000)
        self.assertEqual(report["estimate"]["total"], 14157)
