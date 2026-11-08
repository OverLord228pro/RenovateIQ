
import math
from pydantic import BaseModel, Field, field_validator, model_validator


class MaterialItem(BaseModel):
    name: str = Field(min_length=1)
    quantity: float = Field(ge=0, allow_inf_nan=False)
    unit: str = Field(min_length=1)
    price_per_unit: float = Field(ge=0, allow_inf_nan=False)
    total_cost: float = Field(ge=0, allow_inf_nan=False)

    @field_validator("name", "unit")
    @classmethod
    def validate_text(cls, value):
        if not value.strip():
            raise ValueError("Поле не может быть пустым")
        return value

    @model_validator(mode="after")
    def validate_cost(self):
        expected_cost = round(self.quantity * self.price_per_unit, 2)

        if not math.isclose(
            self.total_cost,
            expected_cost,
            rel_tol=0,
            abs_tol=0.01
        ):
            raise ValueError("Стоимость материала рассчитана неверно")

        return self


class Estimate(BaseModel):
    project_name: str = Field(min_length=1)
    floor_area: float = Field(ge=0, allow_inf_nan=False)
    wall_area: float = Field(ge=0, allow_inf_nan=False)
    materials: list[MaterialItem]
    total_cost: float = Field(ge=0, allow_inf_nan=False)
    currency: str = "RUB"

    @field_validator("project_name", "currency")
    @classmethod
    def validate_text(cls, value):
        if not value.strip():
            raise ValueError("Поле не может быть пустым")
        return value

    @model_validator(mode="after")
    def validate_total(self):
        calculated_total = round(
            sum(item.total_cost for item in self.materials),
            2
        )

        if not math.isclose(
            self.total_cost,
            calculated_total,
            rel_tol=0,
            abs_tol=0.01
        ):
            raise ValueError("Общая стоимость сметы рассчитана неверно")

        return self
