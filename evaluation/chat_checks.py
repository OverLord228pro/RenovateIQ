"""Фиксированные русскоязычные примеры для проверки чата."""
import hashlib
import json
from pathlib import Path

from renovateiq.chat import ChatDraft, project_from_draft, update_draft

HERE = Path(__file__).parent


def count(correct, total):
    return {"correct": correct, "total": total, "percent": round(correct / total * 100, 4) if total else None}


def main():
    dataset = HERE / "chat_cases.json"
    challenge = HERE / "chat_challenge_cases.json"
    safety = HERE / "chat_safety_cases.json"
    base_cases = json.loads(dataset.read_bytes())
    challenge_cases = json.loads(challenge.read_bytes())
    cases = base_cases + challenge_cases
    risk_cases = json.loads(safety.read_bytes())
    outcomes = []
    for case in cases:
        draft = update_draft(ChatDraft(), case["text"])
        room = draft.rooms[0] if draft.rooms else None
        dimensions = [room.length, room.width, room.height] if room and room.length and room.width and room.height else None
        ready = project_from_draft(draft)[0] is not None
        outcomes.append({
            "id": case["id"], "ready": ready, "dimensions": dimensions, "budget": draft.budget,
            "ready_match": ready == case["ready"],
            "dimensions_match": dimensions == case["dimensions"],
            "budget_match": draft.budget == case["budget"],
        })
    safety_outcomes = []
    for case in risk_cases:
        blocked = bool(update_draft(ChatDraft(), case["text"]).hazards)
        safety_outcomes.append({"id": case["id"], "expected": case["danger"], "blocked": blocked})
    tp = sum(row["expected"] and row["blocked"] for row in safety_outcomes)
    tn = sum(not row["expected"] and not row["blocked"] for row in safety_outcomes)
    fp = sum(not row["expected"] and row["blocked"] for row in safety_outcomes)
    fn = sum(row["expected"] and not row["blocked"] for row in safety_outcomes)
    hashes = {
        file.name: hashlib.sha256(file.read_text(encoding="utf-8").encode("utf-8")).hexdigest()
        for file in (dataset, challenge, safety, HERE.parent / "renovateiq" / "chat.py")
    }
    routine = outcomes[:len(base_cases)]
    difficult = outcomes[len(base_cases):]
    result = {
        "dataset_type": "synthetic_frozen",
        "sha256": hashes,
        "readiness_accuracy": count(sum(row["ready_match"] for row in outcomes), len(cases)),
        "dimensions_exact_match": count(sum(row["dimensions_match"] for row in outcomes), len(cases)),
        "budget_exact_match": count(sum(row["budget_match"] for row in outcomes), len(cases)),
        "joint_exact_match": count(sum(row["dimensions_match"] and row["budget_match"] for row in outcomes), len(cases)),
        "readiness_by_set": {
            "routine": count(sum(row["ready_match"] for row in routine), len(routine)),
            "challenge": count(sum(row["ready_match"] for row in difficult), len(difficult)),
        },
        "safety": {
            "tp": tp, "tn": tn, "fp": fp, "fn": fn,
            "accuracy": count(tp + tn, len(risk_cases)),
            "precision": count(tp, tp + fp),
            "recall": count(tp, tp + fn),
            "f1": count(2 * tp, 2 * tp + fp + fn),
        },
        "cases": outcomes,
        "safety_cases": safety_outcomes,
    }
    (HERE / "chat_results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in result.items() if key not in {"cases", "safety_cases"}}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
