import asyncio
import logging
import logging.handlers
from datetime import datetime, timedelta

from aiogram import Bot, Dispatcher
from aiogram_sqlite_storage.sqlitestore import SQLStorage

from config import BOT_TOKEN, BOOKINGS_FILE, STATE_FILE, BOT_VISITORS_FILE, INVITES_FILE, ALLOWED_USERS_FILE, LOCATIONS, ADMINS_FILE, DATA_DIR
import storage
from handlers import router, setup_bot
from middleware import ThrottlingMiddleware

def setup_logging():
    """Логи одновременно в консоль и в файл bot.log с ротацией по размеру."""
    fmt = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console = logging.StreamHandler()
    console.setFormatter(fmt)

    file_handler = logging.handlers.RotatingFileHandler(
        filename=str(DATA_DIR / "bot.log"),
        maxBytes=5 * 1024 * 1024,  # 5 МБ
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(fmt)

    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(console)
    root.addHandler(file_handler)


setup_logging()


async def midnight_crew_reset():
    """Сбрасывает экипаж каждый день в 00:00:05."""
    while True:
        now = datetime.now()
        tomorrow_midnight = (now + timedelta(days=1)).replace(
            hour=0, minute=0, second=5, microsecond=0
        )
        await asyncio.sleep((tomorrow_midnight - now).total_seconds())

        empty = {loc: None for loc in LOCATIONS}
        storage.drivers = dict(empty)
        storage.guides = dict(empty)
        storage.big_bus_drivers = dict(empty)
        storage.big_bus_guides = dict(empty)
        await storage.save_state_async(STATE_FILE)
        logging.info("🧹 Автосброс экипажа выполнен в полночь")


async def on_shutdown():
    """Вызывается при остановке бота — сохраняет все данные."""
    logging.info("Завершение работы — сохраняем данные...")
    try:
        await storage.save_bookings_async(BOOKINGS_FILE)
        await storage.save_state_async(STATE_FILE)
        await storage.save_bot_visitors_async(BOT_VISITORS_FILE)
        await storage.save_invites_async(INVITES_FILE)
        await storage.save_allowed_users_async(ALLOWED_USERS_FILE)
        await storage.save_admins_async(ADMINS_FILE)
        logging.info("Данные сохранены.")
    except Exception as e:
        logging.error(f"Ошибка при сохранении данных: {e}")


async def main():
    print("BOT_TOKEN loaded:", bool(BOT_TOKEN))

    if not BOT_TOKEN:
        raise ValueError("Не найден BOT_TOKEN. Создай .env или задай переменную окружения.")

    storage.load_bookings(BOOKINGS_FILE)
    storage.load_state(STATE_FILE)
    storage.load_bot_visitors(BOT_VISITORS_FILE)
    storage.load_invites(INVITES_FILE)
    storage.load_allowed_users(ALLOWED_USERS_FILE)
    storage.load_admins(ADMINS_FILE)

    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher(storage=SQLStorage(str(DATA_DIR / "fsm.db")))

    dp.shutdown.register(on_shutdown)

    setup_bot(bot)
    dp.include_router(router)
    dp.update.middleware(ThrottlingMiddleware(rate_limit=0.7))

    asyncio.create_task(midnight_crew_reset())

    print("✅ Бот запущен")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
    