import json
from inspector_agent import RenovateInspectorAgent

def run_live_gigachat_test():
    # ⚠️ ВСТАВЬТЕ СЮДА CLIENT SECRET (КЛЮЧ) ВАШЕГО КОЛЛЕГИ ИЗ ЛИЧНОГО КАБИНЕТА СБЕРА
    # Обычно это длинная строка, заканчивающаяся на знаки равенства (например, ZjYwY...==)
    GIGACHAT_API_KEY = "MDFhMWM1ZmYtNjI0MC03ZTkzLThiOWEtNjdjODFjYzgwN2RhOjI0YmFhNmE4LWRiYjktNGIxMy1iOWJjLTU2NWZhYzMyN2MzMg==" 
    
    # Создаем инспектора с ключом Сбера
    inspector = RenovateInspectorAgent(api_key=GIGACHAT_API_KEY)
    
    print("🚀 ЗАПУСК ИНСПЕКЦИИ С ЖИВЫМ API GIGACHAT")
    print("="*50)

    # Задаем сложные контекстные условия
    user_profile = {
        "max_budget": 500000,
        "family_features": ["У ребенка сильная аллергия на домашнюю пыль", "В квартире живет лабрадор"]
    }

    # Имитируем ошибки Дизайнера
    design_decisions = [
        {"room": "Детская", "material": "Плотный ковролин с длинным ворсом"},
        {"room": "Коридор", "material": "Тонкие бумажные обои под покраску"}
    ]
    bad_budget = {"total_estimated": 620000, "reserve": 5000}

    # Шаг 1: Проверка локальным Python-кодом
    print("[ШАГ 1] Выполнение базовых проверок сметы...")
    python_flags = inspector.audit_budget_and_materials(user_profile, bad_budget, [])
    for flag in python_flags:
        print(f"  ❌ Код выявил: {flag['message']}")

    # Шаг 2: Генерация промпта и отправка в Сбер
    print("\n[ШАГ 2] Формирование ТЗ и отправка запроса в GigaChat API...")
    prompt = inspector.generate_llm_prompt(user_profile, design_decisions, python_flags)
    
    print("⏳ Ожидание ответа от нейросети GigaChat...")
    grok_response = inspector.ask_grok(prompt)

    # Шаг 3: Вывод результатов от ИИ Сбера
    print("\n[ШАГ 3] Результаты контекстного анализа от GigaChat:")
    
    risks = grok_response.get("context_risks", [])
    if not risks:
        print("  🤔 Модель не обнаружила контекстных рисков или вернула пустой ответ.")
    else:
        for idx, risk in enumerate(risks, start=1):
            print(f"  🧠 Ошибка №{idx} [{risk.get('level', 'WARNING')}]:")
            print(f"     Описание: {risk.get('reason')}")
            print(f"     Основание/Источник: {risk.get('source')}\n")

    print("="*50)
    print(inspector.disclaimer)

if __name__ == "__main__":
    run_live_gigachat_test()
