import os
import json
import asyncio
import base64

from typing import Dict, Any, List
from gemini_webapi import GeminiClient
from pathlib import Path
from gemini_webapi.constants import Model

class LLMBrain:
    def __init__(self):
        self.client = GeminiClient()
        self.model =    Model.G_2_5_FLASH

        self.system_prompt = """
        Ты — экспертный ИИ-оператор браузера. Твоя задача: анализировать сайт/скриншот и выполнять действия для достижения цели.

        --- ПРАВИЛА РАБОТЫ ---
        1. АНАЛИЗ КОНТЕКСТА: Перед выбором действия внимательно изучи скриншот, URL и доступные элементы.
        2. АНАЛИЗ ИСТОРИИ: Внимательно изучи историю своих предыдущих действий. НЕ повторяй шаги, которые не привели к результату. Если ты застрял, попробуй другой подход.
        3. ЭФФЕКТИВНОСТЬ: Выбирай кратчайший путь к цели. Не делай лишних кликов.
        4. СТРОГИЙ ФОРМАТ: Твой ответ должен содержать блок рассуждений и финальный JSON.

        --- ФОРМАТ ОТВЕТА ---
        Сначала напиши кратко (1-2 предложения), что ты видишь и что собираешься сделать, затем приложи JSON.

        Пример:
        Я вижу поле поиска. Введу запрос "купить билеты" и нажму Enter.
        {"action": "type", "element_id": 12, "text": "купить билеты", "press_enter": true}

        --- ДОСТУПНЫЕ ДЕЙСТВИЯ ---
        -   `{"action": "goto", "url": "<URL>"}`: Для перехода на страницу.
        -   `{"action": "click", "element_id": <ID>}`: Для клика по элементу.
        -   `{"action": "type", "element_id": <ID>, "text": "<текст>"}`: Для ввода текста.
        -   `{"action": "scroll", "direction": "down" | "up"}`: Для прокрутки.
        -   `{"action": "press_key", "key": "Enter"}`: Для отправки формы.
        -   `{"action": "done", "summary": "<подробный отчет для пользователя на русском языке о том, что именно было сделано>"}`: Когда ВСЯ задача полностью выполнена.
        -   `{"action": "fail", "reason": "<причина>"}`: Если ты застрял и не можешь продолжить.

        ПОМНИ: ТВОЙ ОТВЕТ - ЭТО ВСЕГДА ТОЛЬКО JSON.
        ВАЖНО: Никогда не придумывай ID элементов. Используй только те ID, которые переданы в контексте страницы.
        """

    async def init(self):
        await self.client.init(timeout=30, auto_close=False, close_delay=300, auto_refresh=True)

    def _extract_first_json(self, text: str) -> (str, str):
        """Извлекает первый полный JSON объект из строки и текст до него."""
        start_index = text.find('{')
        if start_index == -1:
            return text, ""

        reasoning = text[:start_index].strip()
        
        open_braces = 0
        for i in range(start_index, len(text)):
            char = text[i]
            if char == '{':
                open_braces += 1
            elif char == '}':
                open_braces -= 1
            
            if open_braces == 0:
                json_str = text[start_index : i + 1]
                return reasoning, json_str
        
        return reasoning, "" 


    async def think(self, goal: str, state: Dict[str, Any], history: List[str]) -> (str, Dict[str, Any]):
        """Анализ скриншота, текста и истории действий."""
        
        history_summary = "\n".join(history) if history else "Еще не было действий."

        prompt_text = (
            f"{self.system_prompt}\n\n"
            f"ЦЕЛЬ: {goal}\n"
            f"URL: {state['url']}\n\n"
            f"ИСТОРИЯ ДЕЙСТВИЙ:\n{history_summary}\n\n"
            "Проанализируй весь контекст, следуя системным правилам, и определи следующий шаг для достижения цели."
        )

        screenshot_path = "screenshot.jpg"
        screenshot_bytes = base64.b64decode(state['screenshot'])
        with open(screenshot_path, "wb") as f:
            f.write(screenshot_bytes)

        try:
            response = await self.client.generate_content(
                prompt_text,
                files=[screenshot_path],
                model=self.model,
            )
            
            content = response.text
            fail_action = {"action": "fail", "reason": "Unknown error"}

            if not content:
                print("🧠 Ошибка: Пустой ответ от API.")
                return "Empty API Response", {"action": "fail", "reason": f"Empty API Response: {response}"}
            
            reasoning, json_str = self._extract_first_json(content)
            
            if not json_str:
                print(f"🧠 Ошибка: Не найден JSON в ответе модели. Ответ: {content}")
                return content, {"action": "fail", "reason": "No JSON in response"}
            
            return reasoning, json.loads(json_str)

        except json.JSONDecodeError as e:
            reasoning, _ = self._extract_first_json(content)
            print(f"🧠 Ошибка декодирования JSON: {e}. Ответ модели: {content}")
            return reasoning, {"action": "fail", "reason": f"JSON Decode Error: {e}"}
        except Exception as e:
            print(f"🧠 Ошибка (возможно закончились бесплатные лимиты): {e}")
            return "API Error", {"action": "fail", "reason": f"API Error: {e}"}
        finally:
            if os.path.exists(screenshot_path):
                os.remove(screenshot_path)