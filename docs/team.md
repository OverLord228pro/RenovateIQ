# Работа команды с ветками RenovateIQ

| Участник | Ветка | Область работы |
|---|---|---|
| Мария Нечаева | `modules/designer` | `designer/`, `renovateiq/interiors.py`, `tests/test_designer.py` |
| Святослав Пчелинцев | `modules/estimator` | `estimator/`, `renovateiq_materials.json`, `tests/test_estimator.py` |
| Анастасия Федосеева | `modules/planner` | `planner/`, `engine.py`, `agent.py`, `project.json`, `delays.json`, `test_engine.py` |
| Фатима Мамедова | `modules/inspector` | `inspector/`, `docs/safety-rules.md` |

Все четыре ветки начинаются с общей интеграционной версии. Существующее авторство сохранено. Общие файлы обмена, чат и замеры координируются в `final-defense`.

Чтобы скачать только файлы своего модуля, откройте PowerShell в локальном клоне, выполните `git fetch origin` и выберите нужную команду. Для запуска тестов используйте полный клон с общими зависимостями.

```powershell
git archive --format=zip --output=designer.zip origin/modules/designer designer renovateiq/interiors.py tests/test_designer.py
git archive --format=zip --output=estimator.zip origin/modules/estimator estimator renovateiq_materials.json tests/test_estimator.py
git archive --format=zip --output=planner.zip origin/modules/planner planner engine.py agent.py project.json delays.json test_engine.py
git archive --format=zip --output=inspector.zip origin/modules/inspector inspector docs/safety-rules.md
```

Для собственных правок и их отправки из чистой рабочей копии:

```powershell
git fetch origin
git switch --track origin/modules/estimator
python -X utf8 -m unittest tests.test_estimator -v
git add estimator renovateiq_materials.json tests/test_estimator.py
git commit -m "Describe the estimator changes"
git push origin modules/estimator
```

Замените сообщение коммита на описание сделанных вами правок. При повторной работе переключайтесь командой `git switch modules/estimator`. Следующий шаг команды после проверки - pull request в `final-defense`.

Для остальных компонентов используйте `python -X utf8 -m unittest tests.test_designer -v`, `python -X utf8 -m unittest test_engine -v` или `python -X utf8 -m unittest inspector.test_inspector -v` соответственно.
