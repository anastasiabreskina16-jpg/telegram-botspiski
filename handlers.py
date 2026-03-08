import logging
from datetime import date, timedelta, datetime
from collections import defaultdict

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from aiogram import Router
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    FSInputFile,
)
from aiogram.fsm.context import FSMContext

import storage
from config import BOOKINGS_FILE, STATE_FILE, BOT_VISITORS_FILE, OPEN_MANAGEMENT_FOR_ALL, ADMINS, SELLERS
from states import BookingForm
from keyboards import (
    create_main_menu,
    create_location_keyboard,
    create_management_menu,
    create_calendar,
    create_sales_calendar,
    create_quick_add_keyboard,
    create_driver_select_keyboard,
    create_guide_select_keyboard,
)

router = Router()

user_data = {}
active_users = set()
main_menu_messages = {}
bot_instance = None

MAIN_MENU_TEXT = "🏠 Главное меню"
START_BUYER_TEXT = (
    "👋 Добро пожаловать!\n\n"
    "Что показывает таблица на главном экране:\n"
    "• Обзорная, Медовые Водопады, Пятигорск, Ессентуки-Железноводск, Суворовские — это направления экскурсий.\n"
    "• 👥 число — сколько пассажиров записано сегодня по этому направлению.\n"
    "• 🚗 — назначенный водитель.\n"
    "• 🎤 — назначенный экскурсовод.\n"
    "• 🚐 или 🚌 — какой транспорт нужен по количеству пассажиров.\n\n"
    "Информация обрабатывается быстро и отображается почти в режиме реального времени.\n\n"
    "Для записи пассажира нажмите: 📅 Новая запись\n"
    "Для возврата в меню: /menu"
)


def setup_bot(bot):
    global bot_instance
    bot_instance = bot


def safe_user_data(user_id: int):
    if user_id not in user_data:
        user_data[user_id] = {}
    return user_data[user_id]


def valid_birth_date(text: str) -> bool:
    try:
        parsed = datetime.strptime(text, "%d.%m.%Y").date()
        return parsed <= date.today()
    except ValueError:
        return False


def has_management_access(user_id: int) -> bool:
    if OPEN_MANAGEMENT_FOR_ALL:
        return True
    return user_id in ADMINS


def get_main_menu():
    counts = storage.recalc_counts()
    return create_main_menu(
        storage.drivers,
        storage.guides,
        storage.big_bus_drivers,
        storage.big_bus_guides,
        counts,
    )


def register_main_menu_message(user_id: int, message_id: int):
    main_menu_messages[user_id] = message_id


def build_passengers_excel(bookings, filename="report.xlsx"):
    wb = Workbook()
    wb.remove(wb.active)

    grouped = {}
    for b in bookings:
        trip_date = b.get("selected_date", "")
        location = b.get("location", "Без направления")
        key = (trip_date, location)
        grouped.setdefault(key, []).append(b)

    if not grouped:
        ws = wb.create_sheet("Пусто")
        ws["A1"] = "Нет данных"
        wb.save(filename)
        return filename

    title_fill = PatternFill(fill_type="solid", fgColor="1F4E79")
    header_fill = PatternFill(fill_type="solid", fgColor="4472C4")
    white_font = Font(color="FFFFFF", bold=True)
    bold_font = Font(bold=True)
    center = Alignment(horizontal="center", vertical="center")
    left = Alignment(horizontal="left", vertical="center")
    thin = Side(style="thin", color="000000")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    for (trip_date, location), rows in grouped.items():
        sheet_name = f"{location[:20]} {trip_date}"[:31]
        ws = wb.create_sheet(sheet_name)

        title = f"{location} {trip_date}".strip()
        ws.merge_cells("A1:E1")
        ws["A1"] = title
        ws["A1"].font = white_font
        ws["A1"].fill = title_fill
        ws["A1"].alignment = center
        ws["A1"].border = border

        headers = ["№", "ФИО", "Дата рождения", "Серия/Номер паспорта", "Дата отправления"]
        for col, header in enumerate(headers, start=1):
            cell = ws.cell(row=2, column=col, value=header)
            cell.font = bold_font
            cell.fill = header_fill
            cell.alignment = center
            cell.border = border

        for idx, b in enumerate(rows, start=1):
            fio = b.get("fio", "") or ""
            birth_date = b.get("birth_date", "") or ""
            doc_number = b.get("doc_number", "") or ""

            values = [idx, fio, birth_date, doc_number, trip_date]

            for col, value in enumerate(values, start=1):
                cell = ws.cell(row=idx + 2, column=col, value=value)
                cell.border = border
                cell.alignment = left if col == 2 else center

        ws.column_dimensions["A"].width = 5
        ws.column_dimensions["B"].width = 35
        ws.column_dimensions["C"].width = 15
        ws.column_dimensions["D"].width = 22
        ws.column_dimensions["E"].width = 16

    wb.save(filename)
    return filename


