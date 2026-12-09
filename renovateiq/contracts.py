from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from designer.schemas import ApartmentInput, FloorFinish
from estimator.models import RoomData, Segment
from inspector.inspector_agent import Hazard

WorkCode = Literal["primer", "putty", "paint", "laminate", "linoleum", "parquet", "underlay", "baseboard"]


class RoomRequest(RoomData):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=100)
    paint_layers: int = Field(default=2, gt=0, le=10, strict=True)
    paint_density_kg_per_l: Decimal | None = Field(default=None, gt=0, allow_inf_nan=False)
    include_laminate_underlay: bool = False
    baseboard_segments_m: list[Segment] = Field(default_factory=list, max_length=100)


class ProjectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    project_name: str = Field(min_length=1, max_length=120)
    rooms: list[RoomRequest] = Field(min_length=1, max_length=20)
    budget: float = Field(gt=0, le=10**10, allow_inf_nan=False)
    renovation_scope: str = Field(default="Косметическая отделка стен и пола", min_length=1)
    wishes: str = ""
    preferred_styles: str = ""
    preferred_colors: str = ""
    restrictions: str = ""
    preferred_floor: FloorFinish = "laminate"
    allowed_floor_finishes: list[FloorFinish] = Field(default_factory=lambda: ["laminate", "linoleum"])
    max_attempts: int = Field(default=2, ge=1, le=5, strict=True)
    start: date
    deadline: date | None = None
    crew_unavailable: list[date] = Field(default_factory=list)
    crew_calendars: dict[str, list[date]] = Field(default_factory=dict)
    work_crews: dict[WorkCode, str] = Field(default_factory=dict)
    holidays: list[date] = Field(default_factory=list)
    deliveries: dict[WorkCode, date] = Field(default_factory=dict)
    delivery_delays: dict[WorkCode, date] = Field(default_factory=dict)
    hazards: list[Hazard] = Field(default_factory=list)

    @field_validator("budget")
    @classmethod
    def check_budget_precision(cls, value: float) -> float:
        amount = Decimal(str(value))
        if amount != amount.quantize(Decimal("0.01")):
            raise ValueError("Укажите бюджет с точностью до копеек.")
        return value

    @model_validator(mode="after")
    def check_project(self):
        names = [room.name.strip().casefold() for room in self.rooms]
        if "" in names or len(set(names)) != len(names):
            raise ValueError("У помещений должны быть непустые уникальные названия.")
        if self.preferred_floor not in self.allowed_floor_finishes:
            raise ValueError("Предпочтительное покрытие должно быть в списке допустимых.")
        if self.deadline is not None and self.deadline < self.start:
            raise ValueError("Срок завершения раньше начала проекта.")
        if set(self.work_crews.values()) - ({"finish"} | set(self.crew_calendars)):
            raise ValueError("Назначения работ должны ссылаться на известные бригады.")
        return self


class DesignBrief(ApartmentInput):
    preferred_floor: FloorFinish
    supported_floor_finishes: list[FloorFinish]
