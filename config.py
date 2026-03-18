import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

BOT_TOKEN = os.getenv("BOT_TOKEN")

# DATA_DIR — папка для всех данных.
# В Docker пробрасывается как volume ./data:/app/data
# Локально создаётся BASE_DIR/data
DATA_DIR = Path(os.getenv("DATA_DIR", str(BASE_DIR / "data")))
DATA_DIR.mkdir(exist_ok=True)

BOOKINGS_FILE = str(DATA_DIR / "bookings.json")
STATE_FILE = str(DATA_DIR / "state.json")
BOT_VISITORS_FILE = str(DATA_DIR / "bot_visitors.json")
ALLOWED_USERS_FILE = str(DATA_DIR / "allowed_users.json")
INVITES_FILE = str(DATA_DIR / "invites.json")
ADMINS_FILE = str(DATA_DIR / "admins.json")

LOCATIONS = [
    "Обзорная",
    "Медовые Водопады",
    "Пятигорск",
    "Ессентуки-Железноводск",
    "Суворовские",
]

OPEN_MANAGEMENT_FOR_ALL = True
ADMINS = [1898258533]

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