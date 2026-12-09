from typing import Literal

from pydantic import BaseModel, Field

FloorFinish = Literal["laminate", "linoleum", "parquet"]


class RoomInput(BaseModel):

    name: str = Field(
        min_length=1,
        description="Название или тип помещения, например гостиная, спальня или кухня"
    )

    length: float | None = Field(
        default=None,
        gt=0,
        description="Длина помещения в метрах, если известна"
    )

    width: float | None = Field(
        default=None,
        gt=0,
        description="Ширина помещения в метрах, если известна"
    )
    height: float | None = Field(default=None, gt=0, description="Высота потолка в метрах")
    doors_area: float | None = Field(default=None, ge=0, description="Площадь дверных проёмов в м²")
    windows_area: float | None = Field(default=None, ge=0, description="Площадь оконных проёмов в м²")


class ApartmentInput(BaseModel):

    rooms: list[RoomInput] = Field(
        min_length=1,
        description="Список помещений, входящих в проект"
    )

    renovation_scope: str = Field(
        min_length=1,
        description="Цель и масштаб ремонта"
    )

    location: str | None = Field(
        default=None,
        description="Город или регион, где находится квартира"
    )

    budget: float | None = Field(
        default=None,
        gt=0,
        description="Общий бюджет ремонта, если известен"
    )

    apartment_condition: str | None = Field(
        default=None,
        description="Текущее состояние квартиры, если известно"
    )

    preferred_styles: str | None = Field(
        default=None,
        description="Предпочитаемые стили интерьера"
    )

    preferred_colors: str | None = Field(
        default=None,
        description="Предпочитаемые цвета интерьера"
    )

    wishes: str | None = Field(
        default=None,
        description="Дополнительные пожелания пользователя в свободной форме"
    )

    restrictions: str | None = Field(
        default=None,
        description="Ограничения и нежелательные решения, указанные пользователем"
    )

    desired_timeline: str | None = Field(
        default=None,
        description="Желаемые сроки выполнения ремонта"
    )



class RoomDesign(BaseModel):

    room_name: str = Field(
        description="Название помещения, для которого разработан дизайн"
    )

    wall_finish: list[str] = Field(
        description="Рекомендации по отделке стен"
    )

    floor_finish: list[str] = Field(
        description="Рекомендации по отделке пола"
    )

    furniture: list[str] = Field(
        description="Рекомендации по мебели и её размещению"
    )

    lighting: list[str] = Field(
        description="Рекомендации по освещению помещения"
    )

    design_notes: list[str] = Field(
        description="Дополнительные рекомендации по оформлению помещения"
    )
    floor_material: FloorFinish | None = Field(
        default=None, description="Поддерживаемое напольное покрытие для расчёта"
    )
    work_types: list[str] = Field(
        default_factory=list, description="Виды работ, передаваемые сметчику"
    )


class DesignConcept(BaseModel):

    style: str = Field(
        description="Основной предложенный стиль интерьера"
    )

    color_palette: list[str] = Field(
        description="Предлагаемая цветовая палитра"
    )

    style_description: str = Field(
        description="Общее описание дизайн-концепции"
    )

    rooms: list[RoomDesign] = Field(
        description="Дизайн-решения для каждого помещения"
    )

    assumptions: list[str] = Field(
        description="Предположения, сделанные при разработке концепции из-за недостатка входных данных"
    )

    warnings: list[str] = Field(
        description="Неопределённости, ограничения и решения, требующие дополнительной проверки"
    )