def build_day_summary(target_date: str) -> str:
    rows = [b for b in storage.bookings if b.get("selected_date") == target_date]
    if not rows:
        return f"📅 {target_date}\n\nНет продаж"

    stats = defaultdict(int)
    for b in rows:
        stats[b.get("location", "Без направления")] += 1

    lines = [f"📅 Продажи на {target_date}", ""]
    for location, count in sorted(stats.items()):
        lines.append(f"{location} — {count}")

    return "\n".join(lines)


def build_bot_visitors_report() -> str:
    stats = storage.get_bot_visitors_stats()
    recent = stats["recent"][:15]

    lines = [
        "👥 Отчёт по новым посетителям бота",
        "",
        f"Всего уникальных пользователей: {stats['total']}",
        f"Новых сегодня: {stats['new_today']}",
        f"Новых за 7 дней: {stats['new_last_7_days']}",
    ]

    if not recent:
        lines.append("")
        lines.append("Пока данных нет.")
        return "\n".join(lines)

    lines.append("")
    lines.append("Последние новые пользователи:")

    for idx, visitor in enumerate(recent, start=1):
        username = visitor.get("username")
        username_text = f"@{username}" if username else "без username"
        full_name = visitor.get("full_name") or "Без имени"
        first_seen = visitor.get("first_seen", "—").replace("T", " ")
        user_id = visitor.get("user_id", "—")
        starts_count = visitor.get("starts_count", 1)
        lines.append(
            f"{idx}. {full_name} | {username_text} | ID: {user_id}\n"
            f"   Первый вход: {first_seen} | /start: {starts_count}"
        )

    return "\n".join(lines)


async def send_main_menu(message: Message, user_id: int):
    sent = await message.answer(MAIN_MENU_TEXT, reply_markup=get_main_menu())
    register_main_menu_message(user_id, sent.message_id)
    return sent


async def edit_to_main_menu(message: Message, user_id: int):
    try:
        await message.edit_text(MAIN_MENU_TEXT, reply_markup=get_main_menu())
        register_main_menu_message(user_id, message.message_id)
    except Exception:
        sent = await message.answer(MAIN_MENU_TEXT, reply_markup=get_main_menu())
        register_main_menu_message(user_id, sent.message_id)


async def update_or_send_main_menu(user_id: int):
    if bot_instance is None:
        return

    markup = get_main_menu()
    message_id = main_menu_messages.get(user_id)

    if message_id:
        try:
            await bot_instance.edit_message_text(
                chat_id=user_id,
                message_id=message_id,
                text=MAIN_MENU_TEXT,
                reply_markup=markup,
            )
            return
        except Exception:
            pass

    try:
        sent = await bot_instance.send_message(
            user_id,
            MAIN_MENU_TEXT,
            reply_markup=markup,
        )
        register_main_menu_message(user_id, sent.message_id)
    except Exception as e:
        logging.warning(f"Не удалось обновить меню для {user_id}: {e}")


