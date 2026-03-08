import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from config import BOT_TOKEN, BOOKINGS_FILE, STATE_FILE, BOT_VISITORS_FILE
import storage
from handlers import router, setup_bot

logging.basicConfig(level=logging.INFO)


async def main():
    print("BOT_TOKEN loaded:", bool(BOT_TOKEN))

    if not BOT_TOKEN:
        raise ValueError("Не найден BOT_TOKEN. Создай .env или задай переменную окружения.")

    storage.load_bookings(BOOKINGS_FILE)
    storage.load_state(STATE_FILE)
    storage.load_visitors(BOT_VISITORS_FILE)

    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher(storage=MemoryStorage())

    setup_bot(bot)
    dp.include_router(router)

    print("✅ Бот запущен")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())