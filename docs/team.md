# Работа команды с ветками RenovateIQ

| Участник | Ветка | Область работы |
|---|---|---|
| Мария Нечаева | `modules/designer` | `designer/`, `renovateiq/interiors.py`, `tests/test_designer.py` |
| Святослав Пчелинцев | `modules/estimator` | `estimator/`, `renovateiq_materials.json`, `tests/test_estimator.py` |
| Анастасия Федосеева | `modules/planner` | `planner/`, `engine.py`, `agent.py`, `project.json`, `delays.json`, `test_engine.py` |
| Фатима Мамедова | `modules/inspector` | `inspector/`, `docs/safety-rules.md` |

Рабочая версия проекта находится в `main`. Ветки `modules/*` предназначены для разработки соответствующих агентов.

## Мария Нечаева · дизайн интерьера

- `designer/schemas.py` описывает `ApartmentInput`, `DesignConcept` и `RoomDesign` моделями Pydantic. Концепция содержит стиль, палитру и решение по каждой комнате. Допустимые покрытия перечислены в `FloorFinish`.
- `designer/prompts.py` задаёт требования к ответу облачной модели. `designer/designer.py` передаёт бриф через `RunnableLambda` из LangChain и получает проверенный ответ с концепцией.
- `renovateiq/interiors.py` определяет палитры и идеи акцентов по типу комнаты и предпочтениям. В веб-сценарии `design_project` связывает эти идеи с видом покрытия. Список работ формируется из поддерживаемых покрытий и опций, выбранных в диалоге.
- `tests/test_designer.py` проверяет контракт. Для защиты можно показать одну спальню в двух стилях и объяснить, что технология и объёмы привязаны к выбранным работам.

## Святослав Пчелинцев · смета и материалы

- `estimator/models.py` валидирует размеры, бюджет, фасовки и нормы расхода. `estimator/materials.py` загружает `renovateiq_materials.json`, рассчитывает количество закупки, переносит цену, дату и источник в отчёт.
- Площадь пола равна длине × ширине. Площадь стен равна 2 × (длина + ширина) × высота минус площади дверей и окон. Для окраски учитываются слои и плотность. Для паркетной доски количество пачек равно округлению вверх площади пола с запасом 10%, делённой на площадь пачки. Расчёты выполняются через `Decimal`.
- `estimator/main.py` запускает отдельный сценарий, `estimator/llm_client.py` запрашивает у модели параметры для текстового режима CLI. Веб-поиск в `renovateiq/web.py` сопоставляет поисковую фразу, выделенную моделью, с карточками каталога и возвращает реальные записи со ссылками.
- `tests/test_estimator.py` проверяет объёмы, цены, фасовки и ошибки входа. На защите можно открыть исходную карточку паркетной доски, затем показать сравнение первой и второй смет. Исторические цены без даты видны как исторические.

## Анастасия Федосеева · планирование

- `engine.py` проверяет зависимости, формирует рабочие даты с учётом календаря бригад и вычисляет окончание работ. Технологическая пауза и дата готовности поставки ограничивают дату старта.
- `agent.py` готовит вход для движка из описания и запрашивает подтверждение. `project.json` и `delays.json` демонстрируют исходный план и задержку материала. `planner/README.md` содержит команды запуска.
- `renovateiq/workflow.py` переводит выбранное покрытие и работы в задачи движка. При замене покрытия планировщик получает изменённый список работ и пересчитывает календарь.
- `test_engine.py` проверяет очередность, календарь и повторное планирование. На защите можно показать, как меняется задача укладки после подбора аналога, и объяснить ограничение даты начала поставкой.

## Фатима Мамедова · инспекция

- `inspector/inspector_agent.py` проверяет перерасход, недостаточный резерв и технологическую последовательность. Структурированные признаки риска поступают из ответа модели. Инспектор сопоставляет их с правилами и устанавливает блокировку.
- Ссылки и границы применения описаны в `docs/safety-rules.md`. `inspector/test_inspector.py` проверяет формальные правила. В сквозных тестах также проверяются причина остановки и сохранение последней допустимой сметы.
- `docs/metrics.md` описывает эталоны, формулы, покрытие прогонов и ограничения. Скрипты в `evaluation/` воспроизводят расчёт на фиксированных наборах. На защите можно показать, какой флаг вызывает перерасчёт, а какой блокирует продолжение.

## Общий контур

`frontend/` передаёт очередную реплику и черновик в FastAPI. `language_service.py` вызывает облачную модель через HTTPX. `renovateiq/chat_provider.py` добавляет к запросу незаполненные вопросы и схему ответа. `renovateiq/chat.py` проверяет черновик моделями Pydantic и собирает `ProjectRequest`. `renovateiq/workflow.py` связывает состояния через LangGraph. Инспектор возвращает граф на подбор более дешёвого покрытия при перерасходе. После лимита попыток чат оставляет последний отчёт для копирования и скачивания.

[Запуск сайта и рабочая папка](../README.md#где-лежит-проект-и-как-открыть-сайт)

## Работа с ветками

Чтобы скачать только файлы своего модуля, откройте PowerShell в локальном клоне, выполните `git fetch origin` и выберите нужную команду. Для запуска тестов используйте полный клон с общими зависимостями.

```powershell
git archive --format=zip --output=designer.zip origin/modules/designer designer tests/test_designer.py
git archive --format=zip --output=estimator.zip origin/modules/estimator estimator renovateiq_materials.json tests/test_estimator.py
git archive --format=zip --output=planner.zip origin/modules/planner planner engine.py agent.py project.json delays.json test_engine.py
git archive --format=zip --output=inspector.zip origin/modules/inspector inspector docs/safety-rules.md
```

Полный набор файлов дизайнера из общей версии, включая палитры, можно выгрузить командой `git archive --format=zip --output=designer-main.zip origin/main designer renovateiq/interiors.py tests/test_designer.py`.

Для собственных правок и их отправки из чистой рабочей копии:

```powershell
git fetch origin
git switch --track origin/modules/estimator
python -X utf8 -m unittest tests.test_estimator -v
git add estimator renovateiq_materials.json tests/test_estimator.py
git commit -m "Describe the estimator changes"
git push origin modules/estimator
```

Замените сообщение коммита на описание сделанных вами правок. При повторной работе переключайтесь командой `git switch modules/estimator`. После проверки откройте pull request в `main`.

Для остальных компонентов используйте `python -X utf8 -m unittest tests.test_designer -v`, `python -X utf8 -m unittest test_engine -v` или `python -X utf8 -m unittest inspector.test_inspector -v` соответственно.
