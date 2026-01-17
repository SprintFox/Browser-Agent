import asyncio
from browser_agent import BrowserManager
from llm_brain import LLMBrain

class BrowserAgent:
    def __init__(self, headless: bool = False):
        self.browser = BrowserManager(headless=headless)
        self.brain = LLMBrain()

    async def start(self):
        """Запускает браузер и LLM мозг."""
        await self.browser.start()
        await self.brain.init()

    async def stop(self):
        """Останавливает браузер."""
        if self.browser:
            await self.browser.stop()

    async def run_task(self, task: str):
        print(f"\n🚀 Выполняю задачу\n")
        
        step = 0
        max_steps = 20
        history = []

        while step < max_steps:
            step += 1            
            try:
                state = await self.browser.capture_state()
                if state is None:
                    print("- ‼️ Не удалось захватить состояние страницы, возможно, она была закрыта. Прерываю задачу.")
                    break
                
                state["text_content"] = await self.browser.get_page_content()
                
                reasoning, decision = await self.brain.think(task, state, history)
                action = decision.get("action")
                
                print(f"🤔 Шаг {step}: {reasoning}")
                
                action_summary = "Действие не определено"

                if action == "done":
                    summary = decision.get('summary', 'Задача выполнена.')
                    print(f"✅ {summary}")
                    action_summary = f"Завершил задачу: {summary}"
                    history.append(f"Шаг {step}: {reasoning}\nДействие: {action_summary}")
                    break
                
                elif action == "fail":
                    reason = decision.get('reason', 'Неизвестная ошибка.')
                    print(f"⛔ {reason}")
                    action_summary = f"Ошибка: {reason}"
                    history.append(f"Шаг {step}: {reasoning}\nДействие: {action_summary}")
                    break

                elif action == "goto":
                    url = decision.get("url")
                    await self.browser.go_to(url)
                    action_summary = f"Перешел по адресу: {url}"

                elif action == "click":
                    element_id = decision.get('element_id')
                    await self.browser.execute_action(action, decision)
                    action_summary = f"Кликнул по элементу #{element_id}"

                elif action == "type":
                    element_id = decision.get('element_id')
                    text = decision.get('text')
                    await self.browser.execute_action(action, decision)
                    action_summary = f"Ввел '{text}' в элемент #{element_id}"

                else:
                    await self.browser.execute_action(action, decision)
                    action_summary = f"Выполнил '{action}' с параметрами: {decision}"

                history.append(f"Шаг {step}: {reasoning}\nДействие: {action_summary}")


            except Exception as e:
                print(f"💥 Произошла ошибка на шаге {step}: {e}")
                history.append(f"- Исключение на шаге {step}: {e}")
                break
        
        if step >= max_steps:
            print("Превышено максимальное количество шагов.")
            
        await self.browser.clear_markers()