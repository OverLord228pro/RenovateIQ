from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from inspector.inspector_agent import Hazard

from .contracts import ProjectRequest

FloorChoice = Literal["laminate", "linoleum", "parquet", "suggest"]


class ChatRoom(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(default="Комната", min_length=1, max_length=100)
    length: float | None = Field(default=None, gt=0, le=500)
    width: float | None = Field(default=None, gt=0, le=500)
    height: float | None = Field(default=None, gt=0, le=500)
    doors_area: float | None = Field(default=None, ge=0, le=1_000_000)
    windows_area: float | None = Field(default=None, ge=0, le=1_000_000)
    paint_density_kg_per_l: float | None = Field(default=None, gt=0, le=50)
    include_laminate_underlay: bool | None = None
    baseboard: Literal["yes", "no", "estimate"] | None = None
    baseboard_segments_m: list[float] = Field(default_factory=list, max_length=25)


class ChatDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    rooms: list[ChatRoom] = Field(default_factory=list, max_length=20)
    budget: float | None = Field(default=None, gt=0, le=10**10)
    start: date | None = None
    wishes: str = Field(default="", max_length=2000)
    preferred_styles: str = Field(default="", max_length=100)
    preferred_colors: str = Field(default="", max_length=150)
    preferred_floor: FloorChoice | None = None
    allow_alternative: bool | None = None
    hazards: list[Hazard] = Field(default_factory=list, max_length=3)


class ChatTurn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    message: str = Field(min_length=1, max_length=2000)
    draft: ChatDraft = Field(default_factory=ChatDraft)


class ModelTurn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    draft: ChatDraft
    catalog_query: str = Field(default="", max_length=100)


def next_question(draft: ChatDraft) -> str:
    missing = []
    if not draft.rooms:
        missing.append("Какую комнату ремонтируем? Нужны длина, ширина и высота в метрах.")
    for room in draft.rooms:
        dimensions = [name for name, value in (("длину", room.length), ("ширину", room.width), ("высоту", room.height)) if value is None]
        if dimensions:
            missing.append(f"{room.name}: укажите {', '.join(dimensions)} в метрах.")
    if draft.budget is None:
        missing.append("Какой бюджет на материалы в рублях?")
    if missing:
        return "\n".join(missing)
    missing = []
    for room in draft.rooms:
        openings = [name for name, value in (("дверей", room.doors_area), ("окон", room.windows_area)) if value is None]
        if openings:
            missing.append(f"{room.name}: какая площадь проёмов {' и '.join(openings)}? Можно указать число и размеры или сказать, что их нет.")
    if not draft.preferred_styles:
        missing.append("Какой стиль хотите? Например, лофт или скандинавский. Можно ответить «предложите сами».")
    if draft.preferred_floor is None:
        missing.append("Какое покрытие предпочитаете: ламинат, линолеум, паркетную доску или подбор по бюджету?")
    for room in draft.rooms:
        if room.baseboard is None and not room.baseboard_segments_m:
            missing.append(f"{room.name}: нужны ли плинтусы? Если да, укажите длины участков без дверей или разрешите оценить их по периметру.")
        elif room.baseboard == "yes" and not room.baseboard_segments_m:
            missing.append(f"{room.name}: укажите длины участков для плинтуса без дверей или разрешите приблизительный расчёт по периметру.")
        if draft.preferred_floor == "laminate" and room.include_laminate_underlay is None:
            missing.append(f"{room.name}: включить подложку под ламинат?")
    return "\n".join(missing)


def project_from_draft(draft: ChatDraft):
    if question := next_question(draft):
        return None, question
    rooms = []
    for room in draft.rooms:
        data = room.model_dump(exclude={"baseboard"}, exclude_none=True)
        if room.baseboard == "estimate":
            data["baseboard_segments_m"] = [room.length, room.width, room.length, room.width]
        elif room.baseboard == "no":
            data["baseboard_segments_m"] = []
        rooms.append(data)
    floor = "laminate" if draft.preferred_floor == "suggest" else draft.preferred_floor
    allowed = [floor] if draft.allow_alternative is False else list(dict.fromkeys([floor, "laminate", "linoleum"]))
    try:
        project = ProjectRequest(
            project_name="Ремонт · " + ", ".join(room.name for room in draft.rooms)[:100],
            rooms=rooms, budget=draft.budget, start=draft.start or date.today(),
            preferred_floor=floor, allowed_floor_finishes=allowed, wishes=draft.wishes,
            preferred_styles="" if draft.preferred_styles == "auto" else draft.preferred_styles,
            preferred_colors=draft.preferred_colors, hazards=draft.hazards,
        )
    except ValidationError:
        return None, "Проверьте размеры, площади проёмов и длины участков плинтуса."
    return project, None
