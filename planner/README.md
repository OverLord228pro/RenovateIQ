# Планировщик RenovateIQ

Движок Python строит расписание с учётом зависимостей, длительности, рабочих календарей, бригад и подтверждённых дат готовности. `revise` переносит готовность неначатых работ и показывает, у каких задач изменились даты.

Из корня репозитория после установки зависимостей:

```powershell
python -X utf8 engine.py project.json
python -X utf8 engine.py project.json --delays delays.json
python -X utf8 agent.py --request request.txt
python -X utf8 -m unittest test_engine -v
```

Для третьей команды нужен `XAI_API_KEY` и текстовый файл с исходными сведениями о работах. Grok извлекает черновик, затем пользователь подтверждает длительность, бригады и зависимости. Совместимое имя запуска `gigachat_planner.py` вызывает тот же адаптер Grok. [Установка и сквозной запуск](../README.md)
