import json
import urllib.request
import urllib.error
import ssl

class RenovateInspectorAgent:
    def __init__(self, api_key=None):
        self.api_key = api_key.strip() if api_key else None
        
        self.HARD_TECH_RULES = {
            "электрика_после_штукатурки": {
                "before": "Штукатурка стен", 
                "after": "Электрика (черновая разводка)",
                "error": "Нарушена технология! Черновая электрика делается ДО штукатурки. Порядок критичен.",
                "source": "СП 76.13330.2016",
                "severity": "CRITICAL"
            },
            "финиш_до_стяжки": {
                "before": "Устройство стяжки пола",
                "after": "Укладка финишного покрытия (ламинат/паркет/кварцвинил)",
                "error": "Нельзя укладывать напольное покрытие до заливки и полного высыхания стяжки.",
                "source": "СП 71.13330.2017",
                "severity": "BLOCKER"
            }
        }
        self.disclaimer = "\n⚠️ ДИСКЛЕЙМЕР: RenovateIQ не заменяет проектировщика и прораба. Электрика, газ, несущие конструкции — только специалисты с допуском."

    def audit_budget_and_materials(self, user_profile, budget_data, materials_list):
        flags = []
        total_estimated = budget_data.get("total_estimated", 0)
        reserve = budget_data.get("reserve", 0)
        user_max_budget = user_profile.get("max_budget", float('inf'))

        if total_estimated > user_max_budget:
            flags.append({
                "component": "Бюджет", "severity": "CRITICAL",
                "message": f"Смета превышает лимит пользователя ({total_estimated} из {user_max_budget} руб.).",
                "source": "Лимит пользователя"
            })
        if reserve < (total_estimated * 0.10):
            flags.append({
                "component": "Бюджет", "severity": "WARNING",
                "message": f"Резерв ({reserve} руб.) ниже критических 10%. Риск вылета из бюджета.",
                "source": "Практика технадзора"
            })
        return flags

    def audit_timeline(self, timeline_steps):
        flags = []
        step_order = {step["name"]: idx for idx, step in enumerate(timeline_steps)}
        for rule in self.HARD_TECH_RULES.values():
            if rule["before"] in step_order and rule["after"] in step_order:
                if step_order[rule["before"]] > step_order[rule["after"]]:
                    flags.append({
                        "component": "Таймлайн", "severity": rule["severity"],
                        "message": rule["error"], "source": rule["source"]
                    })
        return flags

    def generate_llm_prompt(self, user_profile, design_decisions, current_flags):
        prompt = f"""
        Ты — Агент-Инспектор (Технадзор) в системе ремонта RenovateIQ.
        Твоя цель — провести аудит дизайна и найти скрытые риски для жильцов. Нам НЕ нужна юридическая помощь. Только физика, строительная логика, безопасность и материалы.

        ПРОФИЛЬ ПОЛЬЗОВАТЕЛЯ И КВАРТИРЫ:
        {json.dumps(user_profile, ensure_ascii=False, indent=2)}

        ДИЗАЙН-РЕШЕНИЯ И МАТЕРИАЛЫ:
        {json.dumps(design_decisions, ensure_ascii=False, indent=2)}

        УЖЕ НАЙДЕННЫЕ ТЕХНИЧЕСКИЕ ОШИБКИ:
        {json.dumps(current_flags, ensure_ascii=False, indent=2)}

        ИНСТРУКЦИЯ ДЛЯ ПРОВЕРКИ:
        1. Если есть домашние животные (кошка/собака), проверь материалы (например: обои на уровне пола собака может ободрать).
        2. Если у членов семьи аллергия на пыль, проверь материалы (ковры/ковролин — под запретом).
        3. Если в решениях есть снос стен, выстави флаг с предупреждением проверить несущие конструкции.

        Выдай ответ СТРОГО в формате JSON. Никакого маркдауна (не используй блоки ```json), никакого лишнего текста вокруг, только валидный JSON-объект:
        {{
            "context_risks": [
                {{
                    "level": "CRITICAL",
                    "reason": "Конкретное описание риска",
                    "source": "Источник правила"
                }}
            ]
        }}
        """
        return prompt

    def ask_grok(self, prompt):
        if not self.api_key or "КЛЮЧ" in self.api_key:
            return {"context_risks": [{"level": "WARNING", "reason": "API не подключен, использованы демо-данные", "source": "Система"}]}
        
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        
        # --- Шаг 1. Получение Access Token (Исправлено на Basic!) ---
        auth_url = "https://sberbank.ru"
        auth_headers = {
            "Authorization": f"Basic {self.api_key}", # ИСПРАВЛЕНО: Для авторизации Сбер требует Basic!
            "Content-Type": "application/x-www-form-urlencoded",
            "RqUID": "6f0b85c0-4f51-4096-9f79-aa6725841cb1",
            "User-Agent": "Mozilla/5.0" # Защита от сброса соединения urllib
        }
        auth_data = "scope=GIGACHAT_API_PERS".encode('utf-8')
        
        try:
            auth_req = urllib.request.Request(auth_url, data=auth_data, headers=auth_headers, method='POST')
            with urllib.request.urlopen(auth_req, context=ctx) as auth_res:
                response_bytes = auth_res.read()
                auth_json = json.loads(response_bytes.decode('utf-8'))
                access_token = auth_json["access_token"]
        except urllib.error.HTTPError as e:
            error_body = e.read().decode('utf-8')
            return {"context_risks": [{"level": "ERROR", "reason": f"Сбер вернул ошибку {e.code}: {error_body}", "source": "API"}]}
        except Exception as e:
            return {"context_risks": [{"level": "ERROR", "reason": f"Ошибка авторизации: {str(e)}", "source": "API"}]}
            
        # --- Шаг 2. Отправка промпта в модель ---
        chat_url = "https://sberbank.ru"
        chat_headers = {
            "Authorization": f"Bearer {access_token}", # Здесь уже используется Bearer
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0"
        }
        chat_data = {
            "model": "GigaChat",
            "messages": [
                {"role": "system", "content": "You are a precise home renovation inspector. Always output valid JSON only."},
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.1
        }
        
        encoded_chat_data = json.dumps(chat_data).encode('utf-8')
        
        try:
            chat_req = urllib.request.Request(chat_url, data=encoded_chat_data, headers=chat_headers, method='POST')
            with urllib.request.urlopen(chat_req, context=ctx) as chat_res:
                result = json.loads(chat_res.read().decode('utf-8'))
                # Специфичный для формата GigaChat разбор путей в JSON
                raw_text = result["choices"][0]["message"]["content"].strip()
                
                raw_text = raw_text.replace("```json", "").replace("```", "").strip()
                return json.loads(raw_text)
        except Exception as e:
            return {"context_risks": [{"level": "ERROR", "reason": f"Ошибка выполнения запроса к модели GigaChat: {str(e)}", "source": "API"}]}
