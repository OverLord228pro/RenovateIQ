
import pytest
from pydantic import ValidationError

from models import MaterialItem, Estimate


def create_material():
    return MaterialItem(
        name="Краска интерьерная",
        quantity=5,
        unit="литр",
        price_per_unit=450,
        total_cost=2250
    )


def test_valid_material():
    material = create_material()
    assert material.total_cost == 2250


def test_negative_quantity():
    with pytest.raises(ValidationError):
        MaterialItem(
            name="Краска",
            quantity=-5,
            unit="литр",
            price_per_unit=450,
            total_cost=0
        )


def test_incorrect_material_cost():
    with pytest.raises(ValidationError):
        MaterialItem(
            name="Краска",
            quantity=5,
            unit="литр",
            price_per_unit=450,
            total_cost=100
        )


def test_valid_estimate():
    material = create_material()

    estimate = Estimate(
        project_name="Тестовый проект",
        floor_area=20,
        wall_area=40,
        materials=[material],
        total_cost=2250
    )

    assert estimate.total_cost == 2250


def test_incorrect_estimate_total():
    material = create_material()

    with pytest.raises(ValidationError):
        Estimate(
            project_name="Тестовый проект",
            floor_area=20,
            wall_area=40,
            materials=[material],
            total_cost=1000
        )
