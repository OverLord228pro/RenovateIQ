import argparse
import copy
import json
from datetime import date, timedelta


def day(value):
    if not isinstance(value, str):
        raise ValueError("Дата должна быть строкой YYYY-MM-DD")
    return date.fromisoformat(value)


def integer(value, minimum=0):
    if type(value) is not int or value < minimum:
        raise ValueError(
            f"Ожидается целое число не меньше {minimum}"
        )
    return value


def validate(project):
    day(project["start"])

    if "as_of" in project:
        day(project["as_of"])

    if "deadline" in project:
        day(project["deadline"])

    if not isinstance(project["tasks"], list):
        raise ValueError("tasks должен быть списком")

    crews = project["crews"]

    if not isinstance(crews, dict):
        raise ValueError("crews должен быть словарём")

    for specification in crews.values():
        for unavailable_date in specification.get("unavailable", []):
            day(unavailable_date)

    for holiday in project.get("holidays", []):
        day(holiday)

    identifiers = set()

    for task in project["tasks"]:
        task_id = task["id"]

        if (
            not isinstance(task_id, str)
            or not task_id.strip()
            or task_id in identifiers
        ):
            raise ValueError(
                "Идентификаторы работ должны быть непустыми и уникальными"
            )

        identifiers.add(task_id)

        if (
            not isinstance(task["title"], str)
            or not task["title"].strip()
        ):
            raise ValueError("Название работы не должно быть пустым")

        if task["crew"] not in crews:
            raise ValueError(
                f"Неизвестная бригада у работы {task_id}"
            )

        integer(task["days"], minimum=1)
        integer(task.get("lag_days", 0))

        if not isinstance(task.get("after", []), list):
            raise ValueError("after должен быть списком")

        status = task.get("status", "pending")

        if status not in ("pending", "done", "active"):
            raise ValueError(
                f"Неизвестный статус работы {task_id}"
            )

        if "ready" in task:
            day(task["ready"])

        if status != "pending":
            if "as_of" not in project:
                raise ValueError(
                    "Для фактического прогресса нужна дата as_of"
                )

            actual_start = day(task["actual_start"])

            if (
                actual_start < day(project["start"])
                or actual_start > day(project["as_of"])
            ):
                raise ValueError(
                    f"Некорректное фактическое начало: {task_id}"
                )

            if status == "done":
                actual_end = day(task["actual_end"])

                if (
                    actual_end <= actual_start
                    or actual_end > day(project["as_of"])
                ):
                    raise ValueError(
                        f"Некорректное фактическое окончание: {task_id}"
                    )
            else:
                integer(task["remaining_days"], minimum=1)

    pending = list(project["tasks"])
    visited = set()
    ordered = []

    for task in pending:
        for parent_id in task.get("after", []):
            if parent_id not in identifiers:
                raise ValueError(
                    f"Неизвестный предшественник: {parent_id}"
                )

    while pending:
        task = next(
            (
                item
                for item in pending
                if set(item.get("after", [])) <= visited
            ),
            None,
        )

        if task is None:
            raise ValueError("Обнаружен цикл зависимостей")

        ordered.append(task)
        visited.add(task["id"])
        pending.remove(task)

    return ordered


def available(project, crew, current_date):
    return (
        current_date.weekday() < 5
        and current_date.isoformat()
        not in project.get("holidays", [])
        and current_date.isoformat()
        not in project["crews"][crew].get("unavailable", [])
    )


def allocate(project, crew, begin, count, occupied):
    slots = []

    for offset in range(36500):
        current_date = begin + timedelta(days=offset)

        if (
            available(project, crew, current_date)
            and current_date not in occupied
        ):
            slots.append(current_date)

            if len(slots) == count:
                return slots

    raise ValueError(
        "Не удалось выделить рабочие дни в пределах 100 лет"
    )


