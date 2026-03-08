import calendar
from datetime import date, timedelta

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from config import DRIVERS_LIST, GUIDES_LIST


MONTHS_RU = [
    "Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
    "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"
]

DAYS_RU = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]


def add_months(year: int, month: int, delta: int):
    month += delta
    while month < 1:
        month += 12
        year -= 1
    while month > 12:
        month -= 12
        year += 1
    return year, month


def create_calendar(year: int, month: int, min_date: date, max_date: date, selected_date: str | None = None):
    keyboard = []

    prev_y, prev_m = add_months(year, month, -1)
    next_y, next_m = add_months(year, month, 1)

    prev_month_first = date(prev_y, prev_m, 1)
    next_month_first = date(next_y, next_m, 1)
    min_month_first = date(min_date.year, min_date.month, 1)
    max_month_first = date(max_date.year, max_date.month, 1)

    keyboard.append([
        InlineKeyboardButton(
            text="◀" if prev_month_first >= min_month_first else " ",
            callback_data=f"cal_nav:{prev_y}:{prev_m}" if prev_month_first >= min_month_first else "ignore"
        ),
        InlineKeyboardButton(
            text=f"🗓 {MONTHS_RU[month - 1]} {year}",
            callback_data="ignore"
        ),
        InlineKeyboardButton(
            text="▶" if next_month_first <= max_month_first else " ",
            callback_data=f"cal_nav:{next_y}:{next_m}" if next_month_first <= max_month_first else "ignore"
        ),
    ])

    keyboard.append([
        InlineKeyboardButton(text=day, callback_data="ignore")
        for day in DAYS_RU
    ])

    cal = calendar.monthcalendar(year, month)

    for week in cal:
        row = []
        for day_num in week:
            if day_num == 0:
                row.append(InlineKeyboardButton(text=" ", callback_data="ignore"))
                continue

            current = date(year, month, day_num)

            if not (min_date <= current <= max_date):
                row.append(InlineKeyboardButton(text="·", callback_data="ignore"))
                continue

            current_iso = current.isoformat()

            if selected_date == current_iso:
                text = f"✅{day_num}"
            elif current == date.today():
                text = f"📍{day_num}"
            else:
                text = str(day_num)

            row.append(
                InlineKeyboardButton(
                    text=text,
                    callback_data=f"date:{current_iso}"
                )
            )
        keyboard.append(row)

    keyboard.append([
        InlineKeyboardButton(text="📍 Сегодня", callback_data="cal_today"),
        InlineKeyboardButton(text="❌ Отмена", callback_data="back_to_main")
    ])

    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def create_sales_calendar(year: int, month: int, sales_dates: set[str]):
    keyboard = []

    prev_y, prev_m = add_months(year, month, -1)
    next_y, next_m = add_months(year, month, 1)

    keyboard.append([
        InlineKeyboardButton(text="◀", callback_data=f"sales_cal_nav:{prev_y}:{prev_m}"),
        InlineKeyboardButton(text=f"🗓 Продажи: {MONTHS_RU[month - 1]} {year}", callback_data="ignore"),
        InlineKeyboardButton(text="▶", callback_data=f"sales_cal_nav:{next_y}:{next_m}"),
    ])

    keyboard.append([
        InlineKeyboardButton(text=day, callback_data="ignore")
        for day in DAYS_RU
    ])

    cal = calendar.monthcalendar(year, month)

    for week in cal:
        row = []
        for day_num in week:
            if day_num == 0:
                row.append(InlineKeyboardButton(text=" ", callback_data="ignore"))
                continue

            current = date(year, month, day_num)
            current_iso = current.isoformat()

            if current_iso in sales_dates:
                text = f"🔴{day_num}"
            elif current == date.today():
                text = f"📍{day_num}"
            else:
                text = str(day_num)

            row.append(
                InlineKeyboardButton(
                    text=text,
                    callback_data=f"sales_day:{current_iso}"
                )
            )
        keyboard.append(row)

    keyboard.append([
        InlineKeyboardButton(text="⬅ Назад", callback_data="management_menu")
    ])

    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def count_badge(count: int) -> str:
    circle = "🟢" if count >= 8 else "🔴"
    return f"{circle} {count}"


