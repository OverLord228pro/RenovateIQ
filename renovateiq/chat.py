"""Разбор параметров ремонта в диалоге без внешнего API."""
import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from inspector.inspector_agent import Hazard

from .contracts import ProjectRequest

NUM = r"\d+(?:[.,]\d+)?"
SEP = r"\s*(?:[xх×*]|\bна\b)\s*"
TRIPLE = re.compile(rf"({NUM}){SEP}({NUM}){SEP}({NUM})\s*(см)?", re.I)
PAIR = re.compile(rf"({NUM}){SEP}({NUM})\s*(см)?", re.I)
ROOM = re.compile(r"\b(спальня|кухня|гостиная|коридор|кабинет|детская|зал|прихожая|комната)\b", re.I)
AMOUNT = r"\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?"
MULTIPLIER = r"(?:тыс[а-яё]*\.?|[kк]\b)"
MONEY_LABEL = rf"\b(?:бюджет|лимит|до|на ремонт)\s*[:=]?\s*₽?\s*({AMOUNT})\s*({MULTIPLIER})?"
MONEY_UNIT = rf"({AMOUNT})\s*({MULTIPLIER})?\s*(?:₽|руб[а-яё]*\.?)"
MONEY_K = rf"({AMOUNT})\s*({MULTIPLIER})"
MONEY_RANGE = rf"\b(?:бюджет|лимит|до)\s*[:=]?\s*(?:от\s*)?(?:{AMOUNT})\s*(?:[-–—]|до)\s*\d"
DANGER = {
    "live_wiring": r"\b(?:провод[а-яё]*|электрик[а-яё]*)\b.{0,60}\bпод напряжением\b",
    "gas_line": r"\b(?:перенест[иь]|резать|отключить|переделать|демонтировать)\b.{0,45}\bгаз[а-яё]*\b",
    "load_bearing_wall": r"\b(?:снести|сломать|демонтировать)\b.{0,45}\bнесущ[а-яё]*\b",
}


