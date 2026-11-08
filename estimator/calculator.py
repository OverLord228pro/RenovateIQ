import math


def validate_number(value: float, name: str, min_value: float = 0) -> None:
    """Проверяет корректность числового значения."""

    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} должно быть числом")

    if not math.isfinite(value):
        raise ValueError(f"{name} должно быть конечным числом")

    if value < min_value:
        raise ValueError(f"{name} не может быть меньше {min_value}")


def calculate_floor_area(length: float, width: float) -> float:
    """Рассчитывает площадь пола."""

    validate_number(length, "Длина", 0.000001)
    validate_number(width, "Ширина", 0.000001)

    return length * width


def calculate_wall_area(
    length: float,
    width: float,
    height: float,
    doors_area: float = 0,
    windows_area: float = 0
) -> float:
    """Рассчитывает площадь стен."""

    validate_number(length, "Длина", 0.000001)
    validate_number(width, "Ширина", 0.000001)
    validate_number(height, "Высота", 0.000001)
    validate_number(doors_area, "Площадь дверей")
    validate_number(windows_area, "Площадь окон")

    total = 2 * (length + width) * height
    openings = doors_area + windows_area

    if openings > total:
        raise ValueError("Площадь проёмов превышает площадь стен")

    return total - openings


def calculate_material_quantity(
    area: float,
    consumption: float,
    reserve: float = 0.10
) -> float:
    """Рассчитывает количество материала с запасом."""

    validate_number(area, "Площадь")
    validate_number(consumption, "Расход")
    validate_number(reserve, "Запас")

    if reserve > 1:
        raise ValueError("Запас должен быть от 0 до 1")

    return area * consumption * (1 + reserve)


def calculate_cost(quantity: float, price: float) -> float:
    """Рассчитывает стоимость материала."""

    validate_number(quantity, "Количество")
    validate_number(price, "Цена")

    return round(quantity * price, 2)
