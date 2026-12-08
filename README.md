# RenovateIQ

Четыре агента превращают параметры квартиры, пожелания и лимит расходов в концепцию отделки, смету материалов, график и аудит. LangGraph передаёт результаты между этапами. Если инспектор находит перерасход, граф проверяет допустимые покрытия и пересчитывает вариант с меньшими учтёнными расходами.

## Установка

Нужен Python 3.11 или новее. Команды выполняются из корня репозитория в активном окружении Python. На Windows проверка выполнена с Python 3.14.

```powershell
python -m pip install -r requirements.txt
```

## Основной запуск для защиты

```powershell
python -X utf8 -m renovateiq --mode offline --request examples/defense/01_within_budget.json --output examples/defense/01_within_budget.report.json
```

`--mode offline` использует фиксированную концепцию и пустой ответ контекстного аудитора. Смета, календарь, формальный аудит и цикл подбора работают на тех же функциях, что и при живом запуске. Числа и статусы можно сверить в [сценарии защиты](docs/defense.md).

```powershell
python -X utf8 -m renovateiq --mode offline --request examples/defense/02_alternative.json --output examples/defense/02_alternative.report.json
python -X utf8 -m renovateiq --mode offline --request examples/defense/03_no_alternative.json --output examples/defense/03_no_alternative.report.json
python -X utf8 -m renovateiq --mode offline --request examples/defense/04_accessories.json --output examples/defense/04_accessories.report.json
```

## Живой Grok

Задайте `XAI_API_KEY` из разрешённой команды xAI в окружении. Для локального запуска клиент также читает `.env` из корня проекта по шаблону `.env.example`. Через `XAI_MODEL` можно выбрать доступную Grok-модель с поддержкой структурированного вывода. По умолчанию используется `grok-4.7`.

```powershell
python -X utf8 -m renovateiq --mode live --request examples/defense/01_within_budget.json --output live-report.json
```

Клиент использует `POST https://api.x.ai/v1/responses`, структурированные ответы Pydantic и максимум один повтор HTTP-запроса. Ошибки живого режима возвращаются в CLI. Офлайн-режим выбирается через `--mode offline`. [Структурированные ответы Grok](https://docs.grok.com/developers/model-capabilities/text/structured-outputs) · [Responses API](https://docs.grok.com/developers/model-capabilities/text/comparison)

## Данные и расчёт

- `rooms` содержит размеры в метрах и площади дверей и окон в м². `budget` задаётся в рублях. Пожелания и ограничения можно написать обычным текстом в `wishes` и `restrictions`.
- Поддерживаются грунтовка, шпаклёвка, окраска, ламинат, линолеум, подложка и напольный плинтус. Для краски плотность конкретного продукта задаётся в `paint_density_kg_per_l`. В демонстрации используется условное значение.
- Для ламината применяется запас 10%. Если известна площадь пачки, закупка округляется до целых пачек. Для линолеума используется полотно шириной 3,5 м из каталожной записи, если оно закрывает комнату без шва. Запас 10% применяется к длине отреза.
- `include_laminate_underlay` добавляет подложку, если подтверждена её совместимость с выбранным ламинатом. `baseboard_segments_m` содержит измеренные участки без дверных проёмов. Планки округляются для каждого участка. Оптимизация раскроя в расчёт не входит.
- `allowed_floor_finishes` задаёт допустимые покрытия, `max_attempts` ограничивает число оценённых вариантов, включая первый. Граф учитывает рабочий календарь, `work_crews`, `crew_calendars`, `deliveries` и `delivery_delays`. Значения длительности берутся из демонстрационного шаблона.
- Смета охватывает основные материалы по выбранным работам. В отчёте перечислены исключённые расходы и пробелы в ценах, ссылках или фасовке. Статус `within_itemized_budget` относится к учтённым позициям.
- Для воспроизводимой проверки известных опасностей предусмотрено поле `hazards`. Порог КП1 для произвольных текстовых запросов остаётся предметом отдельной проверки. [Правила инспектора](docs/safety-rules.md)

## Тесты и отдельные компоненты

```powershell
python -X utf8 -m unittest discover -v
python -X utf8 -m evaluation.final_checks
python -X utf8 -m estimator --request examples/request.json
python -X utf8 engine.py project.json --delays delays.json
```

Сметчик можно запустить интерактивно через `python -X utf8 -m estimator`. Дизайнер сохраняет функцию `designer.designer.generate_design(apartment)`. Самостоятельный запуск планировщика из описания доступен через `python -X utf8 agent.py --request request.txt`. После проверки извлечённых параметров планировщик просит подтвердить их. Для инспектора сохранены `audit_budget_and_materials`, `audit_timeline` и `ask_grok`.

[План показа и вклад участников](docs/defense.md) · [Отчёт по метрикам КП1](docs/metrics.md)

## Веб-интерфейс

Чат принимает описание помещения и бюджет обычным сообщением. Если данных не хватает, чат просит уточнение и запоминает уже переданные параметры. Три примера помогают начать диалог. Отчёт со сметой, концепцией, графиком и аудитом можно скачать в JSON.

Запуск из корня проекта в активном окружении Python:

```powershell
python -m pip install -r requirements-web.txt
python -m uvicorn renovateiq.web:app --host 127.0.0.1 --port 8000
```

Откройте [локальное приложение](http://127.0.0.1:8000). Чат разбирает сообщение на компьютере и запускает офлайн-граф. Например, напишите «Спальня 4 × 3 × 2,7 м, бюджет 22 000 ₽, ламинат, двери 2 м², окна 1 м², плотность краски 1,4 кг/л». Дополнительную комнату можно описать отдельной строкой или следующим сообщением.

Доступ к API GigaChat для физлиц предусмотрен на бесплатном тарифе с требованиями соглашения, включая возраст 18+. Для чата и сквозной демонстрации ключ не нужен. [Условия GigaChat API](https://developers.sber.ru/docs/ru/policies/gigachat-agreement/individuals)

[Распределение файлов и работа с ветками](docs/team.md) · [Результаты проверки чата](docs/metrics.md#проверка-чата)

## Запуск в Docker

Откройте Docker Desktop с поддержкой Linux-контейнеров. Из корня проекта:

```powershell
docker compose up --build
```

Откройте [контейнерный интерфейс](http://127.0.0.1:8080). Compose запускает Python API и Nginx для фронтенда. Веб-порт доступен на локальном компьютере, API работает в сети Compose. Значения из `.env` передаются API при запуске. Файлы с настройками окружения исключены из образов.

```powershell
docker compose down
```

[Официальная установка Docker Desktop на Windows](https://docs.docker.com/desktop/setup/install/windows-install/)
