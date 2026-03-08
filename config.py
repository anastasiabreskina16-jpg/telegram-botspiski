import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

BOT_TOKEN = os.getenv("BOT_TOKEN")

BOOKINGS_FILE = str(BASE_DIR / "bookings.json")
STATE_FILE = str(BASE_DIR / "state.json")
BOT_VISITORS_FILE = str(BASE_DIR / "bot_visitors.json")

OPEN_MANAGEMENT_FOR_ALL = True
ADMINS = []

SELLERS = {
    "Без продавца": {"salary_per_sale": 0},
}

DRIVERS_LIST = [
    "Сергей Иванов",
    "Алексей Петров",
    "Дмитрий Соколов",
    "Игорь Морозов",
    "Андрей Волков",
    "Николай Фёдоров",
]

GUIDES_LIST = [
    "Анна Смирнова",
    "Марина Кузнецова",
    "Ольга Васильева",
    "Елена Попова",
    "Татьяна Лебедева",
    "Светлана Новикова",
]