def audit(project, rows):
    tasks = {
        task["id"]: task
        for task in project["tasks"]
    }

    found = {
        row["id"]: row
        for row in rows
    }

    errors = []
    used = set()

    if (
        len(found) != len(rows)
        or set(found) != set(tasks)
    ):
        return ["Набор работ в результате не соответствует проекту"]

    for task_id, task in tasks.items():
        row = found[task_id]

        begin = day(row["start"])
        end = day(row["end"])

        if begin >= end:
            errors.append(
                f"{task_id}: некорректный интервал"
            )

        boundaries = [
            day(project["start"]),
            day(task.get("ready", project["start"])),
        ]

        for parent_id in task.get("after", []):
            parent_end = day(found[parent_id]["end"])

            boundaries.append(
                parent_end
                + timedelta(days=task.get("lag_days", 0))
            )

        if begin < max(boundaries):
            errors.append(
                f"{task_id}: нарушена зависимость или готовность"
            )

        slots = [
            day(value)
            for value in row["work_dates"]
        ]

        if (
            len(set(slots)) != len(slots)
            or any(
                current_date < begin or current_date >= end
                for current_date in slots
            )
        ):
            errors.append(
                f"{task_id}: некорректные рабочие даты"
            )

        status = task.get("status", "pending")

        if status != "done":
            expected_days = (
                task["remaining_days"]
                if status == "active"
                else task["days"]
            )

            if len(slots) != expected_days:
                errors.append(
                    f"{task_id}: нарушена длительность"
                )

            if any(
                not available(project, task["crew"], current_date)
                for current_date in slots
            ):
                errors.append(
                    f"{task_id}: нарушен календарь"
                )

        if status == "done":
            slots = [
                begin + timedelta(days=offset)
                for offset in range((end - begin).days)
            ]

        if status == "active":
            slots += [
                begin + timedelta(days=offset)
                for offset in range(
                    (day(project["as_of"]) - begin).days
                )
            ]

        for current_date in slots:
            resource_key = (
                task["crew"],
                current_date,
            )

            if resource_key in used:
                errors.append(
                    f"{task_id}: конфликт занятости бригады"
                )

            used.add(resource_key)

    return errors