async def refresh_all_menus(skip_user_id: int | None = None):
    for user in list(active_users):
        if skip_user_id is not None and user == skip_user_id:
            continue
        await update_or_send_main_menu(user)


@router.message(CommandStart())
async def show_start(message: Message):
    active_users.add(message.from_user.id)
    storage.register_bot_visitor(BOT_VISITORS_FILE, message.from_user)
    await message.answer(START_BUYER_TEXT)
    await send_main_menu(message, message.from_user.id)


@router.message(Command("menu"))
async def show_main_menu(message: Message):
    active_users.add(message.from_user.id)
    await send_main_menu(message, message.from_user.id)


@router.message(Command("id"))
async def show_id(message: Message):
    await message.answer(f"Ваш Telegram ID: {message.from_user.id}")


@router.message(Command("bot_visitors"))
async def show_bot_visitors(message: Message):
    if not has_management_access(message.from_user.id):
        await message.answer("⛔ Нет доступа")
        return

    await message.answer(build_bot_visitors_report())


@router.callback_query(lambda c: c.data == "new_booking")
async def start_new_booking(callback: CallbackQuery):
    active_users.add(callback.from_user.id)
    today = date.today()
    max_date = today + timedelta(days=65)

    safe_user_data(callback.from_user.id).clear()

    await callback.message.edit_text(
        "📅 Выберите дату:",
        reply_markup=create_calendar(today.year, today.month, today, max_date)
    )
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("cal_nav:"))
async def navigate_calendar(callback: CallbackQuery):
    active_users.add(callback.from_user.id)
    _, y, m = callback.data.split(":")
    year = int(y)
    month = int(m)

    today = date.today()
    max_date = today + timedelta(days=65)
    selected_date = safe_user_data(callback.from_user.id).get("selected_date")

    await callback.message.edit_text(
        "📅 Выберите дату:",
        reply_markup=create_calendar(year, month, today, max_date, selected_date)
    )
    await callback.answer()


@router.callback_query(lambda c: c.data == "cal_today")
async def calendar_today(callback: CallbackQuery):
    active_users.add(callback.from_user.id)
    today = date.today()
    max_date = today + timedelta(days=65)

    await callback.message.edit_text(
        "📅 Выберите дату:",
        reply_markup=create_calendar(today.year, today.month, today, max_date, today.isoformat())
    )
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("date:"))
async def select_date(callback: CallbackQuery):
    active_users.add(callback.from_user.id)
    selected_date = callback.data.split(":", 1)[1]
    safe_user_data(callback.from_user.id)["selected_date"] = selected_date

    await callback.message.edit_text(
        f"📅 Дата выбрана: {selected_date}\n\nВыберите направление:",
        reply_markup=create_location_keyboard()
    )
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("location:"))
async def select_location(callback: CallbackQuery, state: FSMContext):
    active_users.add(callback.from_user.id)
    location = callback.data.split(":", 1)[1]
    safe_user_data(callback.from_user.id)["location"] = location

    quick_locations = {
        "Медовые Водопады",
        "Обзорная",
        "Домбай",
        "Архыз",
        "Пятигорск",
        "Ессентуки-Железноводск",
        "Суворовские",
    }

    if location in quick_locations:
        await callback.message.edit_text(
            f"📍 Направление: {location}\n\nВыберите действие:",
            reply_markup=create_quick_add_keyboard(location)
        )
        await callback.answer()
        return

    await callback.message.answer("👤 Введите ФИО туриста")
    await state.set_state(BookingForm.fio)
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("quick_add:"))
async def quick_add_booking(callback: CallbackQuery):
    active_users.add(callback.from_user.id)
    location = callback.data.split(":", 1)[1]
    data = safe_user_data(callback.from_user.id)

    required = ["selected_date", "location"]
    if not all(k in data for k in required):
        await callback.message.answer("⚠️ Данные потеряны. Начните запись заново.")
        await edit_to_main_menu(callback.message, callback.from_user.id)
        await callback.answer()
        return

    booking = {
        "timestamp": datetime.now().isoformat(),
        "source": "Без продавца",
        "selected_date": data["selected_date"],
        "location": location,
        "fio": "1 человек",
        "birth_date": "-",
        "doc_number": "-",
    }

    storage.bookings.append(booking)
    storage.save_bookings(BOOKINGS_FILE)

    await callback.answer(f"Добавлено: {location} | 1 человек | {data['selected_date']}")
    await edit_to_main_menu(callback.message, callback.from_user.id)
    await refresh_all_menus(skip_user_id=callback.from_user.id)

    user_data.pop(callback.from_user.id, None)


