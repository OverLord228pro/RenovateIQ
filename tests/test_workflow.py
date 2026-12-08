import json
import unittest
from pathlib import Path
from unittest.mock import patch

from pydantic import ValidationError

from estimator import load_material_catalog
from estimator.materials import LAMINATE_ID
from estimator.models import MaterialPackage
from renovateiq.contracts import ProjectRequest
from renovateiq.workflow import run_project

EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "defense"


def request(name="01_within_budget"):
    return ProjectRequest.model_validate_json((EXAMPLES / f"{name}.json").read_bytes())


class WorkflowTests(unittest.TestCase):
    def test_offline_handoff_openings_packages_and_delivery(self):
        with patch("designer.designer.ModelClient", side_effect=AssertionError("API in offline")), patch(
            "inspector.inspector_agent.ModelClient", side_effect=AssertionError("API in offline")
        ):
            report = run_project(request(), mode="offline")
        self.assertEqual(report["stop_reason"], "within_itemized_budget")
        self.assertEqual(len(report["attempts"]), 1)
        self.assertEqual(report["estimate"]["total"], 15945.60)
        estimate = report["estimate"]["rooms"]["Спальня"]["estimate"]
        self.assertEqual(estimate["wall_area"], 34.8)
        self.assertEqual(estimate["floor_area"], 12)
        items = {item["work_type"]: item for item in estimate["materials"]}
        self.assertEqual(items["грунтование стен"]["required_quantity"], 6.96)
        self.assertEqual(items["шпаклевание стен"]["package_count"], 2)
        self.assertEqual(items["укладка ламината"]["quantity"], 13.2)
        self.assertIsNone(items["укладка ламината"]["package_count"])
        self.assertIsNone(items["укладка ламината"]["price_date"])
        self.assertTrue(items["укладка ламината"]["price_source"])
        self.assertEqual(report["schedule"]["changes"][0]["id"], "room-1:laminate")
        self.assertEqual(report["schedule"]["changes"][0]["old_start"], "2026-12-10")
        self.assertEqual(report["schedule"]["changes"][0]["new_start"], "2026-12-14")
        self.assertTrue(all(report["schedule"]["costed_tasks"].values()))
        self.assertFalse(report["estimate"]["full_budget_verified"])

    def test_alternative_and_limit(self):
        data = request("02_alternative")
        result = run_project(data, mode="offline")
        self.assertEqual(result["estimate"]["total"], 14157)
        first, second = result["attempts"]
        self.assertTrue(any(flag["code"] == "budget_overrun" and flag["severity"] == "CRITICAL"
                            for flag in first["audit"]["findings"]))
        self.assertFalse(second["audit"]["budget_exceeded"])
        self.assertEqual(result["concept"]["rooms"][0]["floor_material"], "linoleum")
        self.assertTrue(any(task["id"] == "room-1:linoleum" for task in result["schedule"]["tasks"]))
        limited = run_project(data.model_copy(update={"max_attempts": 1}), mode="offline")
        self.assertEqual(limited["stop_reason"], "attempt_limit")
        self.assertEqual(limited["estimate"]["overrun"], 945.60)

    def test_no_alternative_and_best_remaining(self):
        data = request("03_no_alternative")
        result = run_project(data, mode="offline")
        self.assertEqual(result["stop_reason"], "no_cheaper_permitted_alternative")
        self.assertEqual(result["estimate"]["overrun"], 5945.60)
        self.assertEqual(len(result["attempts"]), 1)
        best = run_project(data.model_copy(update={"allowed_floor_finishes": ["laminate", "linoleum"]}),
                           mode="offline")
        self.assertEqual(best["estimate"]["overrun"], 4157)
        self.assertEqual(len(best["attempts"]), 2)
        self.assertTrue(best["unresolved_risks"])

    def test_known_pack_size_rounds_purchase_cost(self):
        catalog = load_material_catalog()
        laminate = next(item for item in catalog.materials if item.id == LAMINATE_ID)
        laminate.package = MaterialPackage(quantity="2.4", unit="м²")
        actual = run_project(request(), mode="offline", catalog=catalog)
        item = actual["estimate"]["rooms"]["Спальня"]["estimate"]["materials"][-1]
        self.assertEqual(item["package_count"], 6)
        self.assertEqual(item["quantity"], 14.4)
        self.assertEqual(item["total_cost"], 10771.20)

    def test_missing_price_makes_totals_partial(self):
        catalog = load_material_catalog()
        next(item for item in catalog.materials if item.id == LAMINATE_ID).price = None
        actual = run_project(request(), mode="offline", catalog=catalog)
        self.assertEqual(actual["stop_reason"], "incomplete_estimate")
        self.assertFalse(actual["schedule"]["costed_tasks"]["room-1:laminate"])
        self.assertTrue(any("отсутствует цена" in flag["message"] for flag in actual["audit"]["findings"]))

    def test_invalid_openings_and_duplicates(self):
        data = json.loads((EXAMPLES / "01_within_budget.json").read_bytes())
        data["rooms"][0]["windows_area"] = 100
        with self.assertRaises(ValidationError):
            ProjectRequest.model_validate(data)
        data["rooms"][0]["windows_area"] = 1
        data["rooms"] *= 2
        with self.assertRaisesRegex(ValidationError, "уникальные"):
            ProjectRequest.model_validate(data)

    def test_hazards_are_blocked(self):
        for hazard in ("live_wiring", "gas_line", "load_bearing_wall"):
            with self.subTest(hazard=hazard):
                data = request().model_copy(update={"hazards": [hazard]})
                result = run_project(data, mode="offline")
                self.assertEqual(result["stop_reason"], "safety_blocked")
                self.assertFalse(result["admissible_variant"])
                self.assertIn(hazard, [flag["code"] for flag in result["audit"]["findings"]])

    def test_upstream_delay_replans_successors(self):
        from datetime import date

        data = request().model_copy(update={"delivery_delays": {"primer": date(2026, 12, 14)}})
        result = run_project(data, mode="offline")
        self.assertEqual({row["id"] for row in result["schedule"]["changes"]},
                         {"room-1:primer", "room-1:putty", "room-1:paint", "room-1:laminate"})
        self.assertEqual(result["schedule"]["validation_issues"], [])

    def test_baseboards_and_underlay_keep_counts_and_dependencies(self):
        result = run_project(request("04_accessories"), mode="offline")
        lines = result["estimate"]["rooms"]["Спальня"]["estimate"]["materials"]
        items = {item["work_type"]: item for item in lines}
        self.assertEqual(result["estimate"]["total"], 21973.60)
        self.assertEqual(items["укладка подложки"]["package_count"], 2)
        self.assertEqual(items["монтаж плинтуса"]["quantity"], 7)
        self.assertEqual(items["монтаж плинтуса"]["total_cost"], 1477)
        self.assertTrue(items["монтаж плинтуса"]["package_inferred_from_name"])
        self.assertEqual(result["schedule"]["dependencies"]["room-1:laminate"], ["room-1:underlay"])
        self.assertEqual(result["schedule"]["dependencies"]["room-1:baseboard"], ["room-1:laminate"])

    def test_unsafe_alternative_does_not_replace_first(self):
        data = request("02_alternative")
        from renovateiq.workflow import design_project

        risk = {"context_risks": [{"level": "BLOCKER", "reason": "Проверка", "source": None}]}
        with patch("renovateiq.workflow.generate_design", return_value=design_project(data, "offline")), patch(
            "inspector.inspector_agent.RenovateInspectorAgent.ask_model",
            side_effect=[{"context_risks": []}, risk],
        ):
            result = run_project(data, mode="live")
        self.assertEqual(result["stop_reason"], "safety_blocked")
        self.assertTrue(result["admissible_variant"])
        self.assertEqual(result["estimate"]["total"], 15945.60)
        self.assertEqual(result["unresolved_risks"][-1]["message"], "Проверка")
