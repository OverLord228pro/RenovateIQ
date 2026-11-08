import math
from llm_client import extract_room_parameters
from pydantic import ValidationError

from calculator import (
    calculate_floor_area,
    calculate_wall_area,
    calculate_material_quantity,
    calculate_cost
)

from models import MaterialItem, Estimate

from materials import get_material

def get_positive_number(
    prompt,
    allow_zero=False,
    max_value=1000000
):
    """Запрашивает число с проверкой формата и диапазона."""

    while True:
        try:

            user_input = input(
                f"{prompt}\n(Для завершения программы введите «выход или exit»): "
            ).strip()

            if user_input.lower() in ("выход", "exit"):
                raise KeyboardInterrupt

            # Поддержка десятичной запятой
            user_input = user_input.replace(",", ".")

            value = float(user_input)

            if not math.isfinite(value):
                print("Ошибка: введите конечное число.")
                continue

            if value < 0 or (value == 0 and not allow_zero):
                print("Ошибка: значение должно быть больше нуля.")
                continue

            if value > max_value:
                print(f"Ошибка: максимальное значение — {max_value}.")
                continue

            return value

        except ValueError:
            print("Ошибка: введите число, например 5 или 5,5 или 5.5.")

        except (EOFError, KeyboardInterrupt):
            print("\nВвод отменён.")
            raise


def create_estimate(wall_area):
    material_ids = ["paint", "primer", "putty"]

    estimate = []
    total_cost = 0

    for material_id in material_ids:
        material = get_material(material_id)

        if material is None:
            continue

        quantity = calculate_material_quantity(
            area=wall_area,
            consumption=material["consumption"],
            reserve=0.10
        )

        cost = calculate_cost(
            quantity,
            material["price"]
        )

        estimate.append(
            MaterialItem(
                name=material["name"],
                quantity=quantity,
                unit=material["unit"],
                price_per_unit=material["price"],
                total_cost=cost
            )
        )

        total_cost += cost

    return estimate, total_cost

def get_manual_room_parameters():
    """Запрашивает размеры комнаты вручную."""

    length = get_positive_number(
        "Введите длину комнаты (м): ",
        max_value=1000
    )

    width = get_positive_number(
        "Введите ширину комнаты (м): ",
        max_value=1000
    )

    height = get_positive_number(
        "Введите высоту потолка (м): ",
        max_value=100
    )

    return length, width, height


def get_room_parameters():
    """Получает размеры комнаты вручную или через Groq."""

    while True:
        print("\nВыберите способ ввода размеров:")
        print("1 — Ручной ввод")
        print("2 — Описание комнаты текстом")

        choice = input("Ваш выбор: ").strip().lower()

        if choice in ("выход", "exit"):
            raise KeyboardInterrupt

        if choice == "1":
            return get_manual_room_parameters()

        elif choice == "2":

            while True:
                description = input(
                    "Опишите комнату: "
                ).strip()

                if description.lower() in ("выход", "exit"):
                    raise KeyboardInterrupt

                try:
                    parameters = extract_room_parameters(
                        description
                    )

                    # Проверяем максимальные размеры
                    if (
                            parameters["length"] > 1000
                            or parameters["width"] > 1000
                            or parameters["height"] > 100
                    ):
                        raise ValueError(
                            "Максимальная длина и ширина — 1000 м, "
                            "максимальная высота — 100 м."
                        )

                    length = parameters["length"]
                    width = parameters["width"]
                    height = parameters["height"]

                    print("\nРазмеры, извлечённые Groq:")
                    print(f"Длина: {length} м")
                    print(f"Ширина: {width} м")
                    print(f"Высота: {height} м")

                    return length, width, height

                except Exception as error:
                    print(
                        f"\nНе удалось получить размеры: {error}"
                    )

                    print("\nЧто будем делать? (для выхода из программы напишите <выход или exit>")
                    print("1 — Повторить описание")
                    print("2 — Перейти к ручному вводу")
                    print("3 — Вернуться к выбору способа")

                    action = input("Ваш выбор: ").strip().lower()

                    if action in ("выход", "exit"):
                        raise KeyboardInterrupt

                    elif action == "1":
                        continue

                    elif action == "2":
                        return get_manual_room_parameters()

                    elif action == "3":
                        break

                    else:
                        print("Ошибка: выберите 1, 2 или 3.")

        else:
            print("Ошибка: выберите 1 или 2.")

def main():
    print("===== RENOVATEIQ =====")

    try:
        length, width, height = get_room_parameters()

    except Exception as error:
        print(f"Ошибка получения размеров: {error}")
        return

    doors_area = get_positive_number(
        "Площадь дверей (м²): ",
        allow_zero=True,
        max_value=100000
    )

    windows_area = get_positive_number(
        "Площадь окон (м²): ",
        allow_zero=True,
        max_value=100000
    )

    try:
        floor_area = calculate_floor_area(length, width)

        wall_area = calculate_wall_area(
            length, width, height,
            doors_area=doors_area,
            windows_area=windows_area
        )

        estimate, total = create_estimate(wall_area)
        total = round(total, 2)

        result = Estimate(
            project_name="RenovateIQ Demo",
            floor_area=floor_area,
            wall_area=wall_area,
            materials=estimate,
            total_cost=total
        )

    except ValueError as error:
        print(f"Ошибка расчёта: {error}")
        return

    except TypeError as error:
        print(f"Ошибка типа данных: {error}")
        return

    except ValidationError as error:
        print(f"Ошибка проверки данных сметы:\n{error}")
        return

    except Exception as error:
        print(f"Непредвиденная ошибка при создании сметы: {error}")
        return

    print("\n===== JSON СМЕТЫ =====")
    print(result.model_dump_json(indent=2))

    print("\n===== RENOVATEIQ: СМЕТА =====")
    print(f"Площадь пола: {floor_area:.2f} м²")
    print(f"Площадь стен: {wall_area:.2f} м²")

    print("\nМАТЕРИАЛЫ:")

    for item in estimate:
        print(
            f"{item.name}: "
            f"{item.quantity:.2f} {item.unit} × "
            f"{item.price_per_unit:.2f} руб. = "
            f"{item.total_cost:.2f} руб."
        )

    print("-" * 45)
    print(f"ИТОГО: {total:.2f} руб.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nРабота RenovateIQ завершена пользователем.")