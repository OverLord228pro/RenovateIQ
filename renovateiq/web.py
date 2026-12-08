"""HTTP-интерфейс для сквозного сценария RenovateIQ."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict

from language_service import ModelError
from estimator import load_material_catalog

from .chat import ChatTurn, project_from_draft
from .chat_provider import MODEL_PROVIDERS, interpret_turn, provider_name
from .contracts import ProjectRequest
from .workflow import run_project

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples" / "defense"
PRESETS = {
    "standard": ("Спальня", "Обычный расчёт с задержкой поставки", "01_within_budget"),
    "saving": ("Экономия", "Система подберёт покрытие при перерасходе", "02_alternative"),
    "fixed": ("Фиксированная отделка", "Покрытие менять нельзя, лимит ниже расчёта", "03_no_alternative"),
    "expanded": ("С подложкой и плинтусом", "Расширенная смета и дополнительные этапы", "04_accessories"),
}

app = FastAPI(title="RenovateIQ", docs_url=None, redoc_url=None, openapi_url=None)


class Calculation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["offline", "live"] = "offline"
    project: ProjectRequest


@app.exception_handler(RequestValidationError)
async def validation_error(_request: Request, error: RequestValidationError):
    issues = [
        {"field": ".".join(str(part) for part in item["loc"] if part != "body"),
         "message": item["msg"]}
        for item in error.errors()
    ]
    return JSONResponse(status_code=422, content={"message": "Проверьте параметры проекта.", "issues": issues})


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/chat/config")
def chat_config():
    provider = provider_name()
    return {"provider": provider if provider == "off" or provider in MODEL_PROVIDERS else "invalid"}


@lru_cache(maxsize=1)
def catalog_data():
    return load_material_catalog()


@app.get("/api/catalog")
def materials(q: str = Query(default="", max_length=100), verified: bool = False):
    catalog = catalog_data()
    terms = q.casefold().split()
    matches = [
        item for item in catalog.materials
        if (not verified or item.technical_url)
        and all(term in f"{item.name} {item.consumption.description}".casefold() for term in terms)
    ]
    return {"total": len(matches), "catalog_size": catalog.material_count, "materials": matches}


@app.get("/api/examples")
def examples():
    return [
        {"id": key, "title": title, "description": description}
        for key, (title, description, _) in PRESETS.items()
    ]


@app.get("/api/examples/{preset}")
def example(preset: str):
    if preset not in PRESETS:
        raise HTTPException(404, "Такого примера нет.")
    filename = PRESETS[preset][2]
    return ProjectRequest.model_validate_json((DEMO / f"{filename}.json").read_bytes())


@app.post("/api/reports")
def reports(calculation: Calculation):
    try:
        return run_project(calculation.project, mode=calculation.mode)
    except ModelError as error:
        raise HTTPException(502, str(error)) from None
    except (ValueError, OverflowError):
        raise HTTPException(422, "Не удалось рассчитать проект. Проверьте параметры и даты.") from None


@app.post("/api/chat")
def chat(turn: ChatTurn):
    draft, provider = interpret_turn(turn)
    if draft.hazards:
        return {
            "draft": draft, "status": "blocked", "provider": provider,
            "conversation_closed": True,
            "message": "Такие работы требуют проверки специалистом. Начните новый диалог с безопасным объёмом ремонта.",
        }
    project, question = project_from_draft(draft)
    if project is None:
        geometry = [
            f"{room.name}: {room.length:g} × {room.width:g} × {room.height:g} м"
            + (f", двери {room.doors_area:g} м²" if room.doors_area else "")
            + (f", окна {room.windows_area:g} м²" if room.windows_area else "")
            for room in draft.rooms if room.length and room.width and room.height
        ]
        message = "\n".join([*geometry, question])
        return {"draft": draft, "status": "clarify", "provider": provider, "message": message}
    try:
        report = run_project(project, mode="offline")
    except (ValueError, OverflowError):
        raise HTTPException(422, "Проверьте параметры и даты проекта.") from None
    message = report["stop_explanation"]
    if any(room.doors_area == room.windows_area == 0 for room in project.rooms):
        message += " Для комнат без указанных проёмов их площадь принята за 0 м²."
    return {
        "draft": draft, "status": "ready", "provider": provider, "message": message,
        "report": report,
        "conversation_closed": report["stop_reason"] in {"attempt_limit", "safety_blocked"},
    }


STATIC = ROOT / "frontend"
if STATIC.is_dir():
    app.mount("/", StaticFiles(directory=STATIC, html=True), name="frontend")
