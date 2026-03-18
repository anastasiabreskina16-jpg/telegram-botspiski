import asyncio
import json
import logging
import os
import secrets
from datetime import date, datetime

from config import LOCATIONS

_write_lock = asyncio.Lock()

bookings = []
bot_visitors = []

drivers = {loc: None for loc in LOCATIONS}

guides = {loc: None for loc in LOCATIONS}

big_bus_drivers = {loc: None for loc in LOCATIONS}

big_bus_guides = {loc: None for loc in LOCATIONS}


def load_bookings(bookings_file: str):
    global bookings

    if os.path.exists(bookings_file):
        try:
            with open(bookings_file, "r", encoding="utf-8") as f:
                content = f.read().strip()
                bookings = json.loads(content) if content else []
        except Exception as e:
            logging.error(f"Ошибка загрузки bookings.json: {e}")
            bookings = []
    else:
        bookings = []

    return bookings


def save_bookings(bookings_file: str):
    with open(bookings_file, "w", encoding="utf-8") as f:
        json.dump(bookings, f, ensure_ascii=False, indent=4)


def load_bot_visitors(bot_visitors_file: str):
    global bot_visitors

    if os.path.exists(bot_visitors_file):
        try:
            with open(bot_visitors_file, "r", encoding="utf-8") as f:
                content = f.read().strip()
                data = json.loads(content) if content else []
                bot_visitors = data if isinstance(data, list) else []
        except Exception as e:
            logging.error(f"Ошибка загрузки bot_visitors.json: {e}")
            bot_visitors = []
    else:
        bot_visitors = []

    return bot_visitors


def save_bot_visitors(bot_visitors_file: str):
    with open(bot_visitors_file, "w", encoding="utf-8") as f:
        json.dump(bot_visitors, f, ensure_ascii=False, indent=4)


def register_bot_visitor(user_id: int, username: str | None = None, full_name: str | None = None):
    now_iso = datetime.now().isoformat(timespec="seconds")

    for visitor in bot_visitors:
        if visitor.get("user_id") == user_id:
            changed = False

            if visitor.get("username") != username:
                visitor["username"] = username
                changed = True

            if visitor.get("full_name") != full_name:
                visitor["full_name"] = full_name
                changed = True

            if visitor.get("last_seen") != now_iso:
                visitor["last_seen"] = now_iso
                changed = True

            return False, changed

    bot_visitors.append({
        "user_id": user_id,
        "username": username,
        "full_name": full_name,
        "first_seen": now_iso,
        "last_seen": now_iso,
    })
    return True, True


def load_state(state_file: str):
    global drivers, guides, big_bus_drivers, big_bus_guides

    default = {loc: None for loc in LOCATIONS}

    if os.path.exists(state_file):
        try:
            with open(state_file, "r", encoding="utf-8") as f:
                content = f.read().strip()
                data = json.loads(content) if content else {}

                drivers = {**default, **data.get("drivers", {})}
                guides = {**default, **data.get("guides", {})}
                big_bus_drivers = {**default, **data.get("big_bus_drivers", {})}
                big_bus_guides = {**default, **data.get("big_bus_guides", {})}
        except Exception as e:
            logging.error(f"Ошибка загрузки state.json: {e}")
            drivers = dict(default)
            guides = dict(default)
            big_bus_drivers = dict(default)
            big_bus_guides = dict(default)
    else:
        drivers = dict(default)
        guides = dict(default)
        big_bus_drivers = dict(default)
        big_bus_guides = dict(default)

    return drivers, guides, big_bus_drivers, big_bus_guides


def save_state(state_file: str):
    with open(state_file, "w", encoding="utf-8") as f:
        json.dump(
            {
                "drivers": drivers,
                "guides": guides,
                "big_bus_drivers": big_bus_drivers,
                "big_bus_guides": big_bus_guides,
            },
            f,
            ensure_ascii=False,
            indent=4,
        )


def recalc_counts():
    today_iso = date.today().isoformat()

    counts = {loc: 0 for loc in LOCATIONS}

    for b in bookings:
        location = b.get("location")
        selected_date = b.get("selected_date")

        if location in counts and selected_date == today_iso:
            counts[location] += 1

    return counts


def get_sales_dates():
    dates = set()
    for b in bookings:
        d = b.get("selected_date")
        if d:
            dates.add(d)
    return dates


async def save_bookings_async(path: str):
    async with _write_lock:
        await asyncio.to_thread(save_bookings, path)


