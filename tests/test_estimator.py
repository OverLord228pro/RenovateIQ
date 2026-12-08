import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from pydantic import ValidationError

from estimator import (
    DesignerEstimateRequest,
    load_material_catalog,
    run_estimator,
)
from estimator.llm_client import (
    extract_room_parameters,
    parse_room_parameters,
)
from estimator.models import MaterialCatalog, RoomData


ROOT = Path(__file__).resolve().parents[1]


class Tests(unittest.TestCase):

    def test_dimension_limits(self):
        for field in ("length", "width", "height"):
            for value in (500.01, 1e40):
                with self.subTest(field=field, value=value):
                    data = {"length": 5, "width": 4, "height": 2.7}
                    data[field] = value

                    with self.assertRaises(ValidationError):
                        RoomData(**data)

        room = RoomData(length=500, width=500, height=500)
        self.assertEqual(room.length, 500)

    def test_cli_rejects_large_dimension(self):
        result = self.cli(
            text="Спальня\n1\n999999999999999999999999\nвыход\n"
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(
            "Значение не должно превышать 500.",
            result.stdout,
        )
    def setUp(self):
        self.catalog = load_material_catalog()
        request_path = ROOT / "examples" / "request.json"
        self.data = json.loads(
            request_path.read_text(encoding="utf-8-sig")
        )

    def calculate(self):
        request = DesignerEstimateRequest(**self.data)
        return run_estimator(request, self.catalog)

    def require_estimate(self, response):
        self.assertIsNotNone(
            response.estimate,
            msg=response.model_dump_json(indent=2),
        )
        return response.estimate

    def test_full(self):
        response = self.calculate()
        estimate = self.require_estimate(response)

        self.assertEqual(response.status, "ok")
        self.assertEqual(estimate.total_cost, 26118)
        self.assertEqual(response.budget_remaining, 273882)
        self.assertEqual(
            [item.quantity for item in estimate.materials],
            [22, 1, 2, 2],
        )

    def test_partial(self):
        del self.data["paint_density_kg_per_l"]

        response = self.calculate()
        estimate = self.require_estimate(response)

        self.assertEqual(response.status, "partial")
        self.assertEqual(estimate.total_cost, 18938)
        self.assertIsNone(response.budget_remaining)
        self.assertTrue(response.warnings)

    def test_unknown(self):
        self.data["work_types"].append("плитка")
        response = self.calculate()

        self.assertEqual(response.status, "partial")
        self.assertEqual(
            response.unsupported_work_types,
            ["плитка"],
        )

    def test_empty(self):
        self.data["work_types"] = []
        response = self.calculate()

        self.assertEqual(response.status, "no_estimate")
        self.assertIsNone(response.estimate)

    def test_duplicates(self):
        self.data["work_types"] = [
            " Укладка ламината ",
            "укладка ламината",
        ]

        response = self.calculate()
        estimate = self.require_estimate(response)

        self.assertEqual(estimate.total_cost, 16456)
        self.assertEqual(len(estimate.materials), 1)

    def test_geometry(self):
        invalid_values = [
            {"length": 0},
            {"width": float("nan")},
            {"doors_area": 100},
        ]

        for extra in invalid_values:
            with self.subTest(extra=extra):
                parameters = {
                    "length": 5,
                    "width": 4,
                    "height": 2.7,
                }
                parameters.update(extra)

                with self.assertRaises(ValidationError):
                    RoomData(**parameters)

    def test_boundary(self):
        self.data["work_types"] = ["грунтование стен"]

        for height, expected_quantity in [(2.5, 1), (2.501, 2)]:
            with self.subTest(height=height):
                self.data["room"] = {
                    "length": 5,
                    "width": 5,
                    "height": height,
                }

                response = self.calculate()
                estimate = self.require_estimate(response)

                self.assertEqual(
                    estimate.materials[0].quantity,
                    expected_quantity,
                )

    def test_missing(self):
        self.catalog.materials = [
            material
            for material in self.catalog.materials
            if material.id != "laminat_32_klassa_8_mm"
        ]

        response = self.calculate()

        self.assertEqual(response.status, "partial")
        self.assertTrue(response.warnings)

    def test_units(self):
        primer = next(
            material
            for material in self.catalog.materials
            if material.id == "gruntovka_glubokogo_proniknoveniya_10_l"
        )

        self.assertIsNotNone(primer.package)
        primer.package.unit = "кг"

        response = self.calculate()

        self.assertEqual(response.status, "partial")
        self.assertTrue(response.warnings)

    def test_catalog(self):
        self.assertEqual(self.catalog.material_count, len(self.catalog.materials))
        referenced = [item for item in self.catalog.materials if item.technical_url]
        self.assertGreaterEqual(len(referenced), 45)
        self.assertTrue(all(item.technical_url.startswith("https://") for item in referenced))

        data = self.catalog.model_dump()
        data["materials"][1] = data["materials"][0]

        with self.assertRaises(ValidationError):
            MaterialCatalog(**data)

    def test_budget(self):
        self.data["budget"] = 100
        response = self.calculate()

        self.assertEqual(response.status, "ok")
        self.assertEqual(response.budget_remaining, -26018)

    def test_zero_walls(self):
        self.data["room"]["doors_area"] = 48.6

        response = self.calculate()
        estimate = self.require_estimate(response)

        self.assertEqual(estimate.wall_area, 0)
        self.assertEqual(estimate.total_cost, 16456)

    def test_layers(self):
        self.data["paint_layers"] = 1

        response = self.calculate()
        estimate = self.require_estimate(response)

        self.assertEqual(estimate.materials[-1].quantity, 1)

        self.data["paint_layers"] = 1.5

        with self.assertRaises(ValidationError):
            DesignerEstimateRequest(**self.data)

    def test_parser(self):
        content = (
            '{"length":5,"width":4,"height":2.7,"extra":1}'
        )

        self.assertEqual(
            parse_room_parameters(content),
            {"length": 5, "width": 4, "height": 2.7},
        )

        invalid_responses = [
            "bad",
            "[]",
            "{}",
            '{"length":true,"width":4,"height":2.7}',
            '{"length":NaN,"width":4,"height":2.7}',
        ]

        for content in invalid_responses:
            with self.subTest(content=content):
                with self.assertRaises(ValueError):
                    parse_room_parameters(content)

    def test_llm(self):
        mock_response = '{"length":5,"width":4,"height":2.7}'

        with patch(
            "estimator.llm_client._request",
            return_value=mock_response,
        ):
            parameters = extract_room_parameters("комната")

        self.assertEqual(parameters["length"], 5)

    def cli(self, args=(), text=None):
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUTF8"] = "1"

        return subprocess.run(
            [sys.executable, "-m", "estimator", *args],
            input=text,
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            timeout=30,
        )

    def test_cli_json(self):
        result = self.cli(
            ["--request", "examples/request.json"]
        )

        self.assertEqual(result.returncode, 0, result.stderr)

        response = json.loads(result.stdout)

        self.assertEqual(response["status"], "ok")
        self.assertIsNotNone(response["estimate"], result.stdout)
        self.assertEqual(
            response["estimate"]["total_cost"],
            26118,
        )

    def test_cli_exit(self):
        result = self.cli(text="выход\n")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(
            "Работа RenovateIQ завершена пользователем.",
            result.stdout,
        )

    def test_cli_manual(self):
        user_input = (
            "Спальня\n"
            "1\n"
            "5\n"
            "4\n"
            "2,7\n"
            "0\n"
            "0\n"
            "300000\n"
            "1,2,3,4\n"
            "1,4\n"
            "2\n"
        )

        result = self.cli(text=user_input)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('"status": "ok"', result.stdout)
        self.assertIn('"total_cost": 26118.0', result.stdout)

    def test_bad_input(self):
        result = self.cli(
            ["--request", "requirements.txt"]
        )

        self.assertEqual(result.returncode, 1)
        self.assertIn("Ошибка:", result.stderr)


if __name__ == "__main__":
    unittest.main()
