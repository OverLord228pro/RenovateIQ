
import pytest

from calculator import (
    calculate_floor_area,
    calculate_wall_area,
    calculate_material_quantity,
    calculate_cost
)


def test_calculate_floor_area():
    assert calculate_floor_area(5, 4) == 20


def test_calculate_wall_area():
    result = calculate_wall_area(5, 4, 2.7, 2, 3)
    assert result == pytest.approx(43.6)


def test_negative_floor_dimensions():
    with pytest.raises(ValueError):
        calculate_floor_area(-5, 4)


def test_zero_floor_dimensions():
    with pytest.raises(ValueError):
        calculate_floor_area(0, 4)


def test_openings_exceed_wall_area():
    with pytest.raises(ValueError):
        calculate_wall_area(5, 4, 2, 30, 30)


def test_calculate_material_quantity():
    result = calculate_material_quantity(10, 0.5, 0.1)
    assert result == pytest.approx(5.5)


def test_invalid_reserve():
    with pytest.raises(ValueError):
        calculate_material_quantity(10, 0.5, 1.5)


def test_negative_material_price():
    with pytest.raises(ValueError):
        calculate_cost(10, -50)


def test_calculate_cost():
    assert calculate_cost(5.5, 450) == 2475