@router.message(BookingForm.fio)
async def process_fio(message: Message, state: FSMContext):
    fio = (message.text or "").strip()

    if len(fio) < 5:
        await message.answer("Введите ФИО корректно")
        return

    safe_user_data(message.from_user.id)["fio"] = fio

    await message.answer("📅 Дата рождения (ДД.ММ.ГГГГ)")
    await state.set_state(BookingForm.birth_date)


@router.message(BookingForm.birth_date)
async def process_birth(message: Message, state: FSMContext):
    birth = (message.text or "").strip()

    if not valid_birth_date(birth):
        await message.answer("❌ Неверный формат даты. Введите так: ДД.ММ.ГГГГ")
        return

    safe_user_data(message.from_user.id)["birth_date"] = birth

    await message.answer("📄 Номер документа")
    await state.set_state(BookingForm.doc_number)


@router.message(BookingForm.doc_number)
async def process_doc(message: Message, state: FSMContext):
    active_users.add(message.from_user.id)
    doc_number = (message.text or "").strip()

    if len(doc_number) < 3:
        await message.answer("Введите номер документа корректно")
        return

    data = user_data.get(message.from_user.id)
    required = ["selected_date", "location", "fio", "birth_date"]

    if not data or not all(k in data for k in required):
        await message.answer("⚠️ Данные записи потеряны. Начните заново.")
        await send_main_menu(message, message.from_user.id)
        await state.clear()
        return

    booking = {
        "timestamp": datetime.now().isoformat(),
        "source": "Без продавца",
        "selected_date": data["selected_date"],
        "location": data["location"],
        "fio": data["fio"],
        "birth_date": data["birth_date"],
        "doc_number": doc_number,
    }

    storage.bookings.append(booking)
    storage.save_bookings(BOOKINGS_FILE)

    await message.answer("✅ Запись создана")
    await send_main_menu(message, message.from_user.id)
    await refresh_all_menus(skip_user_id=message.from_user.id)

    user_data.pop(message.from_user.id, None)
    await state.clear()


@router.callback_query(lambda c: c.data == "cancel_record")
async def cancel_record(callback: CallbackQuery):
    active_users.add(callback.from_user.id)
    if not storage.bookings:
        await callback.message.answer("Нет записей")
        await callback.answer()
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[])

    for b in storage.bookings[-50:]:
        kb.inline_keyboard.append([
            InlineKeyboardButton(
                text=f"{b['fio']} | {b['selected_date']} | {b['location']}",
                callback_data=f"cancel:{b['timestamp']}"
            )
        ])

    kb.inline_keyboard.append([
        InlineKeyboardButton(text="⬅ Назад", callback_data="back_to_main")
    ])

    await callback.message.answer("Выберите запись для отмены:", reply_markup=kb)
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("cancel:"))
async def cancel_confirm(callback: CallbackQuery):
    active_users.add(callback.from_user.id)
    ts = callback.data.split(":", 1)[1]
    before = len(storage.bookings)

    storage.bookings = [b for b in storage.bookings if b["timestamp"] != ts]

    if len(storage.bookings) == before:
        await callback.message.answer("Запись не найдена")
        await callback.answer()
        return

    storage.save_bookings(BOOKINGS_FILE)

    await callback.message.answer("❌ Запись отменена")
    await edit_to_main_menu(callback.message, callback.from_user.id)
    await refresh_all_menus(skip_user_id=callback.from_user.id)
    await callback.answer()


