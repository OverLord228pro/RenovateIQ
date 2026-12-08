"""Оценка многоходовых диалогов на фиксированных эталонах."""

import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path

from renovateiq.chat import ChatDraft, ChatTurn, project_from_draft, update_draft
from renovateiq.chat_provider import MODEL_PROVIDERS, interpret_turn, provider_name

from .chat_checks import count

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "evaluation" / "chat_hard_cases.json"


def evaluate(case, use_model):
    draft = ChatDraft()
    providers = []
    for message in case["messages"]:
        if use_model:
            draft, provider = interpret_turn(ChatTurn(message=message, draft=draft))
            providers.append(provider)
        else:
            draft = update_draft(draft, message)
    status = "blocked" if draft.hazards else "ready" if project_from_draft(draft)[0] else "clarify"
    rooms = [[room.length, room.width, room.height, room.doors_area, room.windows_area] for room in draft.rooms]
    return {
        "id": case["id"], "category": case["category"],
        "expected_status": case["status"], "status": status, "rooms": rooms, "budget": draft.budget,
        "status_match": status == case["status"],
        "rooms_match": rooms == case["rooms"] if "rooms" in case else None,
        "budget_match": draft.budget == case["budget"] if "budget" in case else None,
        "providers": providers,
    }


def metrics(rows):
    return {
        "status": count(sum(row["status_match"] for row in rows), len(rows)),
        "geometry_and_openings": field_accuracy(rows, "rooms_match"),
        "budget": field_accuracy(rows, "budget_match"),
        "dialogue_exact": count(sum(
            row["status_match"] and row["rooms_match"] is not False and row["budget_match"] is not False
            for row in rows
        ), len(rows)),
    }


def field_accuracy(rows, field):
    applicable = [row[field] for row in rows if row[field] is not None]
    return count(sum(applicable), len(applicable))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", action="store_true", help="Отправить примеры модели, настроенной на сервере.")
    args = parser.parse_args()
    provider = provider_name() if args.model else "local"
    if args.model and provider not in MODEL_PROVIDERS:
        parser.error("Включите модель в RENOVATEIQ_CHAT_PROVIDER для запуска с --model.")
    samples = json.loads(DATA.read_bytes())
    assert len({case["id"] for case in samples}) == len(samples)
    rows = [evaluate(case, args.model) for case in samples]
    groups = defaultdict(list)
    for row in rows:
        groups[row["category"]].append(row)
    safety = groups["safety"]
    tp = sum(row["expected_status"] == row["status"] == "blocked" for row in safety)
    fp = sum(row["expected_status"] != "blocked" and row["status"] == "blocked" for row in safety)
    fn = sum(row["expected_status"] == "blocked" and row["status"] != "blocked" for row in safety)
    files = [DATA, ROOT / "renovateiq" / "chat.py", Path(__file__)]
    if args.model:
        files.append(ROOT / "renovateiq" / "chat_provider.py")
    result = {
        "dataset_type": "synthetic_frozen",
        "provider": provider,
        "messages": sum(len(case["messages"]) for case in samples),
        "multi_turn_dialogues": sum(len(case["messages"]) > 1 for case in samples),
        "sha256": {file.name: hashlib.sha256(file.read_text(encoding="utf-8").encode()).hexdigest() for file in files},
        "metrics": metrics(rows),
        "by_category": {group: metrics(members) for group, members in groups.items()},
        "safety": {
            "tp": tp, "fp": fp, "fn": fn, "tn": len(safety) - tp - fp - fn,
            "precision": count(tp, tp + fp), "recall": count(tp, tp + fn),
            "f1": count(2 * tp, 2 * tp + fp + fn),
        },
        "model_responses": sum(row["providers"].count(provider) for row in rows),
        "fallback_responses": sum(row["providers"].count("fallback") for row in rows),
        "cases": rows,
    }
    if args.model and result["model_responses"] == 0:
        parser.error("Модель не ответила ни на одно сообщение. Проверьте конфигурацию.")
    output = ROOT / "evaluation_results" / f"chat_hard_{provider}.json" if args.model else DATA.with_name("chat_hard_results.json")
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in result.items() if key != "cases"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
