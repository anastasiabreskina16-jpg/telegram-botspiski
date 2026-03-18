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


def create_export_calendar(year: int, month: int, sales_dates: set[str]):
    """Календарь для выбора дня выгрузки Excel. Активны только дни с продажами."""
    keyboard = []

    prev_y, prev_m = add_months(year, month, -1)
    next_y, next_m = add_months(year, month, 1)

    keyboard.append([
        InlineKeyboardButton(text="◀", callback_data=f"export_cal_nav:{prev_y}:{prev_m}"),
        InlineKeyboardButton(text=f"🗓 Выгрузка: {MONTHS_RU[month - 1]} {year}", callback_data="ignore"),
        InlineKeyboardButton(text="▶", callback_data=f"export_cal_nav:{next_y}:{next_m}"),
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
                cb = f"export_day:{current_iso}"
            elif current == date.today():
                text = f"📍{day_num}"
                cb = f"export_day:{current_iso}"
            else:
                text = "·"
                cb = "ignore"

            row.append(InlineKeyboardButton(text=text, callback_data=cb))
        keyboard.append(row)

    keyboard.append([
        InlineKeyboardButton(text="📤 Все данные", callback_data="export_day:all"),
        InlineKeyboardButton(text="⬅ Назад", callback_data="management_menu"),
    ])

    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def count_badge(count: int) -> str:
    circle = "🟢" if count >= 8 else "🔴"
    return f"{circle} {count}"


def create_main_menu(drivers: dict, guides: dict, big_bus_drivers: dict, big_bus_guides: dict, counts: dict, is_allowed: bool = False):
    obzor_count = counts.get("Обзорная", 0)
    med_count = counts.get("Медовые Водопады", 0)
    pyatigorsk_count = counts.get("Пятигорск", 0)
    ez_count = counts.get("Ессентуки-Железноводск", 0)
    suv_count = counts.get("Суворовские", 0)

    obzor_icon = "🚌" if obzor_count >= 20 else "🚐"
    med_icon = "🚌" if med_count >= 20 else "🚐"
    pyatigorsk_icon = "🚌" if pyatigorsk_count >= 20 else "🚐"
    ez_icon = "🚌" if ez_count >= 20 else "🚐"
    suv_icon = "🚌" if suv_count >= 20 else "🚐"

    keyboard = [
        [InlineKeyboardButton(
            text=f"{obzor_icon} Обзорная | 👥 {count_badge(obzor_count)} | 🚗 {drivers['Обзорная'] or '—'} | 🎤 {guides['Обзорная'] or '—'}",
            callback_data="ignore"
        )],
        [InlineKeyboardButton(
            text=f"{med_icon} Медовые Водопады | 👥 {count_badge(med_count)} | 🚗 {drivers['Медовые Водопады'] or '—'} | 🎤 {guides['Медовые Водопады'] or '—'}",
            callback_data="ignore"
        )],
        [InlineKeyboardButton(
            text=f"{pyatigorsk_icon} Пятигорск | 👥 {count_badge(pyatigorsk_count)} | 🚗 {drivers['Пятигорск'] or '—'} | 🎤 {guides['Пятигорск'] or '—'}",
            callback_data="ignore"
        )],
        [InlineKeyboardButton(
            text=f"{ez_icon} Ессентуки-Железноводск | 👥 {count_badge(ez_count)} | 🚗 {drivers['Ессентуки-Железноводск'] or '—'} | 🎤 {guides['Ессентуки-Железноводск'] or '—'}",
            callback_data="ignore"
        )],
        [InlineKeyboardButton(
            text=f"{suv_icon} Суворовские | 👥 {count_badge(suv_count)} | 🚗 {drivers['Суворовские'] or '—'} | 🎤 {guides['Суворовские'] or '—'}",
            callback_data="ignore"
        )],
    ]

    def show_big_bus_row(location: str, count: int) -> bool:
        return (
            count >= 20
            or bool(big_bus_drivers.get(location))
            or bool(big_bus_guides.get(location))
        )

    if show_big_bus_row("Обзорная", obzor_count):
        keyboard.append([InlineKeyboardButton(
            text=f"🚌 BIG | Обзорная | 🚗 {big_bus_drivers['Обзорная'] or '—'} | 🎤 {big_bus_guides['Обзорная'] or '—'}",
            callback_data="ignore"
        )])

    if show_big_bus_row("Медовые Водопады", med_count):
        keyboard.append([InlineKeyboardButton(
            text=f"🚌 BIG | Медовые Водопады | 🚗 {big_bus_drivers['Медовые Водопады'] or '—'} | 🎤 {big_bus_guides['Медовые Водопады'] or '—'}",
            callback_data="ignore"
        )])

    if show_big_bus_row("Пятигорск", pyatigorsk_count):
        keyboard.append([InlineKeyboardButton(
            text=f"🚌 BIG | Пятигорск | 🚗 {big_bus_drivers['Пятигорск'] or '—'} | 🎤 {big_bus_guides['Пятигорск'] or '—'}",
            callback_data="ignore"
        )])

    if show_big_bus_row("Ессентуки-Железноводск", ez_count):
        keyboard.append([InlineKeyboardButton(
            text=f"🚌 BIG | Ессентуки-Железноводск | 🚗 {big_bus_drivers['Ессентуки-Железноводск'] or '—'} | 🎤 {big_bus_guides['Ессентуки-Железноводск'] or '—'}",
            callback_data="ignore"
        )])

    if show_big_bus_row("Суворовские", suv_count):
        keyboard.append([InlineKeyboardButton(
            text=f"🚌 BIG | Суворовские | 🚗 {big_bus_drivers['Суворовские'] or '—'} | 🎤 {big_bus_guides['Суворовские'] or '—'}",
            callback_data="ignore"
        )])

    if is_allowed:
        keyboard.extend([
            [InlineKeyboardButton(text="📅 Новая запись", callback_data="new_booking")],
            [InlineKeyboardButton(text="❌ Отменить запись", callback_data="cancel_record")],
        ])
    else:
        keyboard.append([
            InlineKeyboardButton(text="🔒 Нужно приглашение", callback_data="invite_required")
        ])

    keyboard.extend([
        [InlineKeyboardButton(text="🔄 Обновить", callback_data="refresh_main_menu")],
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
        [
            InlineKeyboardButton(text=f"➕ 1", callback_data=f"quick_add:{location}:1"),
            InlineKeyboardButton(text=f"➕ 2", callback_data=f"quick_add:{location}:2"),
            InlineKeyboardButton(text=f"➕ 3", callback_data=f"quick_add:{location}:3"),
            InlineKeyboardButton(text=f"➕ 5", callback_data=f"quick_add:{location}:5"),
        ],
        [InlineKeyboardButton(text="📝 С данными (ФИО, паспорт)", callback_data=f"full_add:{location}")],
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
        [InlineKeyboardButton(text="👥 Сотрудники", callback_data="management:staff_list")],
        [InlineKeyboardButton(text="🔗 Пригласить сотрудника", callback_data="management:invite")],
        [InlineKeyboardButton(text="👔 Пригласить руководителя", callback_data="management:invite_admin")],
        [InlineKeyboardButton(text="👔 Руководители", callback_data="management:admin_list")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data="back_to_main")],
    ])