@router.callback_query(lambda c: c.data == "management_menu")
async def management_menu(callback: CallbackQuery):
    active_users.add(callback.from_user.id)
    if not has_management_access(callback.from_user.id):
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    try:
        await callback.message.edit_text(
            "👨‍💼 Панель руководства",
            reply_markup=create_management_menu()
        )
    except Exception:
        await callback.message.answer(
            "👨‍💼 Панель руководства",
            reply_markup=create_management_menu()
        )

    await callback.answer()


@router.callback_query(lambda c: c.data == "management:sales_calendar")
async def management_sales_calendar(callback: CallbackQuery):
    active_users.add(callback.from_user.id)
    if not has_management_access(callback.from_user.id):
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    today = date.today()
    sales_dates = storage.get_sales_dates()

    await callback.message.edit_text(
        "🗓 Календарь продаж",
        reply_markup=create_sales_calendar(today.year, today.month, sales_dates)
    )
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("sales_cal_nav:"))
async def sales_calendar_nav(callback: CallbackQuery):
    active_users.add(callback.from_user.id)
    if not has_management_access(callback.from_user.id):
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    _, y, m = callback.data.split(":")
    year = int(y)
    month = int(m)
    sales_dates = storage.get_sales_dates()

    await callback.message.edit_text(
        "🗓 Календарь продаж",
        reply_markup=create_sales_calendar(year, month, sales_dates)
    )
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("sales_day:"))
async def sales_day_detail(callback: CallbackQuery):
    active_users.add(callback.from_user.id)
    if not has_management_access(callback.from_user.id):
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    selected_date = callback.data.split(":", 1)[1]
    await callback.message.answer(build_day_summary(selected_date))
    await callback.answer()


@router.callback_query(lambda c: c.data == "management:stats_days")
async def stats_by_days(callback: CallbackQuery):
    active_users.add(callback.from_user.id)
    if not has_management_access(callback.from_user.id):
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    stats = defaultdict(lambda: defaultdict(int))

    for b in storage.bookings:
        stats[b["selected_date"]][b["location"]] += 1

    if not stats:
        await callback.message.answer("Нет данных")
        await callback.answer()
        return

    text = "📅 Статистика по дням\n\n"
    for d in sorted(stats):
        text += f"📅 {d}\n"
        for loc, count in sorted(stats[d].items()):
            text += f"{loc} — {count}\n"
        text += "\n"

    await callback.message.answer(text[:4000])
    await callback.answer()


@router.callback_query(lambda c: c.data == "management:stats_sellers")
async def stats_sellers(callback: CallbackQuery):
    active_users.add(callback.from_user.id)
    if not has_management_access(callback.from_user.id):
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    stats = defaultdict(int)
    for b in storage.bookings:
        stats[b["source"]] += 1

    if not stats:
        await callback.message.answer("Нет данных")
        await callback.answer()
        return

    text = "💼 Статистика по продавцам\n\n"
    for seller, count in sorted(stats.items()):
        text += f"{seller} — {count}\n"

    await callback.message.answer(text)
    await callback.answer()


@router.callback_query(lambda c: c.data == "management:salary")
async def salary(callback: CallbackQuery):
    active_users.add(callback.from_user.id)
    if not has_management_access(callback.from_user.id):
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    stats = defaultdict(int)
    for b in storage.bookings:
        stats[b["source"]] += 1

    if not stats:
        await callback.message.answer("Нет данных")
        await callback.answer()
        return

    text = "💰 Зарплаты\n\n"
    for seller, count in sorted(stats.items()):
        price = SELLERS.get(seller, {}).get("salary_per_sale", 0)
        text += f"{seller}\nПродано: {count}\nЗарплата: {count * price}\n\n"

    await callback.message.answer(text)
    await callback.answer()