async def save_state_async(path: str):
    async with _write_lock:
        await asyncio.to_thread(save_state, path)


async def save_bot_visitors_async(path: str):
    async with _write_lock:
        await asyncio.to_thread(save_bot_visitors, path)


# ── Приглашения ──────────────────────────────────────────────────────────────────────────────

invites: dict = {}        # token -> {issued_by, issued_at}
allowed_users: list = []  # [{user_id, username, full_name, invited_at}]


def load_invites(path: str):
    global invites
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                content = f.read().strip()
                data = json.loads(content) if content else {}
                invites = data if isinstance(data, dict) else {}
        except Exception as e:
            logging.error(f"Ошибка загрузки invites.json: {e}")
            invites = {}
    else:
        invites = {}
    return invites


def save_invites(path: str):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(invites, f, ensure_ascii=False, indent=4)


def load_allowed_users(path: str):
    global allowed_users
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                content = f.read().strip()
                data = json.loads(content) if content else []
                allowed_users = data if isinstance(data, list) else []
        except Exception as e:
            logging.error(f"Ошибка загрузки allowed_users.json: {e}")
            allowed_users = []
    else:
        allowed_users = []
    return allowed_users


def save_allowed_users(path: str):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(allowed_users, f, ensure_ascii=False, indent=4)


async def save_invites_async(path: str):
    async with _write_lock:
        await asyncio.to_thread(save_invites, path)


async def save_allowed_users_async(path: str):
    async with _write_lock:
        await asyncio.to_thread(save_allowed_users, path)


def create_invite(issued_by: int) -> str:
    token = secrets.token_urlsafe(16)
    invites[token] = {
        "issued_by": issued_by,
        "issued_at": datetime.now().isoformat(timespec="seconds"),
    }
    return token


def consume_invite(
    token: str,
    user_id: int,
    username: str | None,
    full_name: str | None,
) -> bool:
    if is_allowed(user_id):
        return True
    if token not in invites:
        return False
    del invites[token]
    allowed_users.append({
        "user_id": user_id,
        "username": username,
        "full_name": full_name,
        "invited_at": datetime.now().isoformat(timespec="seconds"),
    })
    return True


def is_allowed(user_id: int) -> bool:
    return any(u["user_id"] == user_id for u in allowed_users)


def remove_allowed_user(user_id: int) -> bool:
    """Удаляет пользователя из allowed_users. Возвращает True если был найден."""
    global allowed_users
    before = len(allowed_users)
    allowed_users = [u for u in allowed_users if u["user_id"] != user_id]
    return len(allowed_users) < before


admins: list = []  # [{user_id, username, full_name, invited_at}]


def load_admins(path: str):
    global admins
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                content = f.read().strip()
                data = json.loads(content) if content else []
                admins = data if isinstance(data, list) else []
        except Exception as e:
            logging.error(f"Ошибка загрузки admins.json: {e}")
            admins = []
    else:
        admins = []
    return admins


def save_admins(path: str):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(admins, f, ensure_ascii=False, indent=4)


async def save_admins_async(path: str):
    async with _write_lock:
        await asyncio.to_thread(save_admins, path)


def create_admin_invite(issued_by: int) -> str:
    """Генерирует одноразовый токен для руководителя с префиксом adm_."""
    token = secrets.token_urlsafe(16)
    invites[token] = {
        "issued_by": issued_by,
        "issued_at": datetime.now().isoformat(timespec="seconds"),
        "role": "admin",
    }
    return token


def consume_admin_invite(
    token: str,
    user_id: int,
    username: str | None,
    full_name: str | None,
) -> bool:
    """
    Проверяет токен с role=admin.
    Если валиден — добавляет в admins, сжигает токен, возвращает True.
    Если уже в admins — возвращает True без дублирования.
    Если токен не найден или role != admin — возвращает False.
    """
    if is_admin(user_id):
        return True
    if token not in invites:
        return False
    if invites[token].get("role") != "admin":
        return False
    del invites[token]
    admins.append({
        "user_id": user_id,
        "username": username,
        "full_name": full_name,
        "invited_at": datetime.now().isoformat(timespec="seconds"),
    })
    return True


def is_admin(user_id: int) -> bool:
    """True если user_id есть в динамическом списке руководителей."""
    return any(u["user_id"] == user_id for u in admins)


def remove_admin(user_id: int) -> bool:
    """Удаляет руководителя из списка. Возвращает True если был найден."""
    global admins
    before = len(admins)
    admins = [u for u in admins if u["user_id"] != user_id]
    return len(admins) < before
