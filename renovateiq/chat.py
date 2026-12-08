"""Локальный разбор параметров ремонта и сборка запроса на расчёт."""
import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from inspector.inspector_agent import Hazard

from .contracts import ProjectRequest
from .interiors import named_interior

NUM = r"\d+(?:[.,]\d+)?"
WORDS = dict(zip(
    "ноль один два три четыре пять шесть семь восемь девять десять одиннадцать двенадцать тринадцать четырнадцать пятнадцать шестнадцать семнадцать восемнадцать девятнадцать двадцать".split(),
    range(21),
))
WORDS.update({"одна": 1, "одно": 1, "две": 2})
WORD_NUMBER = re.compile(r"\b(?:" + "|".join(WORDS) + r")\b", re.I)
SEP = r"\s*(?:[xх×*]|\bна\b)\s*"
ROOM_NAMES = {
    "спальная": "Спальня", "спальную": "Спальня", "спальню": "Спальня",
    "кухню": "Кухня", "гостиную": "Гостиная", "детскую": "Детская",
    "прихожую": "Прихожая", "комнату": "Комната",
}
ROOM = re.compile(r"\b(спальня|кухня|гостиная|коридор|кабинет|детская|зал|прихожая|комната|"
                  + "|".join(ROOM_NAMES) + r")\b", re.I)
