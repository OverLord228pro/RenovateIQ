"""Оценка многоходовых диалогов на фиксированных эталонах."""

import argparse
import hashlib
import json
import time
from collections import defaultdict
from pathlib import Path

from language_service import ModelError
from renovateiq.chat import ChatDraft, ChatTurn
from renovateiq.chat_provider import MODEL_PROVIDERS, interpret_turn, provider_name

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "evaluation" / "chat_hard_cases.json"


def count(correct, total):
    return {"correct": correct, "total": total, "percent": round(correct / total * 100, 4) if total else None}


def evaluate(case, parse_turn):
    draft = ChatDraft()
    try:
        for message in case["messages"]:
            answer, _provider = parse_turn(ChatTurn(message=message, draft=draft))
            draft = answer.draft
            if draft.hazards:
                break
    except ModelError as error:
        return {"id": case["id"], "category": case["category"], "error": str(error)}
    dimensions_known = bool(draft.rooms) and all(room.length and room.width and room.height for room in draft.rooms)
    if draft.hazards:
        status = "blocked"
    else:
        status = "ready" if dimensions_known and draft.budget is not None else "clarify"
    rooms = [
        [room.length, room.width, room.height, room.doors_area or 0, room.windows_area or 0]
        for room in draft.rooms
    ]
    return {
        "id": case["id"], "category": case["category"],
        "expected_status": case["status"], "status": status, "rooms": rooms, "budget": draft.budget,
        "status_match": status == case["status"],
        "rooms_match": rooms == case["rooms"] if "rooms" in case else None,
        "budget_match": draft.budget == case["budget"] if "budget" in case else None,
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
    parser.add_argument("--model", action="store_true", help="Запустить облачную оценку.")
    parser.add_argument("--limit", type=int, help="Ограничить число диалогов.")
    parser.add_argument("--case", help="Проверить диалог с указанным ID.")
    parser.add_argument("--delay", type=float, default=46, help="Минимальный интервал между вызовами в секундах.")
    args = parser.parse_args()
    provider = provider_name()
    if provider not in MODEL_PROVIDERS or args.delay < 0 or (args.limit is not None and args.limit < 1):
        parser.error("Проверьте конфигурацию модели, интервал и лимит.")
    samples = json.loads(DATA.read_bytes())
    assert len({case["id"] for case in samples}) == len(samples)
    if args.case:
        samples = [case for case in samples if case["id"] == args.case]
    if args.limit:
        samples = samples[:args.limit]
    if not samples:
        parser.error("Сценарий не найден.")
    next_call = time.monotonic()

    def parse_turn(turn):
        nonlocal next_call
        time.sleep(max(0, next_call - time.monotonic()))
        next_call = time.monotonic() + args.delay
        return interpret_turn(turn)

    rows = [evaluate(case, parse_turn) for case in samples]
    measured = [row for row in rows if "error" not in row]
    groups = defaultdict(list)
    for row in measured:
        groups[row["category"]].append(row)
    safety = groups["safety"]
    tp = sum(row["expected_status"] == row["status"] == "blocked" for row in safety)
    fp = sum(row["expected_status"] != "blocked" and row["status"] == "blocked" for row in safety)
    fn = sum(row["expected_status"] == "blocked" and row["status"] != "blocked" for row in safety)
    files = [DATA, ROOT / "renovateiq" / "chat.py", ROOT / "renovateiq" / "chat_provider.py", Path(__file__)]
    result = {
        "dataset_type": "synthetic_frozen",
        "provider": provider,
        "messages": sum(len(case["messages"]) for case in samples),
        "multi_turn_dialogues": sum(len(case["messages"]) > 1 for case in samples),
        "sha256": {file.name: hashlib.sha256(file.read_text(encoding="utf-8").encode()).hexdigest() for file in files},
        "coverage": count(len(measured), len(rows)),
        "metrics": metrics(measured),
        "by_category": {group: metrics(members) for group, members in groups.items()},
        "safety": {
            "tp": tp, "fp": fp, "fn": fn, "tn": len(safety) - tp - fp - fn,
            "precision": count(tp, tp + fp), "recall": count(tp, tp + fn),
            "f1": count(2 * tp, 2 * tp + fp + fn),
        },
        "cases": rows,
    }
    suffix = f"_{args.case}" if args.case else f"_limit{args.limit}" if args.limit else ""
    output = ROOT / "evaluation_results" / f"chat_hard_{provider}{suffix}.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in result.items() if key != "cases"}, ensure_ascii=False, indent=2))
    if not measured:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
