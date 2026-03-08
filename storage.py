import json
import logging
import os
from datetime import date, datetime, timedelta


bookings = []
bot_visitors = []


drivers = {
    "Обзорная": None,
    "Медовые Водопады": None,
    "Пятигорск": None,
    "Ессентуки-Железноводск": None,
    "Суворовские": None,
}

guides = {
    "Обзорная": None,
    "Медовые Водопады": None,
    "Пятигорск": None,
    "Ессентуки-Железноводск": None,
    "Суворовские": None,
}

big_bus_drivers = {
    "Обзорная": None,
    "Медовые Водопады": None,
    "Пятигорск": None,
    "Ессентуки-Железноводск": None,
    "Суворовские": None,
}

big_bus_guides = {
    "Обзорная": None,
    "Медовые Водопады": None,
    "Пятигорск": None,
    "Ессентуки-Железноводск": None,
    "Суворовские": None,
}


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


def load_state(state_file: str):
    global drivers, guides, big_bus_drivers, big_bus_guides

    default_drivers = {
        "Обзорная": None,
        "Медовые Водопады": None,
        "Пятигорск": None,
        "Ессентуки-Железноводск": None,
        "Суворовские": None,
    }

    default_guides = {
        "Обзорная": None,
        "Медовые Водопады": None,
        "Пятигорск": None,
        "Ессентуки-Железноводск": None,
        "Суворовские": None,
    }

    default_big_drivers = {
        "Обзорная": None,
        "Медовые Водопады": None,
        "Пятигорск": None,
        "Ессентуки-Железноводск": None,
        "Суворовские": None,
    }

    default_big_guides = {
        "Обзорная": None,
        "Медовые Водопады": None,
        "Пятигорск": None,
        "Ессентуки-Железноводск": None,
        "Суворовские": None,
    }

    if os.path.exists(state_file):
        try:
            with open(state_file, "r", encoding="utf-8") as f:
                content = f.read().strip()
                data = json.loads(content) if content else {}

                drivers = {**default_drivers, **data.get("drivers", {})}
                guides = {**default_guides, **data.get("guides", {})}
                big_bus_drivers = {**default_big_drivers, **data.get("big_bus_drivers", {})}
                big_bus_guides = {**default_big_guides, **data.get("big_bus_guides", {})}
        except Exception as e:
            logging.error(f"Ошибка загрузки state.json: {e}")
            drivers = default_drivers
            guides = default_guides
            big_bus_drivers = default_big_drivers
            big_bus_guides = default_big_guides
    else:
        drivers = default_drivers
        guides = default_guides
        big_bus_drivers = default_big_drivers
        big_bus_guides = default_big_guides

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

    counts = {
        "Обзорная": 0,
        "Медовые Водопады": 0,
        "Пятигорск": 0,
        "Ессентуки-Железноводск": 0,
        "Суворовские": 0,
    }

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


def load_visitors(visitors_file: str):
    global bot_visitors

    if os.path.exists(visitors_file):
        try:
            with open(visitors_file, "r", encoding="utf-8") as f:
                content = f.read().strip()
                bot_visitors = json.loads(content) if content else []
        except Exception as e:
            logging.error(f"Ошибка загрузки bot_visitors.json: {e}")
            bot_visitors = []
    else:
        bot_visitors = []

    return bot_visitors


def save_visitors(visitors_file: str):
    with open(visitors_file, "w", encoding="utf-8") as f:
        json.dump(bot_visitors, f, ensure_ascii=False, indent=4)


def register_bot_visitor(visitors_file: str, user) -> bool:
    global bot_visitors

    now = datetime.now().isoformat(timespec="seconds")
    username = getattr(user, "username", None)
    first_name = (getattr(user, "first_name", "") or "").strip()
    last_name = (getattr(user, "last_name", "") or "").strip()
    full_name = " ".join(part for part in [first_name, last_name] if part).strip() or "Без имени"
    user_id = getattr(user, "id", None)

    if user_id is None:
        return False

    for visitor in bot_visitors:
        if visitor.get("user_id") == user_id:
            visitor["username"] = username
            visitor["full_name"] = full_name
            visitor["last_seen"] = now
            visitor["starts_count"] = int(visitor.get("starts_count", 1)) + 1
            save_visitors(visitors_file)
            return False

    bot_visitors.append(
        {
            "user_id": user_id,
            "username": username,
            "full_name": full_name,
            "first_seen": now,
            "last_seen": now,
            "starts_count": 1,
        }
    )
    save_visitors(visitors_file)
    return True


def get_bot_visitors_stats():
    today = date.today()
    week_start = today - timedelta(days=6)

    def parse_dt(value: str | None):
        if not value:
            return None
        try:
            return datetime.fromisoformat(value)
        except Exception:
            return None

    unique_total = len(bot_visitors)
    new_today = 0
    new_last_7_days = 0

    for visitor in bot_visitors:
        first_seen_dt = parse_dt(visitor.get("first_seen"))
        if not first_seen_dt:
            continue

        first_seen_date = first_seen_dt.date()
        if first_seen_date == today:
            new_today += 1
        if week_start <= first_seen_date <= today:
            new_last_7_days += 1

    recent_visitors = sorted(
        bot_visitors,
        key=lambda item: item.get("first_seen") or "",
        reverse=True,
    )

    return {
        "total": unique_total,
        "new_today": new_today,
        "new_last_7_days": new_last_7_days,
        "recent": recent_visitors,
    }