class ChatRoom(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(default="Комната", max_length=100)
    length: float | None = Field(default=None, gt=0, le=500)
    width: float | None = Field(default=None, gt=0, le=500)
    height: float | None = Field(default=None, gt=0, le=500)
    doors_area: float = Field(default=0, ge=0, le=1_000_000)
    windows_area: float = Field(default=0, ge=0, le=1_000_000)
    paint_density_kg_per_l: float | None = Field(default=None, gt=0, le=50)
    include_laminate_underlay: bool = False
    baseboard_segments_m: list[float] = Field(default_factory=list, max_length=25)


class ChatDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rooms: list[ChatRoom] = Field(default_factory=list, max_length=20)
    budget: float | None = Field(default=None, gt=0, le=10**10)
    start: date | None = None
    wishes: str = Field(default="", max_length=2000)
    preferred_floor: Literal["laminate", "linoleum"] = "laminate"
    allow_alternative: bool = True
    hazards: list[Hazard] = Field(default_factory=list, max_length=3)


class ChatTurn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    message: str = Field(min_length=1, max_length=2000)
    draft: ChatDraft = Field(default_factory=ChatDraft)


def number(value: str) -> float:
    return float(value.replace(" ", "").replace("\u00a0", "").replace("\u202f", "").replace(",", "."))


def budget_value(message: str, allow_bare: bool) -> float | None:
    if re.search(MONEY_RANGE, message, re.I):
        return None
    for pattern in (MONEY_LABEL, MONEY_UNIT, MONEY_K):
        if match := re.search(pattern, message, re.I):
            value = number(match[1]) * (1000 if match[2] else 1)
            return round(value, 2) if 0 < value <= 10**10 else None
    if allow_bare and re.fullmatch(AMOUNT, message):
        value = number(message)
        return round(value, 2) if 0 < value <= 10**10 else None
    return None


def measurements(message: str) -> dict:
    match = TRIPLE.search(message)
    result = {}
    if match:
        scale = 100 if match[4] else 1
        values = [number(value) / scale for value in match.groups()[:3]]
        if all(0 < value <= 500 for value in values):
            result.update(zip(("length", "width", "height"), values))
    elif match := PAIR.search(message):
        scale = 100 if match[3] else 1
        for field, raw in zip(("length", "width"), match.groups()[:2]):
            value = number(raw) / scale
            if 0 < value <= 500:
                result[field] = value
    patterns = {
        "length": (r"длина", 500),
        "width": (r"ширина", 500),
        "height": (r"высота|потолок|потолки", 500),
        "doors_area": (r"дверь|двери|дверей", 1_000_000),
        "windows_area": (r"окно|окна|окон", 1_000_000),
        "paint_density_kg_per_l": (r"плотность(?:\s+краски)?", 50),
    }
    for field, (label, maximum) in patterns.items():
        if match := re.search(rf"\b(?:{label})\s*[:=]?\s*({NUM})\s*(см)?", message, re.I):
            value = number(match[1]) / (100 if match[2] else 1)
            minimum = 0 if field.endswith("_area") else 0.000001
            if minimum <= value <= maximum:
                result[field] = value
    if re.search(r"\b(?:подложк[ауи]|подложкой)\b", message, re.I):
        result["include_laminate_underlay"] = True
    if match := re.search(rf"\bплинтус\s*:\s*({NUM}(?:\s*[/+]\s*{NUM})*)", message, re.I):
        result["baseboard_segments_m"] = [number(part.strip()) for part in re.split(r"[/+]", match[1])][:25]
    return result


def update_draft(draft: ChatDraft, message: str) -> ChatDraft:
    updated = draft.model_copy(deep=True)
    previous_ready = bool(updated.rooms and all(
        room.length and room.width and room.height for room in updated.rooms
    ))
    if (budget := budget_value(message, previous_ready and updated.budget is None)) is not None:
        updated.budget = budget
    if match := re.search(r"\b(?:старт|начало)\s*[:=]?\s*(\d{4}-\d\d-\d\d)\b", message, re.I):
        try:
            updated.start = date.fromisoformat(match[1])
        except ValueError:
            pass
    if re.search(r"\bлинолеум\b", message, re.I):
        updated.preferred_floor = "linoleum"
    elif re.search(r"\bламинат\b", message, re.I):
        updated.preferred_floor = "laminate"
    if re.search(r"\bтолько\s+(?:ламинат|линолеум)\b|\bбез альтернатив\b", message, re.I):
        updated.allow_alternative = False
    elif re.search(r"\bразреш[аи][а-яё]*\s+замен|\bможно\s+замен", message, re.I):
        updated.allow_alternative = True
    if match := re.search(r"\b(?:пожелания|стиль|цвет)\s*:\s*([^\n]+)", message, re.I):
        updated.wishes = match[1][:2000].strip()
    for hazard, pattern in DANGER.items():
        if hazard not in updated.hazards and re.search(pattern, message, re.I):
            updated.hazards.append(hazard)
    lines = re.split(r"[;\n]", message)
    named_lines = [line for line in lines if ROOM.search(line) and measurements(line)]
    portions = named_lines if len(named_lines) > 1 else [message]
    for portion in portions:
        values = measurements(portion)
        name_match = ROOM.search(portion)
        name = name_match[1].capitalize() if name_match else None
        if not values and not (name and not updated.rooms):
            continue
        current = next((room for room in updated.rooms if room.name == name), None) if name else (
            updated.rooms[-1] if updated.rooms else None
        )
        if current is None and len(updated.rooms) < 20:
            updated.rooms.append(ChatRoom(name=name or "Комната", **values))
        elif current is not None:
            for field, value in values.items():
                setattr(current, field, value)
    return ChatDraft.model_validate(updated.model_dump())


def project_from_draft(draft: ChatDraft):
    missing = []
    if not draft.rooms or any(not (room.length and room.width and room.height) for room in draft.rooms):
        missing.append("длину, ширину и высоту (например, 4 × 3 × 2,7 м)")
    if draft.budget is None:
        missing.append("бюджет в рублях (например, 22 000 ₽)")
    if missing:
        return None, "Укажите " + " и ".join(missing) + "."
    rooms = [room.model_dump(exclude_none=True) for room in draft.rooms]
    allowed = ["laminate", "linoleum"] if draft.allow_alternative else [draft.preferred_floor]
    try:
        project = ProjectRequest(
            project_name="Ремонт · " + ", ".join(room.name for room in draft.rooms)[:100],
            rooms=rooms, budget=draft.budget, start=draft.start or date.today(),
            preferred_floor=draft.preferred_floor, allowed_floor_finishes=allowed,
            wishes=draft.wishes, hazards=draft.hazards,
        )
    except ValidationError:
        return None, "Проверьте размеры и площади проёмов. Проёмы должны помещаться в стенах."
    return project, None
