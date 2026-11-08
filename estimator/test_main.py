import main as main_module
from estimator.llm_client import extract_room_parameters


def test_manual_input(monkeypatch):
    """Проверяет ручной ввод размеров."""

    inputs = iter(["1", "5", "4", "2.7"])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))

    result = main_module.get_room_parameters()

    assert result == (5.0, 4.0, 2.7)


def test_groq_input(monkeypatch):
    """Проверяет получение размеров через Groq."""

    inputs = iter([
        "2",
        "Комната 6 на 3 метра, высота 2.5 метра"
    ])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))

    monkeypatch.setattr(
        main_module,
        "extract_room_parameters",
        lambda description: {
            "length": 6,
            "width": 3,
            "height": 2.5
        },
    )

    result = main_module.get_room_parameters()

    assert result == (6, 3, 2.5)


def test_groq_oversized_value_switches_to_manual(monkeypatch):
    """Проверяет отклонение слишком большого размера и переход на ручной ввод."""

    inputs = iter([
        "2",
        "Комната очень большая",
        "2",       # Перейти к ручному вводу
        "5",       # Длина
        "4",       # Ширина
        "2.7"      # Высота
    ])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))

    monkeypatch.setattr(
        main_module,
        "extract_room_parameters",
        lambda description: {
            "length": 1001,
            "width": 4,
            "height": 2.7
        },
    )

    result = main_module.get_room_parameters()

    assert result == (5.0, 4.0, 2.7)