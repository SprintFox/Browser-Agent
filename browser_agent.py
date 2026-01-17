import asyncio
import base64
from typing import List, Dict, Any, Optional
from playwright.async_api import async_playwright, Page, BrowserContext
from playwright._impl._errors import TargetClosedError

class BrowserManager:
    """
    Класс отвечает за 'руки' и 'глаза' агента.
    Он управляет браузером и подготавливает визуальную информацию для нейросети.
    """
    def __init__(self, headless: bool = False, user_data_dir: Optional[str] = "./browser_data"):
        self.headless = headless
        self.user_data_dir = user_data_dir
        self.playwright = None
        self.context = None
        self.page = None
        self.element_cache = {}

    async def _handle_new_page(self, new_page: Page):
        """Обработчик события открытия новой вкладки."""
        try:
            print(f"🔄 Обнаружена новая вкладка, переключаюсь...")
            await new_page.wait_for_load_state(timeout=5000)
            
            if new_page.is_closed():
                print("⚠️ Новая вкладка была закрыта до того, как удалось на нее переключиться.")
                return

            await new_page.bring_to_front()
            self.page = new_page
            print(f"✅ Успешно переключился на {new_page.url}")
        
        except TargetClosedError:
            print("⚠️ Не удалось переключиться на новую вкладку, так как она была быстро закрыта.")
        except Exception as e:
            print(f"⚠️ Ошибка при обработке новой вкладки: {e}")

    async def start(self):
        """Запуск браузера с сохранением сессии (Persistent Context)"""
        self.playwright = await async_playwright().start()
        
        if self.user_data_dir:
            self.context = await self.playwright.chromium.launch_persistent_context(
                user_data_dir=self.user_data_dir,
                headless=self.headless,
                viewport={"width": 1000, "height": 800},
                args=["--disable-blink-features=AutomationControlled"]
            )
        else:
            browser = await self.playwright.chromium.launch(headless=self.headless)
            self.context = await browser.new_context(viewport={"width": 1000, "height": 800})

        self.context.on("page", self._handle_new_page)

        self.page = self.context.pages[0] if self.context.pages else await self.context.new_page()
        print("🌐 Браузер запущен")

    async def stop(self):
        if self.context:
            self.context.remove_listener("page", self._handle_new_page)
            await self.context.close()
        if self.playwright:
            await self.playwright.stop()

    async def go_to(self, url: str):
        clean_url = url.strip().strip('"').strip("'")
        if "(" in clean_url and ")" in clean_url:
            import re
            match = re.search(r'\((https?://[^\)]+)\)', clean_url)
            if match:
                clean_url = match.group(1)
            else:
                clean_url = clean_url.split('(')[-1].split(')')[0]
        
        print(f"🔗 Переход по адресу: {clean_url}")
        await self.page.goto(clean_url, wait_until="domcontentloaded")
        await asyncio.sleep(2)

    async def get_page_content(self) -> str:
        """Извлекает текстовое содержимое страницы."""
        try:
            if self.page.is_closed():
                return "Страница была закрыта."
            await self.page.wait_for_load_state('domcontentloaded', timeout=10000)
            content = await self.page.locator('body').inner_text()
            return content[:15000]
        except TargetClosedError:
            return "Страница была закрыта (TargetClosedError)."
        except Exception as e:
            print(f"⚠️ Не удалось получить контент страницы: {e}")
            return f"Не удалось получить контент страницы: {e}"


    async def capture_state(self) -> Optional[Dict[str, Any]]:
        """
        Ключевая функция:
        1. Внедряет JS для разметки всех интерактивных элементов.
        2. Делает скриншот с нарисованными метками.
        3. Возвращает скриншот и список элементов для LLM.
        """
        try:
            if not self.page or self.page.is_closed():
                print("⚠️ Страница для захвата состояния была закрыта.")
                return None
            await self.page.bring_to_front()
        except TargetClosedError:
            print("⚠️ Страница для захвата состояния была закрыта (TargetClosedError).")
            return None

        js_injection = """
        () => {
            const items = [];
            const interactiveSelectors = 'a, button, input, textarea, select, [onclick], [role="button"], [role="link"]';
            const elements = document.querySelectorAll(interactiveSelectors);
            
            document.querySelectorAll('.ai-agent-marker').forEach(e => e.remove());

            let index = 0;
            elements.forEach((el) => {
                const rect = el.getBoundingClientRect();

                const style = window.getComputedStyle(el);
                if (rect.width === 0 || rect.height === 0 || style.visibility === 'hidden' || style.display === 'none') {
                    return;
                }

                const isOutside = (
                    rect.bottom < 0 ||
                    rect.right < 0 ||
                    rect.left > (window.innerWidth || document.documentElement.clientWidth) ||
                    rect.top > (window.innerHeight || document.documentElement.clientHeight)
                );
                if (isOutside) return;

                const centerX = rect.left + rect.width / 2;
                const centerY = rect.top + rect.height / 2;
                const elementAtPoint = document.elementFromPoint(centerX, centerY);

                if (elementAtPoint !== null) {
                    const isVisible = el.contains(elementAtPoint) || elementAtPoint.contains(el);
                    if (!isVisible) return; 
                }

                if (el.disabled || el.getAttribute('aria-disabled') === 'true') {
                    return; 
                }
                
                index++;
                
                const marker = document.createElement('div');
                marker.className = 'ai-agent-marker';
                marker.textContent = index;
                marker.style.position = 'fixed';
                marker.style.left = rect.left + 'px';
                marker.style.top = rect.top + 'px';
                marker.style.zIndex = '999999';
                marker.style.pointerEvents = 'none';
                marker.style.backgroundColor = 'rgba(255, 255, 255, 1)';
                marker.style.color = 'black';
                marker.style.border = '1px solid rgba(0, 0, 0, 1)';
                marker.style.opacity = '0.6';
                marker.style.width = '20px';
                marker.style.height = '20px';
                marker.style.borderRadius = '50%';            
                marker.style.display = 'flex';
                marker.style.alignItems = 'center';   
                marker.style.justifyContent = 'center'; 
                marker.style.fontSize = '10px';
                marker.style.fontWeight = 'bold';
                document.body.appendChild(marker);

                items.push({
                    id: index,
                    tagName: el.tagName.toLowerCase(),
                    text: el.innerText ? el.innerText.slice(0, 50) : '',
                    type: el.type || '',
                    placeholder: el.placeholder || '',
                    ariaLabel: el.ariaLabel || ''
                });
                
                if (!window._ai_elements) window._ai_elements = {};
                window._ai_elements[index] = el;
                
            });
            return items;
        }
        """
        try:
            elements_info = await self.page.evaluate(js_injection)
            screenshot_bytes = await self.page.screenshot(type="jpeg", quality=80)
            await self.clear_markers()
        except TargetClosedError:
            print("⚠️ Страница была закрыта во время выполнения JS или снятия скриншота.")
            return None
        
        screenshot_b64 = base64.b64encode(screenshot_bytes).decode('utf-8')
        
        return {
            "screenshot": screenshot_b64,
            "elements": elements_info,
            "url": self.page.url
        }

    async def clear_markers(self):
        """Removes all visible AI agent markers from the page."""
        try:
            if self.page and not self.page.is_closed():
                await self.page.evaluate("document.querySelectorAll('.ai-agent-marker').forEach(e => e.remove())")
        except TargetClosedError:
            print("⚠️ Не удалось удалить маркеры: страница была закрыта.")
        except Exception as e:
            print(f"⚠️ Ошибка при удалении маркеров: {e}")

    async def execute_action(self, action_type: str, params: Dict[str, Any]):
        """Выполнение действий на основе ID элемента"""
        try:
            if self.page.is_closed():
                print("❌ Ошибка: Попытка выполнить действие на закрытой странице.")
                return

            if action_type == "click":
                el_id = params.get("element_id")
                await self.page.evaluate(f"window._ai_elements[{el_id}].click()")
                print(f"🖱️ Клик по элементу #{el_id}")
                
            elif action_type == "type":
                el_id = params.get("element_id")
                text = params.get("text")
                await self.page.evaluate(f"window._ai_elements[{el_id}].value = ''")
                await self.page.evaluate(f"window._ai_elements[{el_id}].focus()")
                await self.page.keyboard.type(text) 
                print(f"⌨️ Ввод текста '{text}' в элемент #{el_id}")

            elif action_type == "scroll":
                direction = params.get("direction", "down")
                if direction == "down":
                    await self.page.evaluate("window.scrollBy(0, 500)")
                else:
                    await self.page.evaluate("window.scrollBy(0, -500)")
                print(f"📜 Скролл {direction}")
            
            elif action_type == "press_key":
                key = params.get("key")
                await self.page.keyboard.press(key)
                print(f"🎹 Нажата клавиша {key}")

            await asyncio.sleep(3) 

        except TargetClosedError:
            print(f"❌ Ошибка выполнения действия: Страница была закрыта.")
        except Exception as e:
            print(f"❌ Ошибка выполнения действия: {e}")