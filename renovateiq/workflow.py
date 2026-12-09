import re
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context

import engine
from designer.designer import generate_design
from designer.schemas import DesignConcept, FloorFinish, RoomDesign, RoomInput
from estimator import DesignerEstimateRequest, load_material_catalog, run_estimator
from estimator.models import DesignData, MaterialCatalog, RoomData
from inspector.inspector_agent import RenovateInspectorAgent
from language_service import ModelError, configured_model

from .contracts import DesignBrief, ProjectRequest, RoomRequest
from .interiors import INTERIORS, named_interior, room_interior

Mode = Literal["offline", "live"]
FLOOR_LABEL = {"laminate": "Ламинат", "linoleum": "Линолеум", "parquet": "Паркетная доска"}
WALL_WORK = ("primer", "putty", "paint")
WORK_NAMES = {
    "primer": "грунтование стен", "putty": "шпаклевание стен", "paint": "покраска стен",
    "laminate": "укладка ламината", "linoleum": "укладка линолеума", "parquet": "укладка паркетной доски",
    "underlay": "укладка подложки", "baseboard": "монтаж плинтуса",
}
DAYS = {"primer": 1, "putty": 1, "paint": 2, "laminate": 2, "linoleum": 1, "parquet": 2,
        "underlay": 1, "baseboard": 1}
LAG = {"primer": 0, "putty": 1, "paint": 1, "laminate": 1, "linoleum": 1, "parquet": 1,
       "underlay": 1, "baseboard": 0}
EXCLUSIONS = (
    "Оплата труда", "Доставка", "Мебель и освещение",
    "Расходники, клей и подготовка основания",
    "Подложка и плинтусы там, где их не включили во входные данные",
    "Работы вне выбранных видов отделки",
)
FINISH_REFERENCES = (
    {"name": "СП 71.13330.2017 · Изоляционные и отделочные покрытия",
     "url": "https://protect.gost.ru/sp/details/ca915ed9-5bce-4de4-94af-debfd041a939"},
)
STOP_EXPLANATIONS = {
    "within_itemized_budget": "Учтённые материалы укладываются в бюджет.",
    "incomplete_estimate": "Часть позиций не рассчитана. Соблюдение бюджета подтвердить нельзя.",
    "no_cheaper_permitted_alternative": "Среди разрешённых покрытий не осталось более дешёвого варианта с расчётом.",
    "attempt_limit": "Достигнут заданный предел попыток перерасчёта.",
    "safety_blocked": "Инспектор отклонил вариант из-за риска безопасности или нарушения графика.",
}


class State(TypedDict, total=False):
    request: ProjectRequest
    concepts: list[DesignConcept]
    estimate: dict
    schedule: dict
    audit: dict
    attempts: list[dict]
    next_action: str
    stop_reason: str
    report: dict


def floor_work(room: RoomRequest, finish: FloorFinish) -> list[str]:
    underlay = ["underlay"] if finish == "laminate" and room.include_laminate_underlay else []
    return [*underlay, finish]


def apply_floor(
    room: RoomDesign, geometry: RoomRequest, finish: FloorFinish, *, substituted: bool = False,
) -> RoomDesign:
    works = [*WALL_WORK, *floor_work(geometry, finish)]
    if geometry.baseboard_segments_m:
        works.append("baseboard")
    return room.model_copy(update={
        "wall_finish": ["Грунтовка", "Шпаклёвка", "Интерьерная краска"],
        "floor_finish": [FLOOR_LABEL[finish]],
        "floor_material": finish,
        "work_types": [WORK_NAMES[code] for code in works],
        "design_notes": (
            [*room.design_notes, "Покрытие изменено после проверки бюджета."]
            if substituted else room.design_notes
        ),
    })


def design_project(request: ProjectRequest, mode: Mode) -> DesignConcept:
    if mode == "offline":
        chosen = named_interior(request.preferred_styles or request.wishes)
        custom_style = request.preferred_styles if not chosen else ""
        profiles = [
            chosen or (INTERIORS["minimal"] if custom_style else room_interior(room.name))
            for room in request.rooms
        ]
        varied = len(set(profiles)) > 1
        style, _, description, _ = profiles[0]
        if custom_style:
            style = custom_style
            description = "Эскиз для указанного стиля. Палитру можно уточнить в описании проекта."
        elif varied:
            style = "Отдельные решения для комнат"
            description = "У каждого помещения своя палитра и идея отделки."
        palette = [part.strip() for part in re.split(r"[,;/]", request.preferred_colors) if part.strip()]
        concept = DesignConcept(
            style=style,
            color_palette=palette or list(dict.fromkeys(color for profile in profiles for color in profile.colors)),
            style_description=description,
            rooms=[
                RoomDesign(
                    room_name=room.name, wall_finish=[], floor_finish=[], furniture=[],
                    lighting=[],
                    design_notes=[
                        f"{profile.name} · " + ", ".join(palette or profile.colors),
                        profile.accent,
                    ] if not custom_style else [],
                    floor_material=request.preferred_floor,
                )
                for room, profile in zip(request.rooms, profiles, strict=True)
            ],
            assumptions=["Палитра и декоративные идеи описывают концепцию интерьера."],
            warnings=[],
        )
    else:
        brief = DesignBrief(
            rooms=[RoomInput.model_validate(room.model_dump(include=set(RoomInput.model_fields)))
                   for room in request.rooms],
            budget=request.budget, renovation_scope=request.renovation_scope,
            preferred_styles=request.preferred_styles, preferred_colors=request.preferred_colors,
            wishes=request.wishes, restrictions=request.restrictions,
            preferred_floor=request.preferred_floor,
            supported_floor_finishes=request.allowed_floor_finishes,
        )
        concept = generate_design(brief)

    by_name = {room.room_name: room for room in concept.rooms}
    requested_names = {room.name for room in request.rooms}
    if set(by_name) != requested_names or len(concept.rooms) != len(request.rooms):
        raise ModelError("В концепции модели должны быть ровно все помещения из запроса.")
    ordered = []
    for room in request.rooms:
        proposed = by_name[room.name]
        if proposed.floor_material not in request.allowed_floor_finishes:
            raise ModelError(f"В концепции модели недопустимое покрытие для помещения «{room.name}».")
        ordered.append(apply_floor(proposed, room, proposed.floor_material))
    return concept.model_copy(update={"rooms": ordered})


def estimate_room(
    project: str, room: RoomRequest, design: RoomDesign, catalog: MaterialCatalog,
    *, floor_only: bool = False,
):
    details = RoomData.model_validate(room.model_dump(include=set(RoomData.model_fields)))
    return run_estimator(DesignerEstimateRequest(
        project_name=f"{project} / {room.name}",
        room=details,
        design=DesignData(wall_finish=", ".join(design.wall_finish),
                          floor_finish=", ".join(design.floor_finish)),
        work_types=[WORK_NAMES[code] for code in floor_work(room, design.floor_material)]
        if floor_only else design.work_types,
        baseboard_segments_m=room.baseboard_segments_m,
        paint_layers=room.paint_layers,
        paint_density_kg_per_l=room.paint_density_kg_per_l,
    ), catalog)


