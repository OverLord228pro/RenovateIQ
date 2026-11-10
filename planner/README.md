# Планировщик RenovateIQ

Индивидуальный компонент для КП2.

## Возможности

- Расчёт расписания по зависимостям работ.
- Учёт выходных и доступности бригад.
- Учёт готовности материалов.
- Пересчёт после задержек.
- Извлечение входных данных из текста с помощью GigaChat.
- Подтверждение данных пользователем перед расчётом.

## Подготовка на Windows

Открыть терминал в папке planner.

Создать окружение обычным Python для Windows:

```bat
py -3.12 -m venv .venv-win
```

Установить зависимости:

```bat
.\.venv-win\Scripts\python.exe -m pip install -r requirements.txt
```

## Запуск без модели

```bat
.\.venv-win\Scripts\python.exe engine.py project.json
```

Пересчёт задержек:

```bat
.\.venv-win\Scripts\python.exe engine.py project.json --delays delays.json
```

Тесты:

```bat
.\.venv-win\Scripts\python.exe -m unittest -v
```

## Запуск с GigaChat

Нужен личный доступ GigaChat API со Scope GIGACHAT_API_PERS.

Authorization key не хранится в репозитории.
При отсутствии переменной GIGACHAT_CREDENTIALS программа
запросит ключ скрытым вводом.

Сертификат ожидается по пути:
certs/russian_trusted_root_ca_pem.crt

```bat
.\.venv-win\Scripts\python.exe gigachat_planner.py
```

Учебный запрос находится в USER_REQUEST внутри
gigachat_planner.py.

Результат сохраняется в gigachat_result.json.

## Ограничения

Длительности и технологические зависимости должны быть
подтверждены пользователем или специалистом.
Алгоритм не гарантирует минимальный срок ремонта.
На КП2 компонент демонстрируется отдельно от остальных агентов.
