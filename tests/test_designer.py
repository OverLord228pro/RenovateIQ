import unittest
from unittest.mock import patch

from pydantic import ValidationError

from designer.schemas import (
    ApartmentInput,
    RoomInput,
    DesignConcept,
    RoomDesign,
)
from designer.designer import generate_design


class TestDesigner(unittest.TestCase):

    def setUp(self):
        self.apartment = ApartmentInput(
            rooms=[
                RoomInput(
                    name="Гостиная",
                    length=5,
                    width=4,
                )
            ],
            renovation_scope="Капитальный ремонт",
            location="Москва",
            budget=1500000,
            preferred_styles="Современный минимализм",
        )

    def test_valid_input(self):
        self.assertEqual(self.apartment.rooms[0].name, "Гостиная")
        self.assertEqual(self.apartment.budget, 1500000)

    def test_empty_rooms(self):
        with self.assertRaises(ValidationError):
            ApartmentInput(
                rooms=[],
                renovation_scope="Капитальный ремонт",
            )

    def test_generate_design(self):
        expected_design = DesignConcept(
            style="Современный минимализм",
            color_palette=["Белый", "Бежевый"],
            style_description="Светлый и функциональный интерьер",
            rooms=[
                RoomDesign(
                    room_name="Гостиная",
                    wall_finish=["Покраска стен"],
                    floor_finish=["Ламинат"],
                    furniture=["Диван", "Шкаф"],
                    lighting=["Потолочное освещение"],
                    design_notes=["Использовать нейтральные оттенки"],
                )
            ],
            assumptions=[],
            warnings=[],
        )

        with patch(
            "designer.designer.designer_chain.invoke",
            return_value=expected_design,
        ) as mock_invoke:

            result = generate_design(self.apartment)

        self.assertIsInstance(result, DesignConcept)
        self.assertEqual(result.style, expected_design.style)
        mock_invoke.assert_called_once()


if __name__ == "__main__":
    unittest.main()
