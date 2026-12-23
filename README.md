# RenovateIQ
[Командный отчёт RenovateIQ](./13_RenovateIQ_отчёт%20%283%29.docx)

Четыре агента превращают параметры квартиры, пожелания и лимит расходов в концепцию отделки, смету материалов, график и аудит. LangGraph передаёт результаты между этапами. Если инспектор находит перерасход, граф проверяет допустимые покрытия и пересчитывает вариант с меньшими учтёнными расходами.

## Участники и файлы

| Участник | Модуль | Файлы |
|---|---|---|
| Мария Нечаева | Дизайн | [`designer/`](designer/), [`renovateiq/interiors.py`](renovateiq/interiors.py), [`tests/test_designer.py`](tests/test_designer.py) |
| Святослав Пчелинцев | Смета и материалы | [`estimator/`](estimator/), [`renovateiq_materials.json`](renovateiq_materials.json), [`tests/test_estimator.py`](tests/test_estimator.py) |
| Анастасия Федосеева | Планирование | [`engine.py`](engine.py), [`agent.py`](agent.py), [`planner/`](planner/), [`project.json`](project.json), [`delays.json`](delays.json), [`test_engine.py`](test_engine.py) |
| Фатима Мамедова | Инспекция | [`inspector/`](inspector/), [`docs/safety-rules.md`](docs/safety-rules.md) |

Общие файлы команды включают [веб-интерфейс](frontend/), [API и граф расчёта](renovateiq/), [клиент облачной модели](language_service.py) и [проверки качества](evaluation/). [Ветки участников и команды для скачивания](docs/team.md)

## Где лежит проект и как открыть сайт

Рабочая папка проекта называется `RenovateIQ_GitHub`. В ней находятся `README.md`, `frontend/`, `renovateiq/` и `renovateiq_materials.json`. Чтобы узнать полный путь, откройте эту папку в Проводнике и нажмите `Ctrl+L` либо выполните `Get-Location` в PowerShell.

Откройте PowerShell в корне своего клона. Нужен Python 3.11 или новее. Для первого запуска выполните:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-web.txt
.\.venv\Scripts\python.exe -m uvicorn renovateiq.web:app --host 127.0.0.1 --port 8000
```

Если окружение уже создано и зависимости установлены, достаточно последней команды. Дождитесь сообщения о запуске Uvicorn, откройте сайт в браузере и оставьте окно PowerShell открытым. Остановка сервера — `Ctrl+C`. [Открыть RenovateIQ](http://127.0.0.1:8000/)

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
- Поддерживаются грунтовка, шпаклёвка, окраска, ламинат, линолеум, паркетная доска, подложка и напольный плинтус. Для краски плотность конкретного продукта задаётся в `paint_density_kg_per_l`. В демонстрации используется условное значение.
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

Чат передаёт каждое сообщение облачной модели. Она возвращает структурированный черновик, а сервер уточняет отсутствующие параметры. Чат спрашивает размеры, бюджет, проёмы, стиль, покрытие, плинтус и подложку для ламината. Например, из фразы «Хочу спальную семь на семь высотой три метра, дверные проёмы 4 штуки по 2 метра в высоту и 1 метр в ширину» он извлекает габариты 7 × 7 × 3 м и 8 м² дверных проёмов. Бюджет можно передать следующим сообщением. Для каждой новой задачи открывайте новый чат. Когда исчерпан лимит перерасчётов, итоговый отчёт остаётся доступен, а для продолжения появляется кнопка «Начать новый чат». Сообщения и отчёт можно скопировать, а отчёт ещё и выгрузить в JSON.

Для концепции можно написать «хочу лофт» или указать цвета, например «цвета: графитовый, терракотовый». Без пожеланий палитра и идея отделки подбираются по типу комнаты. Рекомендации по декору видны в блоке «Концепция».

Раздел «Материалы» показывает все 191 позиции. Фильтр «Только с внешними ссылками» оставляет 62 позиции. Запрос «Покажи паркетную доску Tarkett» ищет соответствующие карточки в локальной базе. Для паркетной доски смета использует цену целой упаковки и запас 10%. Карточки расширенного каталога содержат московские снимки цен, размеры пачек и ссылки. [Магазин Tarkett](https://shop.tarkett.ru/parketnaya-doska/) · [Технический каталог КНАУФ](https://www.knauf.ru/catalog/sukhie-stroitelnye-smesi-i-gotovye-sostavy/)

### Подключение модели

Облачный API открыт для этого сценария без ключа. Для чата нужен интернет. Сервер по умолчанию использует `RENOVATEIQ_CHAT_PROVIDER=pollinations`. В запрос передаются сообщение и черновик ремонта. У бесплатного API лимит в один ответ примерно каждые 45 секунд на IP. При ограничении сайт сохраняет текст в поле ввода и показывает, когда можно отправить его снова. Структурированный CLI работает в режиме `--mode offline`. [Документация облачного API](https://github.com/pollinations/pollinations/blob/master/APIDOCS.md#text)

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
