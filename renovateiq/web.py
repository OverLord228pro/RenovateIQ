"""HTTP-интерфейс для сквозного сценария RenovateIQ."""

from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict

from xai_provider import GrokError

from .chat import ChatTurn, project_from_draft, update_draft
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
    except GrokError as error:
        raise HTTPException(502, str(error)) from None
    except (ValueError, OverflowError):
        raise HTTPException(422, "Не удалось рассчитать проект. Проверьте параметры и даты.") from None


@app.post("/api/chat")
def chat(turn: ChatTurn):
    draft = update_draft(turn.draft, turn.message)
    if draft.hazards:
        return {
            "draft": draft, "status": "blocked",
            "message": "Такие работы требуют проверки специалистом. Начните новый диалог с безопасным объёмом ремонта.",
        }
    project, question = project_from_draft(draft)
    if project is None:
        return {"draft": draft, "status": "clarify", "message": question}
    try:
        report = run_project(project, mode="offline")
    except (ValueError, OverflowError):
        raise HTTPException(422, "Проверьте параметры и даты проекта.") from None
    message = report["stop_explanation"]
    if any(room.doors_area == room.windows_area == 0 for room in project.rooms):
        message += " Для комнат без указанных проёмов их площадь принята за 0 м²."
    return {"draft": draft, "status": "ready", "message": message, "report": report}


STATIC = ROOT / "frontend"
if STATIC.is_dir():
    app.mount("/", StaticFiles(directory=STATIC, html=True), name="frontend")