def plan(project):
    ordered = validate(project)

    start = day(project["start"])
    now = day(project.get("as_of", project["start"]))

    occupied = {
        crew: set()
        for crew in project["crews"]
    }

    rows = {}

    for task in ordered:
        if task.get("status") != "done":
            continue

        begin = day(task["actual_start"])
        end = day(task["actual_end"])

        occupied[task["crew"]].update(
            begin + timedelta(days=offset)
            for offset in range((end - begin).days)
        )

        rows[task["id"]] = {
            "id": task["id"],
            "title": task["title"],
            "crew": task["crew"],
            "start": str(begin),
            "end": str(end),
            "work_dates": [],
            "reasons": [
                "Сохранён фактический интервал завершённой работы"
            ],
        }

    for task in ordered:
        if task.get("status") != "active":
            continue

        begin = day(task["actual_start"])

        occupied[task["crew"]].update(
            begin + timedelta(days=offset)
            for offset in range((now - begin).days)
        )

        slots = allocate(
            project=project,
            crew=task["crew"],
            begin=now,
            count=task["remaining_days"],
            occupied=occupied[task["crew"]],
        )

        occupied[task["crew"]].update(slots)

        rows[task["id"]] = {
            "id": task["id"],
            "title": task["title"],
            "crew": task["crew"],
            "start": str(begin),
            "end": str(slots[-1] + timedelta(days=1)),
            "work_dates": list(map(str, slots)),
            "reasons": [
                "Фактическое начало сохранено",
                "Окончание рассчитано по оставшимся рабочим дням",
            ],
        }

    for task in ordered:
        if task["id"] in rows:
            continue

        boundaries = [
            start,
            now,
            day(task.get("ready", str(start))),
        ]

        for parent_id in task.get("after", []):
            boundaries.append(
                day(rows[parent_id]["end"])
                + timedelta(days=task.get("lag_days", 0))
            )

        earliest_start = max(boundaries)

        slots = allocate(
            project=project,
            crew=task["crew"],
            begin=earliest_start,
            count=task["days"],
            occupied=occupied[task["crew"]],
        )

        occupied[task["crew"]].update(slots)

        reasons = [
            f"Не раньше даты проекта/актуальности: {max(start, now)}"
        ]

        if task.get("ready"):
            reasons.append(
                f"Готовность материалов/условий: {task['ready']}"
            )

        for parent_id in task.get("after", []):
            reasons.append(
                f"После {parent_id}; "
                f"календарная пауза: {task.get('lag_days', 0)} дн."
            )

        if slots[0] > earliest_start:
            reasons.append(
                "Начало перенесено из-за календаря "
                "или занятости бригады"
            )

        rows[task["id"]] = {
            "id": task["id"],
            "title": task["title"],
            "crew": task["crew"],
            "start": str(slots[0]),
            "end": str(slots[-1] + timedelta(days=1)),
            "work_dates": list(map(str, slots)),
            "reasons": reasons,
        }

    result = [
        rows[task["id"]]
        for task in ordered
    ]

    errors = audit(project, result)

    if errors:
        raise ValueError(
            "Противоречивое расписание или фактические данные: "
            + "; ".join(errors)
        )

    finish = max(
        (row["end"] for row in result),
        default=str(start),
    )

    deadline = project.get("deadline")

    deadline_missed = bool(
        deadline
        and day(finish) > day(deadline) + timedelta(days=1)
    )

    return {
        "tasks": result,
        "finish_exclusive": finish,
        "deadline_missed": deadline_missed,
        "warnings": [
            "Длительности и технологические зависимости "
            "должны быть подтверждены специалистом.",
            "Алгоритм не гарантирует минимальный срок ремонта.",
        ],
    }


def revise(project, changes, previous):
    updated = copy.deepcopy(project)

    by_id = {
        task["id"]: task
        for task in updated["tasks"]
    }

    for task_id, value in changes.items():
        if (
            task_id not in by_id
            or by_id[task_id].get("status", "pending") != "pending"
        ):
            raise ValueError(
                "Можно переносить готовность только "
                "существующих неначатых работ"
            )

        task = by_id[task_id]

        task["ready"] = str(
            max(
                day(value),
                day(task.get("ready", project["start"])),
            )
        )

    result = plan(updated)

    previous_rows = {
        row["id"]: row
        for row in previous["tasks"]
    }

    changed_rows = []

    for row in result["tasks"]:
        if row["id"] not in previous_rows:
            continue

        old = previous_rows[row["id"]]

        if (
            row["start"],
            row["end"],
        ) != (
            old["start"],
            old["end"],
        ):
            changed_rows.append(
                {
                    "id": row["id"],
                    "old_start": old["start"],
                    "new_start": row["start"],
                    "old_end": old["end"],
                    "new_end": row["end"],
                }
            )

    result["changes"] = changed_rows

    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Планировщик ремонта RenovateIQ"
    )

    parser.add_argument(
        "project",
        help="Путь к JSON проекта",
    )

    parser.add_argument(
        "--delays",
        help="Путь к JSON с новыми датами готовности",
    )

    args = parser.parse_args()

    try:
        with open(args.project, encoding="utf-8") as file:
            project = json.load(file)

        result = plan(project)

        if args.delays:
            with open(args.delays, encoding="utf-8") as file:
                changes = json.load(file)

            result = revise(project, changes, result)

        print(
            json.dumps(
                result,
                ensure_ascii=False,
                indent=2,
            )
        )

    except (ValueError, KeyError, TypeError, OSError) as error:
        parser.exit(
            2,
            f"Ошибка проекта: {error}\n",
        )