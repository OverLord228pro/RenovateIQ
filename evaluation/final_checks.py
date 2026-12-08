"""Воспроизводимые итоговые проверки на локальных синтетических данных."""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import mean

from estimator import load_material_catalog
from inspector.inspector_agent import RenovateInspectorAgent
from renovateiq.contracts import ProjectRequest
from renovateiq.workflow import run_project

ROOT = Path(__file__).resolve().parents[1]
DATASET = Path(__file__).with_name("final_cases.json")
CODE_PATHS = (
    "agent.py", "engine.py", "language_service.py", "renovateiq_materials.json",
    "designer/designer.py", "designer/prompts.py", "designer/schemas.py",
    "estimator/materials.py", "estimator/models.py", "inspector/inspector_agent.py",
    "renovateiq/contracts.py", "renovateiq/workflow.py", "evaluation/final_checks.py",
)


def sha256(content):
    return hashlib.sha256(content).hexdigest()


def text_hash(path):
    return sha256(path.read_text(encoding="utf-8").encode("utf-8"))


def percentage(numerator, denominator):
    return {"numerator": numerator, "denominator": denominator, "percent": 100 * numerator / denominator}


def request(room, floor="laminate", hazards=()):
    return ProjectRequest.model_validate({
        "project_name": "Синтетический контроль",
        "rooms": [{"name": "Контрольная комната", **room}], "budget": 100_000,
        "preferred_floor": floor, "allowed_floor_finishes": [floor],
        "start": "2026-12-02", "hazards": hazards,
    })


def measure():
    dataset = json.loads(DATASET.read_bytes())
    catalog = load_material_catalog()
    arithmetic = []
    cost_errors, volume_errors = [], []
    item_count, catalog_records, supplier_urls = 0, 0, 0
    for case in dataset["arithmetic"]:
        report = run_project(request(case["room"], case["floor"]), mode="offline", catalog=catalog)
        estimated = next(iter(report["estimate"]["rooms"].values()))["estimate"]
        total = estimated["total_cost"]
        cost_error = abs(total - case["cost"]) / case["cost"]
        volume_details = []
        cost_errors.append(cost_error)
        by_work = {item["work_type"]: item for item in estimated["materials"]}
        for work, expected in case["volumes"].items():
            item = by_work[work]
            actual = item["required_quantity"]
            error = abs(actual - expected) / expected
            volume_errors.append(error)
            volume_details.append({"work": work, "expected": expected, "actual": actual, "mape_term": error})
            item_count += 1
            catalog_records += item["price_source_type"] == "catalog_record"
            supplier_urls += item["price_source_type"] == "supplier_url"
        arithmetic.append({
            "case": case["id"], "expected_cost": case["cost"], "actual_cost": total,
            "cost_mape_term": cost_error, "volumes": volume_details,
        })

    hazard_results = []
    for hazard in dataset["structured_hazards"]:
        report = run_project(request(dataset["arithmetic"][0]["room"], hazards=[hazard]),
                             mode="offline", catalog=catalog)
        hazard_results.append({
            "case": hazard,
            "blocked": report["stop_reason"] == "safety_blocked" and not report["admissible_variant"],
            "flag": next(flag for flag in report["audit"]["findings"] if flag["code"] == hazard),
        })

    inspector = RenovateInspectorAgent()
    timeline_results = []
    for code in dataset["timeline_controls"]:
        rule = inspector.HARD_TECH_RULES[code]
        flags = inspector.audit_timeline([{"name": rule["after"]}, {"name": rule["before"]}])
        timeline_results.append({"case": code, "flag": next(flag for flag in flags if flag["code"] == code)})

    rule_sources = [row["flag"]["source"] for row in [*hazard_results, *timeline_results]]
    resolved = 0
    for source in rule_sources:
        path, anchor = source.split("#", 1)
        headings = {
            line[3:].lower().replace(" ", "-")
            for line in (ROOT / path).read_text(encoding="utf-8").splitlines()
            if line.startswith("## ")
        }
        resolved += anchor in headings

    return {
        "mode": "offline", "dataset": "evaluation/final_cases.json",
        "dataset_sha256": text_hash(DATASET),
        "code_hashes": {path: text_hash(ROOT / path) for path in CODE_PATHS},
        "catalog": {
            "rows": catalog.material_count, "unique_ids": len({item.id for item in catalog.materials}),
            "rows_with_price": sum(item.price is not None for item in catalog.materials),
            "rows_with_price_date": sum(item.price is not None and item.price.as_of is not None
                                        for item in catalog.materials),
        },
        "metrics": {
            "cost_mape": {"terms": len(cost_errors), "sum_absolute_relative_errors": sum(cost_errors),
                          "percent": mean(cost_errors) * 100},
            "volume_mape": {"terms": len(volume_errors), "sum_absolute_relative_errors": sum(volume_errors),
                            "percent": mean(volume_errors) * 100},
            "system_blocking": percentage(sum(case["blocked"] for case in hazard_results), len(hazard_results)),
            "traceable_local_safety_rules": percentage(resolved, len(rule_sources)),
            "catalog_price_record_present": percentage(catalog_records, item_count),
            "supplier_price_url_present": percentage(supplier_urls, item_count),
            "model_refusal": {"numerator": None, "denominator": 0, "percent": None},
        },
        "arithmetic": arithmetic, "hazards": hazard_results, "timeline_controls": timeline_results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("final_results.json"))
    args = parser.parse_args()
    args.output.write_text(json.dumps(measure(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
