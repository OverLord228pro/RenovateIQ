
import math


MATERIALS = {
    "paint": {
        "name": "Краска интерьерная",
        "unit": "литр",
        "consumption": 0.15,
        "price": 450
    },
    "primer": {
        "name": "Грунтовка",
        "unit": "литр",
        "consumption": 0.10,
        "price": 180
    },
    "putty": {
        "name": "Шпатлёвка",
        "unit": "кг",
        "consumption": 1.2,
        "price": 55
    }
}


def get_material(material_id):
    """Возвращает материал после проверки его данных."""

    if not isinstance(material_id, str):
        raise TypeError("Идентификатор материала должен быть строкой")

    material = MATERIALS.get(material_id)

    if material is None:
        raise ValueError(f"Материал '{material_id}' не найден")

    required_fields = ("name", "unit", "consumption", "price")

    for field in required_fields:
        if field not in material:
            raise ValueError(
                f"У материала '{material_id}' отсутствует поле '{field}'"
            )

    if not isinstance(material["name"], str) or not material["name"].strip():
        raise ValueError("Название материала не может быть пустым")

    if not isinstance(material["unit"], str) or not material["unit"].strip():
        raise ValueError("Единица измерения не может быть пустой")

    for field in ("consumption", "price"):
        value = material[field]

        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError(f"Поле '{field}' должно быть числом")

        if not math.isfinite(value) or value < 0:
            raise ValueError(
                f"Поле '{field}' должно быть конечным неотрицательным числом"
            )

    return material
