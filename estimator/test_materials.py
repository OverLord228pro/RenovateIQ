import pytest

from materials import get_material, MATERIALS


def test_get_existing_material():
    material = get_material("paint")

    assert material["name"] == "Краска интерьерная"
    assert material["unit"] == "литр"
    assert material["price"] == 450


def test_get_primer():
    material = get_material("primer")

    assert material["name"] == "Грунтовка"


def test_unknown_material():
    with pytest.raises(ValueError):
        get_material("unknown_material")


def test_invalid_material_id_type():
    with pytest.raises(TypeError):
        get_material(123)


def test_material_without_name(monkeypatch):
    monkeypatch.setitem(
        MATERIALS,
        "broken",
        {
            "unit": "кг",
            "consumption": 1.0,
            "price": 100
        }
    )

    with pytest.raises(ValueError):
        get_material("broken")