@router.callback_query(lambda c: c.data == "management:excel")
async def export_excel(callback: CallbackQuery):
    active_users.add(callback.from_user.id)
    if not has_management_access(callback.from_user.id):
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    if not storage.bookings:
        await callback.message.answer("Нет данных для Excel")
        await callback.answer()
        return

    filename = build_passengers_excel(storage.bookings, "report.xlsx")
    await callback.message.answer_document(FSInputFile(filename))
    await callback.answer()


@router.callback_query(lambda c: c.data == "management:staff")
async def staff_menu(callback: CallbackQuery):
    active_users.add(callback.from_user.id)
    if not has_management_access(callback.from_user.id):
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Обзорная", callback_data="staff:Обзорная")],
        [InlineKeyboardButton(text="Медовые Водопады", callback_data="staff:Медовые Водопады")],
        [InlineKeyboardButton(text="Пятигорск", callback_data="staff:Пятигорск")],
        [InlineKeyboardButton(text="Ессентуки-Железноводск", callback_data="staff:Ессентуки-Железноводск")],
        [InlineKeyboardButton(text="Суворовские", callback_data="staff:Суворовские")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data="management_menu")],
    ])

    await callback.message.answer("Выберите направление:", reply_markup=kb)
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("staff:"))
async def staff_role(callback: CallbackQuery, state: FSMContext):
    active_users.add(callback.from_user.id)
    location = callback.data.split(":", 1)[1]
    safe_user_data(callback.from_user.id)["staff_location"] = location

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Водитель", callback_data="role:driver")],
        [InlineKeyboardButton(text="Экскурсовод", callback_data="role:guide")],
        [InlineKeyboardButton(text="Водитель большого автобуса", callback_data="role:big_driver")],
        [InlineKeyboardButton(text="Экскурсовод большого автобуса", callback_data="role:big_guide")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data="management:staff")],
    ])

    await callback.message.answer(f"{location}\nКого назначить?", reply_markup=kb)
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("role:"))
async def role_select(callback: CallbackQuery, state: FSMContext):
    active_users.add(callback.from_user.id)
    role = callback.data.split(":", 1)[1]
    safe_user_data(callback.from_user.id)["staff_role"] = role

    if role in ("driver", "big_driver"):
        prefix = "pick_driver" if role == "driver" else "pick_big_driver"
        await callback.message.answer(
            "Выберите водителя:",
            reply_markup=create_driver_select_keyboard(prefix)
        )
    else:
        prefix = "pick_guide" if role == "guide" else "pick_big_guide"
        await callback.message.answer(
            "Выберите экскурсовода:",
            reply_markup=create_guide_select_keyboard(prefix)
        )

    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("pick_driver:"))
async def pick_driver(callback: CallbackQuery):
    active_users.add(callback.from_user.id)
    name = callback.data.split(":", 1)[1]
    data = user_data.get(callback.from_user.id)

    if not data or "staff_location" not in data:
        await callback.message.answer("⚠️ Данные потеряны. Начните заново.")
        await edit_to_main_menu(callback.message, callback.from_user.id)
        await callback.answer()
        return

    location = data["staff_location"]
    storage.drivers[location] = name
    storage.save_state(STATE_FILE)

    await callback.message.answer(f"✅ Водитель назначен\n\n{location}: {name}")
    await edit_to_main_menu(callback.message, callback.from_user.id)
    await refresh_all_menus(skip_user_id=callback.from_user.id)

    user_data.pop(callback.from_user.id, None)
    await callback.answer("Водитель назначен")


@router.callback_query(lambda c: c.data.startswith("pick_guide:"))
async def pick_guide(callback: CallbackQuery):
    active_users.add(callback.from_user.id)
    name = callback.data.split(":", 1)[1]
    data = user_data.get(callback.from_user.id)

    if not data or "staff_location" not in data:
        await callback.message.answer("⚠️ Данные потеряны. Начните заново.")
        await edit_to_main_menu(callback.message, callback.from_user.id)
        await callback.answer()
        return

    location = data["staff_location"]
    storage.guides[location] = name
    storage.save_state(STATE_FILE)

    await callback.message.answer(f"✅ Экскурсовод назначен\n\n{location}: {name}")
    await edit_to_main_menu(callback.message, callback.from_user.id)
    await refresh_all_menus(skip_user_id=callback.from_user.id)

    user_data.pop(callback.from_user.id, None)
    await callback.answer("Экскурсовод назначен")


