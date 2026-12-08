# RenovateIQ

Четыре агента превращают параметры квартиры, пожелания и лимит расходов в концепцию отделки, смету материалов, график и аудит. LangGraph передаёт результаты между этапами. Если инспектор находит перерасход, граф проверяет допустимые покрытия и пересчитывает вариант с меньшими учтёнными расходами.

## Участники и файлы

| Участник | Модуль | Файлы |
|---|---|---|
| Мария Нечаева | Дизайн | [`designer/`](designer/), [`renovateiq/interiors.py`](renovateiq/interiors.py), [`tests/test_designer.py`](tests/test_designer.py) |
| Святослав Пчелинцев | Смета и материалы | [`estimator/`](estimator/), [`renovateiq_materials.json`](renovateiq_materials.json), [`tests/test_estimator.py`](tests/test_estimator.py) |
| Анастасия Федосеева | Планирование | [`engine.py`](engine.py), [`agent.py`](agent.py), [`planner/`](planner/), [`project.json`](project.json), [`delays.json`](delays.json), [`test_engine.py`](test_engine.py) |
| Фатима Мамедова | Инспекция | [`inspector/`](inspector/), [`docs/safety-rules.md`](docs/safety-rules.md) |

Общие файлы команды включают [веб-интерфейс](frontend/), [API и граф расчёта](renovateiq/), [клиент облачной модели](language_service.py) и [проверки качества](evaluation/). [Ветки участников и команды для скачивания](docs/team.md)

## Установка

Нужен Python 3.11 или новее. Команды выполняются из корня репозитория в активном окружении Python. На Windows проверка выполнена с Python 3.14.

```powershell
python -m pip install -r requirements.txt
```

## Основной запуск для защиты

```powershell
python -X utf8 -m renovateiq --mode offline --request examples/defense/01_within_budget.json --output examples/defense/01_within_budget.report.json
```

`--mode offline` подбирает концепцию по типу помещения и пожеланиям. Смета, календарь и формальный аудит работают локально. Числа и статусы можно сверить в [сценарии защиты](docs/defense.md).

```powershell
python -X utf8 -m renovateiq --mode offline --request examples/defense/02_alternative.json --output examples/defense/02_alternative.report.json
python -X utf8 -m renovateiq --mode offline --request examples/defense/03_no_alternative.json --output examples/defense/03_no_alternative.report.json
python -X utf8 -m renovateiq --mode offline --request examples/defense/04_accessories.json --output examples/defense/04_accessories.report.json
```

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

Сметчик можно запустить интерактивно через `python -X utf8 -m estimator`. Планировщик принимает текстовое описание через `python -X utf8 agent.py --request request.txt` и просит подтвердить извлечённые параметры.

[План показа и вклад участников](docs/defense.md) · [Отчёт по метрикам КП1](docs/metrics.md)

## Веб-интерфейс

Чат принимает описание помещения обычным сообщением и уточняет недостающие данные. Например, из фразы «Хочу спальную семь на семь высотой три метра, дверные проёмы 4 штуки по 2 метра в высоту и 1 метр в ширину» он извлекает габариты 7 × 7 × 3 м и 8 м² дверных проёмов. Бюджет можно передать следующим сообщением. Для каждой новой задачи открывайте новый чат. Когда исчерпан лимит перерасчётов, итоговый отчёт остаётся доступен, а для продолжения появляется кнопка «Начать новый чат». Сообщения и отчёт можно скопировать, а отчёт ещё и выгрузить в JSON.

Для концепции можно написать «хочу лофт» или указать цвета, например «цвета: графитовый, терракотовый». Без пожеланий палитра и идея отделки подбираются по типу комнаты. Рекомендации по декору видны в блоке «Концепция».

Запуск из корня проекта в активном окружении Python:

```powershell
python -m pip install -r requirements-web.txt
python -m uvicorn renovateiq.web:app --host 127.0.0.1 --port 8000
```

Откройте [локальное приложение](http://127.0.0.1:8000). Раздел «Материалы» показывает все 176 позиций. Фильтр «Только с внешними ссылками» оставляет 47 позиций. Розничные цены Tarkett приведены для Москвы как снимок просмотренной страницы. У материалов без проверенной цены в каталоге цена отсутствует. Сметчик использует предусмотренные в его формулах позиции. [Технический каталог КНАУФ](https://www.knauf.ru/upload/iblock/178/hwzmpn7ndzqcuvrvjffck33qxs8m2o82/Katalog-SSS-i-GS-KNAUF-A4-_19_02_2026_-v01-Preview.pdf#page=3) · [Магазин Tarkett](https://shop.tarkett.ru/linoleum/bytovoy-linoleum/)

### Подключение модели

Настройки считываются при запуске сервера из переменных окружения или из `.env` в корне проекта. Образец находится в `.env.example`.

| Значение `RENOVATEIQ_CHAT_PROVIDER` | Разбор сообщений |
|---|---|
| `off` | Локальные правила. Это значение по умолчанию. |
| `pollinations` | Бесплатный облачный текстовый API Pollinations Classic. Регистрация и ключ для этого режима не нужны. |
Для облачного демо укажите `RENOVATEIQ_CHAT_PROVIDER=pollinations` в корневом `.env` и перезапустите сервер. Classic API допускает один запрос каждые 45 секунд на IP и до 100 текстовых ответов в сутки. При достижении лимита уточнения можно отправлять подряд, используя локальный разбор. Используйте обезличенные описания комнат. [Документация Pollinations Classic API](https://github.com/pollinations/pollinations/blob/master/APIDOCS.md#text)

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