def estimate_project(request: ProjectRequest, concept: DesignConcept, catalog: MaterialCatalog):
    by_room = {}
    total = Decimal(0)
    for room, design in zip(request.rooms, concept.rooms, strict=True):
        response = estimate_room(request.project_name, room, design, catalog)
        by_room[room.name] = response.model_dump(mode="json")
        if response.estimate is not None:
            total += Decimal(str(response.estimate.total_cost))
    delta = (total - Decimal(str(request.budget))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return {
        "rooms": by_room,
        "status": "ok" if all(room["status"] == "ok" for room in by_room.values()) else "partial",
        "scope": "Основные материалы по поддерживаемым работам",
        "budget": request.budget,
        "total": float(total),
        "difference_from_budget": float(delta),
        "overrun": float(max(delta, 0)),
        "currency": "RUB",
        "full_budget_verified": False,
        "excluded_costs": list(EXCLUSIONS),
    }


def plan_project(request: ProjectRequest, estimate: dict, concept: DesignConcept):
    calendars = {**request.crew_calendars, "finish": [
        *request.crew_unavailable, *request.crew_calendars.get("finish", []),
    ]}
    crews = {name: {"unavailable": [value.isoformat() for value in days]}
             for name, days in calendars.items()}
    project = {
        "start": request.start.isoformat(), "crews": crews, "tasks": [],
        "holidays": [value.isoformat() for value in request.holidays],
    }
    if request.deadline is not None:
        project["deadline"] = request.deadline.isoformat()

    changes = {}
    costed_tasks = {}
    work_codes = {name: code for code, name in WORK_NAMES.items()}
    for index, design in enumerate(concept.rooms, start=1):
        previous = []
        room_estimate = estimate["rooms"][design.room_name]["estimate"]
        priced_work = {item["work_type"] for item in room_estimate["materials"]} if room_estimate else set()
        for work_name in design.work_types:
            code = work_codes[work_name]
            identifier = f"room-{index}:{code}"
            draft = {
                "id": identifier, "title": f"{design.room_name} · {work_name}",
                "days": DAYS[code], "lag_days": LAG[code],
                "crew": request.work_crews.get(code, "finish"), "after": previous,
            }
            costed_tasks[identifier] = work_name in priced_work
            if code in request.deliveries:
                draft["ready"] = request.deliveries[code].isoformat()
            if code in request.delivery_delays:
                changes[identifier] = request.delivery_delays[code].isoformat()
            project["tasks"].append(draft)
            previous = [identifier]

    original = engine.plan(project)
    result = engine.revise(project, changes, original) if changes else original
    effective_project = {
        **project, "tasks": [task.copy() for task in project["tasks"]],
    }
    for task in effective_project["tasks"]:
        if task["id"] in changes:
            task["ready"] = max(changes[task["id"]], task.get("ready", project["start"]))
    result["validation_issues"] = engine.audit(effective_project, result["tasks"])
    result["readiness"] = {task["id"]: task.get("ready") for task in effective_project["tasks"]}
    result["dependencies"] = {task["id"]: task["after"] for task in project["tasks"]}
    result["costed_tasks"] = costed_tasks
    result["warnings"].append(
        "Длительности и паузы взяты из демонстрационного шаблона. "
        "Готовность поставок учитывается при наличии дат во входе."
    )
    if estimate["status"] == "partial":
        result["warnings"].append("В графике есть проектные работы с неполной сметой.")
    return result


def inspect_project(
    request: ProjectRequest, concept: DesignConcept, estimate: dict, schedule: dict, mode: Mode,
):
    inspector = RenovateInspectorAgent()
    findings = inspector.audit_budget_and_materials(
        {"max_budget": request.budget},
        {"total_estimated": estimate["total"], "reserve": -estimate["difference_from_budget"]},
        [],
    )
    findings += inspector.audit_hazards(request.hazards)
    findings += inspector.audit_timeline([
        {**row, "name": row["title"]} for row in schedule["tasks"]
    ])
    findings += inspector.audit_dependencies(schedule["dependencies"], schedule["tasks"])
    for issue in schedule["validation_issues"]:
        findings.append({
            "code": "invalid_schedule", "component": "Таймлайн", "severity": "BLOCKER",
            "message": issue, "source": "Проверка календаря и зависимостей engine.audit",
        })
    if schedule["deadline_missed"]:
        findings.append({
            "code": "deadline_missed", "component": "Таймлайн", "severity": "WARNING",
            "message": "График выходит за указанный срок.", "source": "Срок во входном запросе",
        })
    findings.append({
        "code": "incomplete_scope", "component": "Смета", "severity": "WARNING",
        "message": "Учтены отдельные материалы. Проверка полного бюджета невозможна.",
        "source": "Перечень исключённых расходов в смете",
    })
    for name, response in estimate["rooms"].items():
        calculated = response["estimate"]
        items = calculated["materials"] if calculated else []
        gaps = [f"{item['name']}: {gap}" for item in items for gap in item["data_gaps"]]
        gaps += response["warnings"]
        if gaps:
            findings.append({
                "code": "catalog_gaps", "component": "Смета", "severity": "WARNING",
                "message": f"{name}: " + " ".join(gaps), "source": "Каталог renovateiq_materials.json",
            })
    context_mode = "fixed_empty_fixture"
    if mode == "live":
        prompt = inspector.generate_llm_prompt(
            {"wishes": request.wishes, "restrictions": request.restrictions},
            concept.model_dump(mode="json"), findings,
        )
        try:
            risks = inspector.ask_model(prompt)["context_risks"]
        except ModelError as error:
            context_mode = "unavailable"
            findings.append({
                "code": "context_unavailable", "component": "Контекст", "severity": "WARNING",
                "message": str(error), "source": None,
            })
        else:
            context_mode = "cloud_model"
            findings.extend({
                "code": "context_risk", "component": "Контекст", "severity": risk["level"],
                "message": risk["reason"], "source": risk["source"],
            } for risk in risks)
    blocked = any(flag["severity"] == "BLOCKER" or (
        flag["severity"] == "CRITICAL" and flag["code"] != "budget_overrun"
    ) for flag in findings)
    return {
        "blocked": blocked,
        "budget_exceeded": any(flag["code"] == "budget_overrun" for flag in findings),
        "context_mode": context_mode,
        "findings": findings,
    }


def cheaper_concept(request: ProjectRequest, concept: DesignConcept, catalog: MaterialCatalog):
    revised_rooms = []
    for room, design in zip(request.rooms, concept.rooms, strict=True):
        present = estimate_room(request.project_name, room, design, catalog, floor_only=True)
        best = design
        if present.estimate is not None:
            lowest = present.estimate.total_cost
            for finish in dict.fromkeys(request.allowed_floor_finishes):
                if finish == design.floor_material:
                    continue
                candidate = apply_floor(design, room, finish, substituted=True)
                price = estimate_room(request.project_name, room, candidate, catalog, floor_only=True)
                if price.status == "ok" and price.estimate.total_cost < lowest:
                    best, lowest = candidate, price.estimate.total_cost
        revised_rooms.append(best)

    if revised_rooms != concept.rooms:
        return concept.model_copy(update={"rooms": revised_rooms})
    return None


def run_project(request: ProjectRequest, *, mode: Mode, catalog: MaterialCatalog | None = None):
    if mode not in ("offline", "live"):
        raise ValueError("Выберите режим offline или live.")
    catalog = catalog if catalog is not None else load_material_catalog()

    def designer_node(state: State):
        return {"concepts": [design_project(state["request"], mode)]}

    def estimator_node(state: State):
        return {"estimate": estimate_project(state["request"], state["concepts"][-1], catalog)}

    def planner_node(state: State):
        return {"schedule": plan_project(state["request"], state["estimate"], state["concepts"][-1])}

    def inspector_node(state: State):
        concept, estimate, schedule = state["concepts"][-1], state["estimate"], state["schedule"]
        audit = inspect_project(state["request"], concept, estimate, schedule, mode)
        attempts = [*state.get("attempts", []), {
            "floor_finishes": {room.room_name: room.floor_material for room in concept.rooms},
            "total": estimate["total"], "overrun": estimate["overrun"],
            "finish_exclusive": schedule["finish_exclusive"], "audit": audit,
            "estimate_status": estimate["status"],
        }]
        if audit["blocked"]:
            reason = "safety_blocked"
        elif not audit["budget_exceeded"]:
            reason = "within_itemized_budget" if estimate["status"] == "ok" else "incomplete_estimate"
        elif len(attempts) >= state["request"].max_attempts:
            reason = "attempt_limit"
        else:
            return {"audit": audit, "attempts": attempts, "next_action": "alternative"}
        return {"audit": audit, "attempts": attempts, "next_action": "report", "stop_reason": reason}

    def alternative_node(state: State):
        alternative = cheaper_concept(state["request"], state["concepts"][-1], catalog)
        if alternative is None:
            return {"next_action": "report", "stop_reason": "no_cheaper_permitted_alternative"}
        return {"concepts": [*state["concepts"], alternative], "next_action": "estimator"}

    def report_node(state: State):
        rejected = state["audit"]["blocked"] and len(state["attempts"]) > 1
        if rejected:
            previous = state["concepts"][-2]
            estimate = estimate_project(state["request"], previous, catalog)
            schedule = plan_project(state["request"], estimate, previous)
            audit = state["attempts"][-2]["audit"]
            concept = previous
        else:
            concept, estimate = state["concepts"][-1], state["estimate"]
            schedule, audit = state["schedule"], state["audit"]
        return {"report": {
            "project_name": state["request"].project_name, "mode": mode,
            "model": configured_model() if mode == "live" else None,
            "concept": concept.model_dump(mode="json"), "estimate": estimate, "schedule": schedule,
            "audit": audit, "attempts": state["attempts"], "stop_reason": state["stop_reason"],
            "stop_explanation": STOP_EXPLANATIONS[state["stop_reason"]],
            "references": [*FINISH_REFERENCES, *([
                {"name": "ГОСТ 32304-2013 · Ламинированные напольные покрытия",
                 "url": "https://protect.gost.ru/gost/details/19fd9222-eb05-4538-9a9b-47192814429a"}
            ] if any(room.floor_material == "laminate" for room in concept.rooms) else [])],
            "decision": {
                "material_savings": round(state["attempts"][0]["total"] - estimate["total"], 2),
                "initial_finish_exclusive": state["attempts"][0]["finish_exclusive"],
                "selected_finish_exclusive": schedule["finish_exclusive"],
            },
            "unresolved_risks": [*audit["findings"], *(
                [flag for flag in state["audit"]["findings"] if flag not in audit["findings"]]
                if rejected else []
            )],
            "admissible_variant": not audit["blocked"],
        }}

    graph = StateGraph(State)
    for name, node in {
        "designer": designer_node, "estimator": estimator_node, "planner": planner_node,
        "inspector": inspector_node, "alternative": alternative_node, "report": report_node,
    }.items():
        graph.add_node(name, node)
    graph.add_edge(START, "designer")
    graph.add_edge("designer", "estimator")
    graph.add_edge("estimator", "planner")
    graph.add_edge("planner", "inspector")
    graph.add_conditional_edges("inspector", lambda state: state["next_action"], ["alternative", "report"])
    graph.add_conditional_edges("alternative", lambda state: state["next_action"], ["estimator", "report"])
    graph.add_edge("report", END)
    with tracing_context(enabled=False):
        result = graph.compile().invoke(
            {"request": request}, {"recursion_limit": 8 + request.max_attempts * 5},
        )
    return result["report"]