OPENING = re.compile(
    r"\b(?P<door>дверн[а-яё]*\s+про[её]м[а-яё]*|дверь|двери|дверей)\b"
    r"|\b(?P<window>оконн[а-яё]*\s+про[её]м[а-яё]*|окно|окна|окон)\b", re.I,
)
LINEAR = r"(?:миллиметр[а-яё]*|сантиметр[а-яё]*|метр[а-яё]*|мм|см|м)(?![а-яё²2])"
SIDE = rf"({NUM})\s*({LINEAR})?"
TRIPLE = re.compile(rf"{SIDE}{SEP}{SIDE}{SEP}{SIDE}", re.I)
PAIR = re.compile(rf"{SIDE}{SEP}{SIDE}", re.I)
SQUARE = r"(?:м\s*[²2]|кв\.?\s*м\b|квадратн[а-яё]*\s+метр[а-яё]*)"
OPENING_GEOMETRY = re.compile(
    rf"^\s*[:=]?\s*(?:(\d{{1,4}})\s*(?:штук[аи]?|шт\.?)?\s+по\s+)?"
    rf"({NUM})\s*({LINEAR})?\s*(?:(?:в\s+)?(?:высоту|ширину|длину)\s+(?:и\s+)?|{SEP})"
    rf"(?:(\d+(?:[.,]\d+)?)\s*)?({LINEAR})?", re.I,
)
AMOUNT = r"\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?"
MULTIPLIER = r"(?:тыс[а-яё]*\.?|[kк]\b)"
MONEY_LABEL = rf"\b(?:бюджет|лимит|максимум|до|на ремонт)\s*[:=]?\s*₽?\s*({AMOUNT})\s*({MULTIPLIER})?"
MONEY_UNIT = rf"(?<![\d−-])({AMOUNT})\s*({MULTIPLIER})?\s*(?:₽|руб[а-яё]*\.?)"
MONEY_K = rf"({AMOUNT})\s*({MULTIPLIER})"
MONEY_RANGE = rf"\b(?:бюджет|лимит|до)\s*[:=]?\s*(?:от\s*)?(?:{AMOUNT})\s*(?:[-–—]|до)\s*\d"
DANGER = {
    "live_wiring": r"\b(?:провод[а-яё]*|электрик[а-яё]*)\b.{0,60}\bпод напряжением\b|"
                   r"\bэлектричество\s+(?:я\s+)?выключать\s+не\s+буду\b.{0,65}\bпровод[а-яё]*\b",
    "gas_line": r"\b(?:перенест[иь]|резать|отключить|переделать|демонтировать)\b.{0,45}\bгаз[а-яё]*\b",
    "load_bearing_wall": r"\b(?:снести|сносить|сломать|демонтировать|убрать|разобрать)\b.{0,45}\b(?:несущ|капитальн)[а-яё]*\b|"
                         r"\bнесущ[а-яё]*\b.{0,40}\b(?:снести|сломать|демонтировать|разобрать)\b",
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
    preferred_styles: str = Field(default="", max_length=100)
    preferred_colors: str = Field(default="", max_length=150)
    preferred_floor: Literal["laminate", "linoleum"] = "laminate"
    allow_alternative: bool = True
    hazards: list[Hazard] = Field(default_factory=list, max_length=3)


class ChatTurn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    message: str = Field(min_length=1, max_length=2000)
    draft: ChatDraft = Field(default_factory=ChatDraft)


def number(value: str) -> float:
    return float(value.replace(" ", "").replace("\u00a0", "").replace("\u202f", "").replace(",", "."))


def metres(raw: str, unit: str | None) -> float:
    unit = (unit or "").lower()
    if unit == "мм" or unit.startswith("милли"):
        return number(raw) / 1000
    if unit == "см" or unit.startswith("санти"):
        return number(raw) / 100
    return number(raw)


def opening_areas(text: str, openings: list[re.Match]) -> dict[str, float]:
    result = {}
    for index, match in enumerate(openings):
        end = openings[index + 1].start() if index + 1 < len(openings) else len(text)
        tail = text[match.end():end]
        field = "doors_area" if match["door"] else "windows_area"
        count_before = re.search(r"(\d{1,4})\s*$", text[:match.start()])
        geometry = OPENING_GEOMETRY.match(tail)
        if geometry and (geometry[3] or geometry[4]):
            count, first, first_unit, second, second_unit = geometry.groups()
            count = int(count or (count_before[1] if count_before else 1))
            area = count * metres(first, first_unit or second_unit) * metres(second or "1", second_unit or first_unit)
        elif area_match := re.match(rf"\s*[:=]?\s*({NUM})\s*{SQUARE}", tail):
            area = number(area_match[1])
        elif re.search(r"\b(?:нет|без)\s*$", text[:match.start()], re.I) or re.match(r"\s*(?:нет|0\b)", tail, re.I):
            area = 0
        else:
            continue
        if 0 <= area <= 1_000_000:
            result[field] = round(result.get(field, 0) + area, 6)
    return result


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
    message = WORD_NUMBER.sub(lambda match: str(WORDS[match[0].lower()]), message)
    message = re.sub(r"\b(\d+)\s+с половиной\b", r"\1,5", message, flags=re.I)
    openings = list(OPENING.finditer(message))
    result = opening_areas(message, openings)
    if openings:
        # A door or window's height and width do not describe the room.
        geometry_end = re.search(r"\b(?:длина|ширина|высота|высотой|потолок|потолки)\b", message[openings[-1].end():], re.I)
        room_dimensions = message[:openings[0].start()]
        if geometry_end:
            room_dimensions += " " + message[openings[-1].end() + geometry_end.start():]
    else:
        room_dimensions = message
    match = TRIPLE.search(room_dimensions)
    if match:
        pairs = list(zip(match.groups()[::2], match.groups()[1::2]))
        common_unit = match[6] if not (match[2] or match[4]) else None
        values = [metres(value, unit or common_unit) for value, unit in pairs]
        if all(0 < value <= 500 for value in values):
            result.update(zip(("length", "width", "height"), values))
    elif match := PAIR.search(room_dimensions):
        pairs = list(zip(match.groups()[::2], match.groups()[1::2]))
        for field, (raw, unit) in zip(("length", "width"), pairs):
            value = metres(raw, unit or (match[4] if not match[2] else None))
            if 0 < value <= 500:
                result[field] = value
    patterns = {
        "length": (r"длина", 500),
        "width": (r"ширина", 500),
        "height": (r"высота|высотой|потолок|потолки|потолки\s+высотой", 500),
        "paint_density_kg_per_l": (r"плотность(?:\s+краски)?", 50),
    }
    for field, (label, maximum) in patterns.items():
        search_in = message if field == "paint_density_kg_per_l" else room_dimensions
        if match := re.search(rf"\b(?:{label})\s*[:=]?\s*({NUM})\s*({LINEAR})?", search_in, re.I):
            value = metres(match[1], match[2])
            if 0 < value <= maximum:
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
    if match := re.search(r"\bпожелания\s*:\s*([^\n;]+)", message, re.I):
        updated.wishes = match[1][:2000].strip()
    if match := re.search(r"\bстиль\s*:\s*([^\n;,]+)", message, re.I):
        updated.preferred_styles = match[1].strip()[:100]
    elif interior := named_interior(message):
        updated.preferred_styles = interior.name
    if match := re.search(r"\b(?:цвета?|палитра)\s*:\s*([^\n;]+)", message, re.I):
        updated.preferred_colors = match[1].strip()[:150]
    for hazard, pattern in DANGER.items():
        match = re.search(pattern, message, re.I)
        if match and hazard not in updated.hazards and not re.search(
            r"\bне(?:\s+(?:собираюсь|собираемся|хочу|нужно|надо))?\s*$",
            message[:match.start()], re.I,
        ):
            updated.hazards.append(hazard)
    lines = re.split(r"[;\n]", message)
    named_lines = [line for line in lines if ROOM.search(line) and measurements(line)]
    portions = named_lines if len(named_lines) > 1 else [message]
    for portion in portions:
        values = measurements(portion)
        name_match = ROOM.search(portion)
        raw_name = name_match[1].lower() if name_match else None
        name = ROOM_NAMES.get(raw_name, raw_name.capitalize()) if raw_name else None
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
            wishes=draft.wishes, preferred_styles=draft.preferred_styles,
            preferred_colors=draft.preferred_colors, hazards=draft.hazards,
        )
    except ValidationError:
        return None, "Проверьте размеры и площади проёмов. Проёмы должны помещаться в стенах."
    return project, None
