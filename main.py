import asyncio
from agent import BrowserAgent

async def main():
    # Инициализация агента
    # headless=False значит мы будем видеть браузер
    agent = BrowserAgent(headless=False)
    
    try:
        # Запускаем браузер один раз
        await agent.start()
        
        while True:
            # Запрашиваем задачу у пользователя
            task = input("\n📝 Какая у вас задача? (для выхода введите 'exit'): ")
            
            if task.lower() in ["exit", "quit", "выход"]:
                print("👋 До свидания!")
                break
            
            if not task:
                continue
                
            # Выполняем задачу
            await agent.run_task(task)

    except KeyboardInterrupt:
        print("\n🛑 Принудительная остановка.")
    finally:
        # Гарантированно закрываем браузер при выходе
        print("\n shutting down browser...")
        await agent.stop()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass