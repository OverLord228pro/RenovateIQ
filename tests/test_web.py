from unittest import SkipTest, TestCase

try:
    from fastapi.testclient import TestClient
except ImportError as error:
    raise SkipTest("Веб-тесты требуют requirements-web.txt") from error

from renovateiq.web import app


class WebTests(TestCase):
    def setUp(self):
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

    def test_chat_blocks_hazard(self):
        answer = self.client.post("/api/chat", json={"message": "Хочу снести несущую стену"})
        self.assertEqual(answer.status_code, 200)
        self.assertEqual(answer.json()["status"], "blocked")