@router.callback_query(lambda c: c.data.startswith("pick_big_driver:"))
async def pick_big_driver(callback: CallbackQuery):
    active_users.add(callback.from_user.id)
    name = callback.data.split(":", 1)[1]
    data = user_data.get(callback.from_user.id)

    if not data or "staff_location" not in data:
        await callback.message.answer("⚠️ Данные потеряны. Начните заново.")
        await edit_to_main_menu(callback.message, callback.from_user.id)
        await callback.answer()
        return

    location = data["staff_location"]
    storage.big_bus_drivers[location] = name
    storage.save_state(STATE_FILE)

    await callback.message.answer(f"✅ Водитель большого автобуса назначен\n\n{location}: {name}")
    await edit_to_main_menu(callback.message, callback.from_user.id)
    await refresh_all_menus(skip_user_id=callback.from_user.id)

    user_data.pop(callback.from_user.id, None)
    await callback.answer("Водитель большого автобуса назначен")


@router.callback_query(lambda c: c.data.startswith("pick_big_guide:"))
async def pick_big_guide(callback: CallbackQuery):
    active_users.add(callback.from_user.id)
    name = callback.data.split(":", 1)[1]
    data = user_data.get(callback.from_user.id)

    if not data or "staff_location" not in data:
        await callback.message.answer("⚠️ Данные потеряны. Начните заново.")
        await edit_to_main_menu(callback.message, callback.from_user.id)
        await callback.answer()
        return

    location = data["staff_location"]
    storage.big_bus_guides[location] = name
    storage.save_state(STATE_FILE)

    await callback.message.answer(f"✅ Экскурсовод большого автобуса назначен\n\n{location}: {name}")
    await edit_to_main_menu(callback.message, callback.from_user.id)
    await refresh_all_menus(skip_user_id=callback.from_user.id)

    user_data.pop(callback.from_user.id, None)
    await callback.answer("Экскурсовод большого автобуса назначен")


@router.callback_query(lambda c: c.data == "management:reset_staff")
async def reset_staff(callback: CallbackQuery):
    active_users.add(callback.from_user.id)
    if not has_management_access(callback.from_user.id):
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    storage.drivers = {
        "Обзорная": None,
        "Медовые Водопады": None,
        "Пятигорск": None,
        "Ессентуки-Железноводск": None,
        "Суворовские": None,
    }
    storage.guides = {
        "Обзорная": None,
        "Медовые Водопады": None,
        "Пятигорск": None,
        "Ессентуки-Железноводск": None,
        "Суворовские": None,
    }
    storage.big_bus_drivers = {
        "Обзорная": None,
        "Медовые Водопады": None,
        "Пятигорск": None,
        "Ессентуки-Железноводск": None,
        "Суворовские": None,
    }
    storage.big_bus_guides = {
        "Обзорная": None,
        "Медовые Водопады": None,
        "Пятигорск": None,
        "Ессентуки-Железноводск": None,
        "Суворовские": None,
    }
    storage.save_state(STATE_FILE)

    await callback.message.answer("🧹 Экипаж очищен")
    await edit_to_main_menu(callback.message, callback.from_user.id)
    await refresh_all_menus(skip_user_id=callback.from_user.id)
    await callback.answer()


@router.callback_query(lambda c: c.data == "back_to_main")
async def back_to_main(callback: CallbackQuery):
    active_users.add(callback.from_user.id)
    await edit_to_main_menu(callback.message, callback.from_user.id)
    await callback.answer()


@router.callback_query(lambda c: c.data == "ignore")
async def ignore(callback: CallbackQuery):
    active_users.add(callback.from_user.id)
    await callback.answer()
