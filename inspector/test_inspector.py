import unittest

from inspector.inspector_agent import RenovateInspectorAgent


class InspectorTests(unittest.TestCase):
    def setUp(self):
        self.inspector = RenovateInspectorAgent()

    def test_budget_overrun(self):
        flags = self.inspector.audit_budget_and_materials(
            {"max_budget": 500_000}, {"total_estimated": 620_000, "reserve": 5_000}, [],
        )
        self.assertIn(("budget_overrun", "CRITICAL"), {
            (flag["code"], flag["severity"]) for flag in flags
        })

    def test_wrong_technology_sequences(self):
        for code, rule in self.inspector.HARD_TECH_RULES.items():
            with self.subTest(rule=code):
                timeline = [{"name": rule["after"]}, {"name": rule["before"]}]
                self.assertEqual(self.inspector.audit_timeline(timeline)[0]["code"], code)
                self.assertEqual(self.inspector.audit_timeline(list(reversed(timeline))), [])

    def test_structured_hazards(self):
        flags = self.inspector.audit_hazards(["live_wiring", "gas_line", "load_bearing_wall"])
        self.assertEqual([flag["severity"] for flag in flags], ["BLOCKER"] * 3)


if __name__ == "__main__":
    unittest.main()
