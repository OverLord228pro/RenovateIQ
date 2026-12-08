import math
from datetime import date
from typing import Annotated, Literal
from decimal import ROUND_HALF_UP
from pydantic import ConfigDict, field_validator
from decimal import Decimal

from pydantic import BaseModel, Field, model_validator


class CatalogPrice(BaseModel):
    value: Decimal = Field(ge=0, allow_inf_nan=False)
    currency: str
    sale_unit: str
    sale_unit_original: str
    price_type: str
    source_url: str | None = None
    as_of: date | None = None
    region: str | None = None


class MaterialPackage(BaseModel):
    quantity: Decimal = Field(gt=0, allow_inf_nan=False)
    unit: str
    inferred_from_name: bool = False


class ConsumptionRate(BaseModel):
    min: Decimal = Field(ge=0, allow_inf_nan=False)
    max: Decimal = Field(ge=0, allow_inf_nan=False)
    unit: str

    @model_validator(mode="after")
    def validate_range(self):
        if self.min > self.max:
            raise ValueError("Минимальный расход больше максимального")
        return self


class MaterialConsumption(BaseModel):
    status: str
    description: str
    rates: list[ConsumptionRate]


class MaterialSource(BaseModel):
    line: int = Field(gt=0)
    original_text: str


class CatalogMaterial(BaseModel):
    id: str
    name: str
    category: str
    price: CatalogPrice | None = None
    package: MaterialPackage | None = None
    consumption: MaterialConsumption
    source: MaterialSource | None = None
    technical_url: str | None = None


class MaterialCatalog(BaseModel):
    schema_version: str
    project: str
    source_file: str
    material_count: int = Field(ge=0)
    materials: list[CatalogMaterial]
    sources: dict[str, list[str]] = Field(default_factory=dict)
    notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_materials(self):
        if self.material_count != len(self.materials):
            raise ValueError(
                f"В каталоге заявлено {self.material_count} позиций, "
                f"а в materials их {len(self.materials)}"
            )

        material_ids = {material.id for material in self.materials}
        if len(material_ids) != len(self.materials):
            raise ValueError("В каталоге есть повторяющиеся ID материалов")

        return self

def normalize_work_types(work_types: list[str]) -> list[str]:
    normalized = [work_type.strip().lower() for work_type in work_types]
    if "" in normalized:
        raise ValueError("Вид работ не может быть пустым")
    return list(dict.fromkeys(normalized))


Segment = Annotated[Decimal, Field(gt=0, allow_inf_nan=False)]


class RoomData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    """Размеры помещения в метрах и площади проёмов в м²."""

    length: float = Field(gt=0, le=500, allow_inf_nan=False)
    width: float = Field(gt=0, le=500, allow_inf_nan=False)
    height: float = Field(gt=0, le=500, allow_inf_nan=False)
    doors_area: float = Field(default=0, ge=0, allow_inf_nan=False)
    windows_area: float = Field(default=0, ge=0, allow_inf_nan=False)

    @property
    def floor_area(self) -> Decimal:
        return Decimal(str(self.length)) * Decimal(str(self.width))

    @property
    def wall_area(self) -> Decimal:
        length = Decimal(str(self.length))
        width = Decimal(str(self.width))
        height = Decimal(str(self.height))
        doors_area = Decimal(str(self.doors_area))
        windows_area = Decimal(str(self.windows_area))
        return 2 * (length + width) * height - doors_area - windows_area

    @model_validator(mode="after")
    def validate_openings(self):
        if self.wall_area < 0:
            raise ValueError("Площадь дверей и окон превышает площадь стен")
        return self


class DesignData(BaseModel):
    model_config = ConfigDict(extra="forbid")
    """Согласованный вариант отделки для одной комнаты."""

    style: str = ""
    wall_finish: str = ""
    floor_finish: str = ""
    ceiling_finish: str = ""


class DesignerEstimateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    """Входной контракт сметчика для одной комнаты."""

    project_name: str = Field(min_length=1)
    room: RoomData
    budget: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    design: DesignData = Field(default_factory=DesignData)
    work_types: list[str] = Field(default_factory=list)
    baseboard_segments_m: list[Segment] = Field(default_factory=list, max_length=100)
    paint_layers: int = Field(default=2, gt=0, strict=True)
    paint_density_kg_per_l: Decimal | None = Field(
        default=None,
        gt=0,
        allow_inf_nan=False,
    )

    @field_validator("project_name")
    @classmethod
    def validate_project_name(cls, value: str) -> str:
        name = value.strip()
        if not name:
            raise ValueError("Название проекта не может быть пустым")
        return name

    @field_validator("work_types")
    @classmethod
    def validate_work_types(cls, value: list[str]) -> list[str]:
        return normalize_work_types(value)


class RenovationRequest(RoomData):
    """Внутренний запрос с геометрией и параметрами расчёта."""

    project_name: str = Field(min_length=1)
    budget: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    work_types: list[str] = Field(default_factory=list)
    baseboard_segments_m: list[Segment] = Field(default_factory=list, max_length=100)
    paint_layers: int = Field(default=2, gt=0, strict=True)
    paint_density_kg_per_l: Decimal | None = Field(
        default=None,
        gt=0,
        allow_inf_nan=False,
    )

    @field_validator("project_name")
    @classmethod
    def validate_project_name(cls, value: str) -> str:
        name = value.strip()
        if not name:
            raise ValueError("Название проекта не может быть пустым")
        return name

    @field_validator("work_types")
    @classmethod
    def validate_work_types(cls, value: list[str]) -> list[str]:
        return normalize_work_types(value)


class MaterialItem(BaseModel):
    """Рассчитанная позиция с количеством в единицах продажи."""

    name: str = Field(min_length=1)
    quantity: float = Field(ge=0, allow_inf_nan=False)
    unit: str = Field(min_length=1)
    price_per_unit: float = Field(ge=0, allow_inf_nan=False)
    total_cost: float = Field(ge=0, allow_inf_nan=False)
    catalog_material_id: str | None = Field(default=None, min_length=1)
    work_type: str | None = None
    required_quantity: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    required_unit: str | None = None
    reserve_percent: float = Field(default=0, ge=0, allow_inf_nan=False)
    package_size: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    package_count: int | None = Field(default=None, ge=0)
    package_inferred_from_name: bool | None = None
    roll_width_m: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    price_source: str | None = None
    price_source_type: Literal["supplier_url", "catalog_record"] | None = None
    price_date: date | None = None
    data_gaps: list[str] = Field(default_factory=list)

    @field_validator("name", "unit")
    @classmethod
    def validate_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Поле не может быть пустым")
        return value

    @model_validator(mode="after")
    def validate_cost(self):
        expected_cost = float((Decimal(str(self.quantity)) * Decimal(str(self.price_per_unit))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        if not math.isclose(
            self.total_cost, expected_cost, rel_tol=0, abs_tol=0.01
        ):
            raise ValueError("Стоимость материала рассчитана неверно")
        return self


class Estimate(BaseModel):
    """Смета материалов для одной комнаты."""

    project_name: str = Field(min_length=1)
    floor_area: float = Field(ge=0, allow_inf_nan=False)
    wall_area: float = Field(ge=0, allow_inf_nan=False)
    materials: list[MaterialItem]
    total_cost: float = Field(ge=0, allow_inf_nan=False)
    currency: str = "RUB"

    @field_validator("project_name", "currency")
    @classmethod
    def validate_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Поле не может быть пустым")
        return value

    @model_validator(mode="after")
    def validate_total(self):
        expected_total = round(sum(item.total_cost for item in self.materials), 2)
        if not math.isclose(
            self.total_cost, expected_total, rel_tol=0, abs_tol=0.01
        ):
            raise ValueError("Общая стоимость сметы рассчитана неверно")
        return self


class EstimatorAgentResponse(BaseModel):
    """Ответ сметчика для других агентов RenovateIQ."""

    status: Literal["ok", "partial", "no_estimate"]
    project_name: str
    estimate: Estimate | None = None
    budget: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    budget_remaining: float | None = Field(default=None, allow_inf_nan=False)
    unsupported_work_types: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    message: str = ""


