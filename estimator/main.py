"""Запуск: python -m estimator [--request examples/request.json]."""
import argparse
from pathlib import Path
from pydantic import ValidationError
from .models import DesignerEstimateRequest, RoomData
from .materials import DEFAULT_CATALOG_PATH, load_material_catalog, run_estimator

WORKS = ('укладка ламината', 'грунтование стен', 'шпаклевание стен', 'покраска стен')


def read(prompt):
    value = input(prompt).strip()
    if value.lower() in ('exit', 'выход'):
        raise KeyboardInterrupt
    return value


def number(prompt, default=None, *, max_value=None, allow_zero=True):
    import math

    while True:
        text = read(prompt)

        if not text and default is not None:
            text = str(default)

        try:
            value = float(text.replace(",", "."))
        except ValueError:
            print("Введите число, например 2,7.")
            continue

        if not math.isfinite(value):
            print("Введите конечное число.")
            continue

        if value < 0 or (value == 0 and not allow_zero):
            if allow_zero:
                print("Значение не может быть отрицательным.")
            else:
                print("Значение должно быть больше нуля.")
            continue

        if max_value is not None and value > max_value:
            print(f"Значение не должно превышать {max_value:g}.")
            continue

        return value


def interactive_request():
    print(
        "RenovateIQ. Для завершения на любом шаге "
        "введите «выход» или exit."
    )

    project = read("Название проекта [Ремонт]: ") or "Ремонт"

    while True:
        mode = read(
            "Размеры: 1 — вручную, "
            "2 — описание через Groq [1]: "
        ) or "1"

        if mode not in ("1", "2"):
            print("Выберите 1 или 2.")
            continue

        if mode == "1":
            dims = {
                "length": number(
                    "Длина, м (до 500): ",
                    max_value=500,
                    allow_zero=False,
                ),
                "width": number(
                    "Ширина, м (до 500): ",
                    max_value=500,
                    allow_zero=False,
                ),
                "height": number(
                    "Высота, м (до 500): ",
                    max_value=500,
                    allow_zero=False,
                ),
            }
        else:
            from .llm_client import extract_room_parameters

            description = read("Опишите размеры комнаты: ")

            try:
                dims = extract_room_parameters(description)
                RoomData(**dims)
            except ValidationError:
                print(
                    "Размеры должны быть больше нуля "
                    "и не превышать 500 м."
                )
                continue
            except Exception as error:
                print(f"Тип ошибки: {type(error).__name__}")

                status_code = getattr(error, "status_code", None)
                if status_code is not None:
                    print(f"HTTP-код: {status_code}")

                if isinstance(error, ValueError):
                    print(f"Причина: {error}")

                continue

            print(
                f"Извлечённые размеры: "
                f"{dims['length']} × {dims['width']} × "
                f"{dims['height']} м."
            )

            confirmation = read(
                "Размеры верны? [да/нет]: "
            ).lower()

            if confirmation not in ("да", "yes"):
                continue

        # В обеих ветках выше dims уже определена.
        while True:
            doors_area = number(
                "Площадь дверей, м² [0]: ",
                default=0,
            )
            windows_area = number(
                "Площадь окон, м² [0]: ",
                default=0,
            )

            try:
                room = RoomData(
                    **dims,
                    doors_area=doors_area,
                    windows_area=windows_area,
                )
            except ValidationError as error:
                for item in error.errors():
                    print(f"Проверьте геометрию: {item['msg']}")
                continue

            break

        break

    budget = number(
        "Бюджет, руб. [0 — не задан]: ",
        default=0,
    ) or None

    for index, work in enumerate(WORKS, start=1):
        print(f"{index} — {work}")

    while True:
        selection = read(
            "Номера работ через запятую [1,2,3,4]: "
        ) or "1,2,3,4"

        try:
            indices = [
                int(value.strip())
                for value in selection.split(",")
            ]

            if any(
                index < 1 or index > len(WORKS)
                for index in indices
            ):
                raise ValueError

        except ValueError:
            print("Введите номера от 1 до 4 через запятую.")
            continue

        works = [WORKS[index - 1] for index in indices]
        break

    density = None
    layers = 2

    if "покраска стен" in works:
        density = number(
            "Плотность выбранной краски, кг/л "
            "[0 — неизвестна]: ",
            default=0,
        ) or None

        while True:
            value = number(
                "Число слоёв краски [2]: ",
                default=2,
                allow_zero=False,
            )

            if float(value).is_integer():
                layers = int(value)
                break

            print("Введите положительное целое число.")

    return DesignerEstimateRequest(
        project_name=project,
        room=room,
        budget=budget,
        work_types=works,
        paint_density_kg_per_l=density,
        paint_layers=layers,
    )

def main(argv=None):
    parser = argparse.ArgumentParser(description='RenovateIQ — смета материалов для одной комнаты')
    parser.add_argument('--request', type=Path, help='Входной JSON от дизайнера')
    parser.add_argument('--catalog', type=Path, default=DEFAULT_CATALOG_PATH)
    parser.add_argument('--output', type=Path, help='Сохранить ответ в JSON')
    args = parser.parse_args(argv)
    try:
        catalog = load_material_catalog(args.catalog)
        request = DesignerEstimateRequest.model_validate_json(args.request.read_text(encoding='utf-8-sig')) if args.request else interactive_request()
        response = run_estimator(request, catalog)
        text = response.model_dump_json(indent=2)
        if args.output:
            args.output.write_text(text + '\n', encoding='utf-8')
        print(text)
        return 0
    except (KeyboardInterrupt, EOFError):
        print('\nРабота RenovateIQ завершена пользователем.')
        return 0
    except (OSError, ValueError) as error:
        import sys
        print(f'Ошибка: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