def create_main_menu(drivers: dict, guides: dict, big_bus_drivers: dict, big_bus_guides: dict, counts: dict):
    locations = [
        "Обзорная",
        "Медовые Водопады",
        "Пятигорск",
        "Ессентуки-Железноводск",
        "Суворовские",
    ]

    short_names = {
        "Обзорная": "Обзорная",
        "Медовые Водопады": "Медовые Водопады",
        "Пятигорск": "Пятигорск",
        "Ессентуки-Железноводск": "Ессентуки-Железноводск",
        "Суворовские": "Суворовские",
    }

    keyboard = []

    for location in locations:
        count = counts.get(location, 0)
        icon = "🚌" if count >= 20 else "🚐"

        keyboard.append([InlineKeyboardButton(
            text=f"{icon} {short_names[location]} | 👥 {count_badge(count)} | 🚗 {drivers[location] or '—'} | 🎤 {guides[location] or '—'}",
            callback_data="ignore"
        )])

        has_big_bus_crew = bool(big_bus_drivers.get(location) or big_bus_guides.get(location))
        needs_big_bus = count > 21

        if has_big_bus_crew or needs_big_bus:
            keyboard.append([InlineKeyboardButton(
                text=f"🚌 BIG | {short_names[location]} | 🚗 {big_bus_drivers[location] or '—'} | 🎤 {big_bus_guides[location] or '—'}",
                callback_data="ignore"
            )])

    keyboard.extend([
        [InlineKeyboardButton(text="📅 Новая запись", callback_data="new_booking")],
        [InlineKeyboardButton(text="❌ Отменить запись", callback_data="cancel_record")],
        [InlineKeyboardButton(text="👨‍💼 Руководство", callback_data="management_menu")],
    ])

    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def create_location_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🏔 ДАЛЬНИЕ", callback_data="ignore"),
            InlineKeyboardButton(text="🏞 БЛИЖНИЕ", callback_data="ignore"),
        ],
        [
            InlineKeyboardButton(text="Грозный", callback_data="location:Грозный"),
            InlineKeyboardButton(text="Медовые Водопады ➕", callback_data="location:Медовые Водопады"),
        ],
        [
            InlineKeyboardButton(text="Эльбрус", callback_data="location:Эльбрус"),
            InlineKeyboardButton(text="Обзорная ➕", callback_data="location:Обзорная"),
        ],
        [
            InlineKeyboardButton(text="Домбай ➕", callback_data="location:Домбай"),
            InlineKeyboardButton(text="Пятигорск ➕", callback_data="location:Пятигорск"),
        ],
        [
            InlineKeyboardButton(text="Архыз ➕", callback_data="location:Архыз"),
            InlineKeyboardButton(text="Ессентуки-Железноводск ➕", callback_data="location:Ессентуки-Железноводск"),
        ],
        [
            InlineKeyboardButton(text="Чегем", callback_data="location:Чегем"),
            InlineKeyboardButton(text="Суворовские ➕", callback_data="location:Суворовские"),
        ],
        [
            InlineKeyboardButton(text="Осетия", callback_data="location:Осетия"),
            InlineKeyboardButton(text="⬅ Назад в меню", callback_data="back_to_main"),
        ],
    ])


def create_quick_add_keyboard(location: str):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"➕ Добавить в {location}", callback_data=f"quick_add:{location}")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data="back_to_main")],
    ])


def create_driver_select_keyboard(prefix: str):
    rows = []
    for name in DRIVERS_LIST:
        rows.append([InlineKeyboardButton(text=name, callback_data=f"{prefix}:{name}")])
    rows.append([InlineKeyboardButton(text="⬅ Назад", callback_data="management:staff")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def create_guide_select_keyboard(prefix: str):
    rows = []
    for name in GUIDES_LIST:
        rows.append([InlineKeyboardButton(text=name, callback_data=f"{prefix}:{name}")])
    rows.append([InlineKeyboardButton(text="⬅ Назад", callback_data="management:staff")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def create_management_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📅 Статистика по дням", callback_data="management:stats_days")],
        [InlineKeyboardButton(text="🗓 Календарь продаж", callback_data="management:sales_calendar")],
        [InlineKeyboardButton(text="💼 Статистика по продавцам", callback_data="management:stats_sellers")],
        [InlineKeyboardButton(text="💰 Зарплаты продавцов", callback_data="management:salary")],
        [InlineKeyboardButton(text="📤 Выгрузить Excel общая статистика", callback_data="management:excel")],
        [InlineKeyboardButton(text="👨‍✈️ Назначить экипаж", callback_data="management:staff")],
        [InlineKeyboardButton(text="🧹 Очистить экипаж", callback_data="management:reset_staff")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data="back_to_main")],
    ])