import logging
import os
import tempfile
from datetime import date, timedelta, datetime
from collections import defaultdict, deque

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
from config import BOOKINGS_FILE, STATE_FILE, BOT_VISITORS_FILE, ALLOWED_USERS_FILE, INVITES_FILE, ADMINS_FILE, OPEN_MANAGEMENT_FOR_ALL, ADMINS, SELLERS, LOCATIONS
from states import BookingForm, EditForm
from keyboards import (
    create_main_menu,
    create_location_keyboard,
    create_management_menu,
    create_calendar,
    create_sales_calendar,
    create_export_calendar,
    create_quick_add_keyboard,
    create_driver_select_keyboard,
    create_guide_select_keyboard,
)

router = Router()

ROLE_STORAGE_MAP = {
    "pick_driver":     ("drivers",         "Водитель"),
    "pick_guide":      ("guides",          "Экскурсовод"),
    "pick_big_driver": ("big_bus_drivers", "Водитель BIG-автобуса"),
    "pick_big_guide":  ("big_bus_guides",  "Экскурсовод BIG-автобуса"),
}

user_data = {}
_active_users_deque: deque = deque(maxlen=200)
active_users: set = set()
main_menu_messages: dict = {}
bot_instance = None


def track_user(user_id: int) -> None:
    """Добавляет пользователя в active_users, вытесняя старых при превышении 200."""
    global active_users
    if user_id not in active_users:
        if len(_active_users_deque) == _active_users_deque.maxlen:
            oldest = _active_users_deque[0]
            active_users.discard(oldest)
            main_menu_messages.pop(oldest, None)
        _active_users_deque.append(user_id)
    active_users |= {user_id}

MAIN_MENU_TEXT = "🏠 Главное меню"
START_BUYER_TEXT = (
    "Добро пожаловать!\n\n"
    "На главном экране показана обзорная таблица по экскурсиям на текущий день:\n"
    "— Обзорная, Медовые Водопады, Пятигорск, Ессентуки-Железноводск и Суворовские — это направления.\n"
    "— 👥 показывает количество пассажиров.\n"
    "— 🔴 значит пассажиров меньше 8, 🟢 значит 8 и больше.\n"
    "— 🚗 показывает назначенного водителя.\n"
    "— 🎤 показывает назначенного экскурсовода.\n"
    "— 🚐 или 🚌 показывает тип транспорта по количеству пассажиров.\n\n"
    "Информация обрабатывается быстро и отображается почти в режиме реального времени."
)


def build_bot_visitors_report() -> str:
    visitors = storage.bot_visitors
    if not visitors:
        return "👥 Новых посетителей пока нет"

    today = date.today()
    week_ago = today - timedelta(days=7)

    today_count = 0
    week_count = 0
    prepared = []

    for visitor in visitors:
        first_seen_raw = visitor.get("first_seen") or visitor.get("last_seen")
        parsed_dt = None
        if first_seen_raw:
            try:
                parsed_dt = datetime.fromisoformat(first_seen_raw)
            except ValueError:
                parsed_dt = None

        if parsed_dt is not None:
            first_date = parsed_dt.date()
            if first_date == today:
                today_count += 1
            if first_date >= week_ago:
                week_count += 1

        prepared.append((parsed_dt, visitor))

    prepared.sort(key=lambda item: item[0] or datetime.min, reverse=True)

    lines = [
        "👥 Отчёт по новым посетителям бота",
        "",
        f"Всего пользователей: {len(visitors)}",
        f"Новых сегодня: {today_count}",
        f"Новых за 7 дней: {week_count}",
        "",
        "Последние посетители:",
    ]

    for parsed_dt, visitor in prepared[:10]:
        shown_time = parsed_dt.strftime("%d.%m.%Y %H:%M") if parsed_dt else "без даты"
        name = visitor.get("full_name") or "Без имени"
        username = f"@{visitor['username']}" if visitor.get("username") else "без username"
        user_id = visitor.get("user_id", "—")
        lines.append(f"• {shown_time} | {name} | {username} | ID: {user_id}")

    return "\n".join(lines)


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
    return user_id in ADMINS or storage.is_admin(user_id)


def get_main_menu(user_id: int = 0):
    counts = storage.recalc_counts()
    return create_main_menu(
        storage.drivers,
        storage.guides,
        storage.big_bus_drivers,
        storage.big_bus_guides,
        counts,
        is_allowed=storage.is_allowed(user_id),
    )


def register_main_menu_message(user_id: int, message_id: int):
    main_menu_messages[user_id] = message_id


def build_passengers_excel(bookings, filename="report.xlsx"):
    wb = Workbook()
    wb.remove(wb.active)

    # Группируем по (дата, направление)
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
    big_fill = PatternFill(fill_type="solid", fgColor="7030A0")
    white_font = Font(color="FFFFFF", bold=True)
    bold_font = Font(bold=True)
    center = Alignment(horizontal="center", vertical="center")
    left = Alignment(horizontal="left", vertical="center")
    thin = Side(style="thin", color="000000")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    def write_sheet(ws, rows, trip_date, location, is_big=False):
        label = f"{'BIG ' if is_big else ''}{location} {trip_date}".strip()
        ws.merge_cells("A1:E1")
        ws["A1"] = label
        ws["A1"].font = white_font
        ws["A1"].fill = big_fill if is_big else title_fill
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

    for (trip_date, location), rows in grouped.items():
        total = len(rows)

        if total <= 20:
            # Один лист — обычный автобус
            sheet_name = f"{location[:20]} {trip_date}"[:31]
            ws = wb.create_sheet(sheet_name)
            write_sheet(ws, rows, trip_date, location, is_big=False)
        else:
            # Два листа — малый и BIG автобус
            small_rows = rows[:20]
            big_rows = rows[20:]

            sheet_name_small = f"{location[:17]} {trip_date}"[:31]
            ws_small = wb.create_sheet(sheet_name_small)
            write_sheet(ws_small, small_rows, trip_date, location, is_big=False)

            sheet_name_big = f"BIG {location[:13]} {trip_date}"[:31]
            ws_big = wb.create_sheet(sheet_name_big)
            write_sheet(ws_big, big_rows, trip_date, location, is_big=True)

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


async def send_main_menu(message: Message, user_id: int):
    sent = await message.answer(MAIN_MENU_TEXT, reply_markup=get_main_menu(user_id))
    register_main_menu_message(user_id, sent.message_id)
    return sent


async def edit_to_main_menu(message: Message, user_id: int):
    try:
        await message.edit_text(MAIN_MENU_TEXT, reply_markup=get_main_menu(user_id))
        register_main_menu_message(user_id, message.message_id)
    except Exception:
        sent = await message.answer(MAIN_MENU_TEXT, reply_markup=get_main_menu(user_id))
        register_main_menu_message(user_id, sent.message_id)


async def update_or_send_main_menu(user_id: int):
    if bot_instance is None:
        return

    markup = get_main_menu(user_id)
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


async def notify_admins(text: str) -> None:
    """Отправляет уведомление всем руководителям (статическим и динамическим)."""
    if bot_instance is None:
        return

    recipients = set(ADMINS) | {u["user_id"] for u in storage.admins}

    for uid in recipients:
        try:
            await bot_instance.send_message(uid, text)
        except Exception as e:
            logging.warning(f"Не удалось отправить уведомление {uid}: {e}")



@router.message(CommandStart())
async def show_start(message: Message):
    track_user(message.from_user.id)
    _, visitors_changed = storage.register_bot_visitor(
        user_id=message.from_user.id,
        username=message.from_user.username,
        full_name=message.from_user.full_name,
    )
    if visitors_changed:
        await storage.save_bot_visitors_async(BOT_VISITORS_FILE)

    # Обработка токена приглашения: /start inv_TOKEN
    parts = (message.text or "").split()
    if len(parts) == 2 and parts[1].startswith("inv_"):
        token = parts[1][4:]
        ok = storage.consume_invite(
            token=token,
            user_id=message.from_user.id,
            username=message.from_user.username,
            full_name=message.from_user.full_name,
        )
        if ok:
            await storage.save_allowed_users_async(ALLOWED_USERS_FILE)
            await storage.save_invites_async(INVITES_FILE)
            await message.answer("✅ Доступ получен. Теперь вы можете добавлять записи.")
        else:
            await message.answer("❌ Ссылка недействительна или уже использована.")

    # Обработка токена руководителя: /start adm_TOKEN
    if len(parts) == 2 and parts[1].startswith("adm_"):
        token = parts[1][4:]
        ok = storage.consume_admin_invite(
            token=token,
            user_id=message.from_user.id,
            username=message.from_user.username,
            full_name=message.from_user.full_name,
        )
        if ok:
            await storage.save_admins_async(ADMINS_FILE)
            await storage.save_invites_async(INVITES_FILE)
            await message.answer("✅ Вы добавлены в список руководителей.")
        else:
            await message.answer("❌ Ссылка недействительна или уже использована.")

    await message.answer(START_BUYER_TEXT)
    await send_main_menu(message, message.from_user.id)


@router.message(Command("menu"))
async def show_main_menu(message: Message):
    track_user(message.from_user.id)
    await send_main_menu(message, message.from_user.id)


@router.message(Command("id"))
async def show_id(message: Message):
    await message.answer(f"Ваш Telegram ID: {message.from_user.id}")


@router.message(Command("whoami"))
async def whoami(message: Message):
    uid = message.from_user.id
    access = "✅ есть" if storage.is_allowed(uid) else "🔒 нет"
    management = "✅ да" if has_management_access(uid) else "нет"
    await message.answer(
        f"👤 Ваш статус\n\n"
        f"ID: {uid}\n"
        f"Доступ к записям: {access}\n"
        f"Руководство: {management}"
    )


@router.message(Command("today"))
async def today_summary(message: Message):
    """Быстрая сводка дня для руководства."""
    if not has_management_access(message.from_user.id):
        await message.answer("⛔ Нет доступа")
        return

    today_iso = date.today().isoformat()
    counts = storage.recalc_counts()

    lines = [f"📊 Сводка на {today_iso}\n"]

    for loc in LOCATIONS:
        count = counts.get(loc, 0)
        driver = storage.drivers.get(loc) or "—"
        guide = storage.guides.get(loc) or "—"
        icon = "🚌" if count >= 20 else "🚐"
        badge = "🟢" if count >= 8 else "🔴"
        lines.append(
            f"{icon} {loc}\n"
            f"   👥 {badge} {count} чел. | 🚗 {driver} | 🎤 {guide}"
        )

    total = sum(counts.values())
    lines.append(f"\nИтого: {total} пассажиров")

    await message.answer("\n".join(lines))


@router.message(Command("cancel"))
async def cancel_fsm(message: Message, state: FSMContext):
    current = await state.get_state()
    if current is None:
        await message.answer("Нет активного действия для отмены.")
        return
    await state.clear()
    user_data.pop(message.from_user.id, None)
    await message.answer("❌ Отменено.")
    await send_main_menu(message, message.from_user.id)


@router.message(Command("bot_visitors"))
async def show_bot_visitors(message: Message):
    await message.answer(build_bot_visitors_report())


@router.callback_query(lambda c: c.data == "new_booking")

async def start_new_booking(callback: CallbackQuery):
    track_user(callback.from_user.id)
    if not storage.is_allowed(callback.from_user.id):
        await callback.answer("🔒 Нужно приглашение для доступа.", show_alert=True)
        return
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
    track_user(callback.from_user.id)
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
    track_user(callback.from_user.id)
    today = date.today()
    max_date = today + timedelta(days=65)

    await callback.message.edit_text(
        "📅 Выберите дату:",
        reply_markup=create_calendar(today.year, today.month, today, max_date, today.isoformat())
    )
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("date:"))
async def select_date(callback: CallbackQuery):
    track_user(callback.from_user.id)
    selected_date = callback.data.split(":", 1)[1]
    safe_user_data(callback.from_user.id)["selected_date"] = selected_date

    await callback.message.edit_text(
        f"📅 Дата выбрана: {selected_date}\n\nВыберите направление:",
        reply_markup=create_location_keyboard()
    )
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("location:"))
async def select_location(callback: CallbackQuery, state: FSMContext):
    track_user(callback.from_user.id)
    location = callback.data.split(":", 1)[1]
    safe_user_data(callback.from_user.id)["location"] = location
    await state.update_data(location=location)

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
    track_user(callback.from_user.id)
    parts = callback.data.split(":")
    location = parts[1]
    count = int(parts[2]) if len(parts) > 2 else 1
    data = safe_user_data(callback.from_user.id)

    required = ["selected_date", "location"]
    if not all(k in data for k in required):
        await callback.message.answer("⚠️ Данные потеряны. Начните запись заново.")
        await edit_to_main_menu(callback.message, callback.from_user.id)
        await callback.answer()
        return

    now_ts = datetime.now()
    for i in range(count):
        booking = {
            "timestamp": (now_ts + timedelta(microseconds=i)).isoformat(),
            "source": "Без продавца",
            "selected_date": data["selected_date"],
            "location": location,
            "fio": f"{count} человек" if count > 1 else "1 человек",
            "birth_date": "-",
            "doc_number": "-",
        }
        storage.bookings.append(booking)
    await storage.save_bookings_async(BOOKINGS_FILE)

    await notify_admins(
        f"📋 Новая запись\n\n"
        f"Направление: {location}\n"
        f"Дата: {data['selected_date']}\n"
        f"Пассажир: {count} чел. (быстрое добавление)"
    )

    await callback.answer("✅ Добавлено")
    await callback.message.answer(
        f"✅ Запись создана\n\n"
        f"📍 Направление: {location}\n"
        f"📅 Дата: {data['selected_date']}\n"
        f"👥 Добавлено: {count} чел."
    )
    await edit_to_main_menu(callback.message, callback.from_user.id)
    await refresh_all_menus(skip_user_id=callback.from_user.id)

    user_data.pop(callback.from_user.id, None)


@router.callback_query(lambda c: c.data.startswith("full_add:"))
async def full_add_booking(callback: CallbackQuery, state: FSMContext):
    track_user(callback.from_user.id)
    if not storage.is_allowed(callback.from_user.id):
        await callback.answer("🔒 Нужно приглашение для доступа.", show_alert=True)
        return

    location = callback.data.split(":", 1)[1]
    await state.update_data(
        selected_date=safe_user_data(callback.from_user.id).get("selected_date"),
        location=location,
    )
    await callback.message.answer("👤 Введите ФИО туриста")
    await state.set_state(BookingForm.fio)
    await callback.answer()


@router.message(BookingForm.fio)
async def process_fio(message: Message, state: FSMContext):
    fio = (message.text or "").strip()

    if len(fio) < 5:
        await message.answer("Введите ФИО корректно")
        return

    safe_user_data(message.from_user.id)["fio"] = fio
    await state.update_data(fio=fio)

    await message.answer("📅 Дата рождения (ДД.ММ.ГГГГ)")
    await state.set_state(BookingForm.birth_date)


@router.message(BookingForm.birth_date)
async def process_birth(message: Message, state: FSMContext):
    birth = (message.text or "").strip()

    if not valid_birth_date(birth):
        await message.answer("❌ Неверный формат даты. Введите так: ДД.ММ.ГГГГ")
        return

    safe_user_data(message.from_user.id)["birth_date"] = birth
    await state.update_data(birth_date=birth)

    await message.answer("📄 Номер документа")
    await state.set_state(BookingForm.doc_number)


@router.message(BookingForm.doc_number)
async def process_doc(message: Message, state: FSMContext):
    track_user(message.from_user.id)
    doc_number = (message.text or "").strip()

    if len(doc_number) < 3:
        await message.answer("Введите номер документа корректно")
        return

    data = {**(user_data.get(message.from_user.id) or {}), **(await state.get_data())}
    required = ["selected_date", "location", "fio", "birth_date"]

    if not all(k in data for k in required):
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
    await storage.save_bookings_async(BOOKINGS_FILE)

    await notify_admins(
        f"📋 Новая запись\n\n"
        f"Направление: {data['location']}\n"
        f"Дата: {data['selected_date']}\n"
        f"Пассажир: {data['fio']}"
    )

    await message.answer(
        f"✅ Запись создана\n\n"
        f"📍 Направление: {data['location']}\n"
        f"📅 Дата: {data['selected_date']}\n"
        f"👤 ФИО: {data['fio']}\n"
        f"🎂 Дата рождения: {data['birth_date']}\n"
        f"📄 Документ: {doc_number}"
    )
    await send_main_menu(message, message.from_user.id)
    await refresh_all_menus(skip_user_id=message.from_user.id)

    user_data.pop(message.from_user.id, None)
    await state.clear()


@router.callback_query(lambda c: c.data == "cancel_record")
async def cancel_record(callback: CallbackQuery):
    track_user(callback.from_user.id)
    if not storage.is_allowed(callback.from_user.id):
        await callback.answer("🔒 Нужно приглашение для доступа.", show_alert=True)
        return

    today_iso = date.today().isoformat()

    # Показываем только записи на сегодня — не более 30 штук
    today_bookings = [
        b for b in storage.bookings
        if b.get("selected_date") == today_iso
    ][-30:]

    if not today_bookings:
        await callback.message.answer("Нет записей на сегодня.")
        await callback.answer()
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[])

    for b in today_bookings:
        kb.inline_keyboard.append([
            InlineKeyboardButton(
                text=f"{b['fio']} | {b['location']}",
                callback_data=f"cancel_ask:{b['timestamp']}"
            ),
            InlineKeyboardButton(
                text="✏️",
                callback_data=f"edit_booking:{b['timestamp']}"
            ),
        ])

    kb.inline_keyboard.append([
        InlineKeyboardButton(text="⬅ Назад", callback_data="back_to_main")
    ])

    await callback.message.answer("Выберите запись для отмены:", reply_markup=kb)
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("cancel_ask:"))
async def cancel_ask(callback: CallbackQuery):
    """Шаг 1 — показать подтверждение."""
    track_user(callback.from_user.id)
    ts = callback.data.split(":", 1)[1]
    if not ts:
        await callback.answer("Некорректные данные", show_alert=True)
        return

    booking = next((b for b in storage.bookings if b["timestamp"] == ts), None)
    if not booking:
        await callback.answer("Запись не найдена", show_alert=True)
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Да, удалить", callback_data=f"cancel:{ts}"),
            InlineKeyboardButton(text="◀ Нет", callback_data="back_to_main"),
        ]
    ])

    await callback.message.answer(
        f"⚠️ Удалить запись?\n\n"
        f"ФИО: {booking.get('fio', '—')}\n"
        f"Направление: {booking.get('location', '—')}\n"
        f"Дата: {booking.get('selected_date', '—')}",
        reply_markup=kb
    )
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("cancel:"))
async def cancel_confirm(callback: CallbackQuery):
    """Шаг 2 — подтверждение получено, удаляем."""
    track_user(callback.from_user.id)
    ts = callback.data.split(":", 1)[1]
    if not ts:
        await callback.answer("Некорректные данные", show_alert=True)
        return
    before = len(storage.bookings)

    storage.bookings = [b for b in storage.bookings if b["timestamp"] != ts]

    if len(storage.bookings) == before:
        await callback.message.answer("Запись не найдена")
        await callback.answer()
        return

    await storage.save_bookings_async(BOOKINGS_FILE)

    await callback.message.answer("❌ Запись отменена")
    await edit_to_main_menu(callback.message, callback.from_user.id)
    await refresh_all_menus(skip_user_id=callback.from_user.id)
    await callback.answer()


@router.callback_query(lambda c: c.data == "management_menu")
async def management_menu(callback: CallbackQuery):
    track_user(callback.from_user.id)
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
    track_user(callback.from_user.id)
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
    track_user(callback.from_user.id)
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
    track_user(callback.from_user.id)
    if not has_management_access(callback.from_user.id):
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    selected_date = callback.data.split(":", 1)[1]
    await callback.message.answer(build_day_summary(selected_date))
    await callback.answer()


@router.callback_query(lambda c: c.data == "management:stats_days")
async def stats_by_days(callback: CallbackQuery):
    track_user(callback.from_user.id)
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
    track_user(callback.from_user.id)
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
    track_user(callback.from_user.id)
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
    track_user(callback.from_user.id)
    if not has_management_access(callback.from_user.id):
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    if not storage.bookings:
        await callback.message.answer("Нет данных для Excel")
        await callback.answer()
        return

    today = date.today()
    sales_dates = storage.get_sales_dates()

    await callback.message.answer(
        "📅 Выберите день для выгрузки:",
        reply_markup=create_export_calendar(today.year, today.month, sales_dates)
    )
    await callback.answer()


@router.callback_query(lambda c: c.data == "management:staff")
async def staff_menu(callback: CallbackQuery):
    track_user(callback.from_user.id)
    if not has_management_access(callback.from_user.id):
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[
        *[[InlineKeyboardButton(text=loc, callback_data=f"staff:{loc}")] for loc in LOCATIONS],
        [InlineKeyboardButton(text="⬅ Назад", callback_data="management_menu")],
    ])

    await callback.message.answer("Выберите направление:", reply_markup=kb)
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("staff:"))
async def staff_role(callback: CallbackQuery, state: FSMContext):
    track_user(callback.from_user.id)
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
    track_user(callback.from_user.id)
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


@router.callback_query(lambda c: any(
    c.data.startswith(f"{p}:") for p in ROLE_STORAGE_MAP
))
async def pick_crew_member(callback: CallbackQuery):
    track_user(callback.from_user.id)
    prefix, name = callback.data.split(":", 1)
    attr_name, label = ROLE_STORAGE_MAP[prefix]
    data = user_data.get(callback.from_user.id)
    if not data or "staff_location" not in data:
        await callback.message.answer("⚠️ Данные потеряны. Начните заново.")
        await edit_to_main_menu(callback.message, callback.from_user.id)
        await callback.answer()
        return
    location = data["staff_location"]
    getattr(storage, attr_name)[location] = name
    await storage.save_state_async(STATE_FILE)
    await callback.message.answer(f"✅ {label} назначен\n\n{location}: {name}")
    await edit_to_main_menu(callback.message, callback.from_user.id)
    await refresh_all_menus(skip_user_id=callback.from_user.id)
    user_data.pop(callback.from_user.id, None)
    await callback.answer(f"{label} назначен")


@router.callback_query(lambda c: c.data == "management:reset_staff")
async def reset_staff(callback: CallbackQuery):
    track_user(callback.from_user.id)
    if not has_management_access(callback.from_user.id):
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    storage.drivers = {loc: None for loc in LOCATIONS}
    storage.guides = {loc: None for loc in LOCATIONS}
    storage.big_bus_drivers = {loc: None for loc in LOCATIONS}
    storage.big_bus_guides = {loc: None for loc in LOCATIONS}
    await storage.save_state_async(STATE_FILE)

    await callback.message.answer("🧹 Экипаж очищен")
    await edit_to_main_menu(callback.message, callback.from_user.id)
    await refresh_all_menus(skip_user_id=callback.from_user.id)
    await callback.answer()


@router.callback_query(lambda c: c.data == "refresh_main_menu")
async def refresh_main_menu(callback: CallbackQuery):
    track_user(callback.from_user.id)
    await edit_to_main_menu(callback.message, callback.from_user.id)
    await callback.answer("Экран обновлён")


@router.callback_query(lambda c: c.data == "back_to_main")
async def back_to_main(callback: CallbackQuery):
    track_user(callback.from_user.id)
    await edit_to_main_menu(callback.message, callback.from_user.id)
    await callback.answer()


@router.callback_query(lambda c: c.data == "invite_required")
async def invite_required(callback: CallbackQuery):
    await callback.answer(
        "Попросите руководителя отправить вам ссылку-приглашение.",
        show_alert=True,
    )


@router.callback_query(lambda c: c.data == "management:invite")
async def management_invite(callback: CallbackQuery):
    if not has_management_access(callback.from_user.id):
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    token = storage.create_invite(issued_by=callback.from_user.id)
    await storage.save_invites_async(INVITES_FILE)

    bot_info = await callback.bot.get_me()
    link = f"https://t.me/{bot_info.username}?start=inv_{token}"

    await callback.message.answer(
        f"🔗 Ссылка-приглашение (одноразовая):\n\n{link}\n\n"
        "Перешлите её сотруднику. После использования ссылка сгорит."
    )
    await callback.answer()


@router.callback_query(lambda c: c.data == "management:staff_list")
async def staff_list(callback: CallbackQuery):
    if not has_management_access(callback.from_user.id):
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    users = storage.allowed_users
    if not users:
        await callback.message.answer("👥 Нет приглашённых сотрудников.")
        await callback.answer()
        return

    # Считаем записи по user_id — source хранит username или full_name,
    # поэтому считаем по всем бронированиям без привязки к конкретному
    # пользователю (пока source = "Без продавца").
    # Показываем общее число записей за сегодня по каждому направлению отдельно.
    today_iso = date.today().isoformat()
    today_count = sum(
        1 for b in storage.bookings
        if b.get("selected_date") == today_iso
    )
    total_count = len(storage.bookings)

    lines = [
        "👥 Приглашённые сотрудники\n",
        f"Всего записей: {total_count}",
        f"Записей сегодня: {today_count}\n",
    ]

    kb = InlineKeyboardMarkup(inline_keyboard=[])
    for u in users:
        name = u.get("full_name") or u.get("username") or f"ID {u['user_id']}"
        invited_at = u.get("invited_at", "")[:10]
        kb.inline_keyboard.append([
            InlineKeyboardButton(
                text=f"{name} | с {invited_at}",
                callback_data="ignore"
            ),
            InlineKeyboardButton(
                text="❌",
                callback_data=f"revoke:{u['user_id']}"
            ),
        ])

    kb.inline_keyboard.append([
        InlineKeyboardButton(text="⬅ Назад", callback_data="management_menu")
    ])

    await callback.message.answer("\n".join(lines), reply_markup=kb)
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("revoke:"))
async def revoke_access(callback: CallbackQuery):
    if not has_management_access(callback.from_user.id):
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    raw = callback.data.split(":", 1)[1]
    try:
        user_id = int(raw)
    except ValueError:
        await callback.answer("Некорректный ID пользователя", show_alert=True)
        return
    removed = storage.remove_allowed_user(user_id)

    if removed:
        await storage.save_allowed_users_async(ALLOWED_USERS_FILE)
        await callback.answer("✅ Доступ отозван", show_alert=True)
    else:
        await callback.answer("Пользователь не найден", show_alert=True)

    # Обновить список после отзыва
    users = storage.allowed_users
    if not users:
        await callback.message.edit_text("👥 Нет приглашённых сотрудников.")
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[])
    for u in users:
        name = u.get("full_name") or u.get("username") or f"ID {u['user_id']}"
        invited_at = u.get("invited_at", "")[:10]
        kb.inline_keyboard.append([
            InlineKeyboardButton(
                text=f"{name} | {invited_at}",
                callback_data="ignore"
            ),
            InlineKeyboardButton(
                text="❌",
                callback_data=f"revoke:{u['user_id']}"
            ),
        ])

    kb.inline_keyboard.append([
        InlineKeyboardButton(text="⬅ Назад", callback_data="management_menu")
    ])

    await callback.message.edit_reply_markup(reply_markup=kb)


@router.callback_query(lambda c: c.data == "management:invite_admin")
async def management_invite_admin(callback: CallbackQuery):
    # Только статические администраторы из ADMINS в config.py
    if callback.from_user.id not in ADMINS:
        await callback.answer(
            "⛔ Только главный администратор может приглашать руководителей",
            show_alert=True
        )
        return

    token = storage.create_admin_invite(issued_by=callback.from_user.id)
    await storage.save_invites_async(INVITES_FILE)

    bot_info = await callback.bot.get_me()
    link = f"https://t.me/{bot_info.username}?start=adm_{token}"

    await callback.message.answer(
        f"👔 Ссылка для руководителя (одноразовая):\n\n{link}\n\n"
        "После перехода пользователь получит доступ к панели руководства. "
        "Ссылка сгорит после использования."
    )
    await callback.answer()


@router.callback_query(lambda c: c.data == "management:admin_list")
async def admin_list(callback: CallbackQuery):
    if callback.from_user.id not in ADMINS:
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    users = storage.admins
    if not users:
        await callback.message.answer("👔 Нет приглашённых руководителей.")
        await callback.answer()
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[])
    for u in users:
        name = u.get("full_name") or u.get("username") or f"ID {u['user_id']}"
        invited_at = u.get("invited_at", "")[:10]
        kb.inline_keyboard.append([
            InlineKeyboardButton(
                text=f"{name} | {invited_at}",
                callback_data="ignore"
            ),
            InlineKeyboardButton(
                text="❌",
                callback_data=f"revoke_admin:{u['user_id']}"
            ),
        ])

    kb.inline_keyboard.append([
        InlineKeyboardButton(text="⬅ Назад", callback_data="management_menu")
    ])

    await callback.message.answer("👔 Руководители:", reply_markup=kb)
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("revoke_admin:"))
async def revoke_admin_access(callback: CallbackQuery):
    if callback.from_user.id not in ADMINS:
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    raw = callback.data.split(":", 1)[1]
    try:
        user_id = int(raw)
    except ValueError:
        await callback.answer("Некорректный ID", show_alert=True)
        return

    removed = storage.remove_admin(user_id)
    if removed:
        await storage.save_admins_async(ADMINS_FILE)
        await callback.answer("✅ Доступ руководителя отозван", show_alert=True)
    else:
        await callback.answer("Пользователь не найден", show_alert=True)

    users = storage.admins
    if not users:
        await callback.message.edit_text("👔 Нет приглашённых руководителей.")
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[])
    for u in users:
        name = u.get("full_name") or u.get("username") or f"ID {u['user_id']}"
        invited_at = u.get("invited_at", "")[:10]
        kb.inline_keyboard.append([
            InlineKeyboardButton(
                text=f"{name} | {invited_at}",
                callback_data="ignore"
            ),
            InlineKeyboardButton(
                text="❌",
                callback_data=f"revoke_admin:{u['user_id']}"
            ),
        ])

    kb.inline_keyboard.append([
        InlineKeyboardButton(text="⬅ Назад", callback_data="management_menu")
    ])
    await callback.message.edit_reply_markup(reply_markup=kb)


@router.callback_query(lambda c: c.data.startswith("export_cal_nav:"))
async def export_calendar_nav(callback: CallbackQuery):
    track_user(callback.from_user.id)
    if not has_management_access(callback.from_user.id):
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    _, y, m = callback.data.split(":")
    sales_dates = storage.get_sales_dates()

    await callback.message.edit_reply_markup(
        reply_markup=create_export_calendar(int(y), int(m), sales_dates)
    )
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("export_day:"))
async def export_day(callback: CallbackQuery):
    track_user(callback.from_user.id)
    if not has_management_access(callback.from_user.id):
        await callback.answer("⛔ Нет доступа", show_alert=True)
        return

    selected = callback.data.split(":", 1)[1]

    if selected == "all":
        bookings_to_export = storage.bookings
        filename = "report_all.xlsx"
    else:
        bookings_to_export = [
            b for b in storage.bookings
            if b.get("selected_date") == selected
        ]
        filename = f"report_{selected}.xlsx"

    if not bookings_to_export:
        await callback.message.answer(f"Нет записей за {selected}")
        await callback.answer()
        return

    tmp = tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False)
    tmp.close()
    try:
        build_passengers_excel(bookings_to_export, tmp.name)
        await callback.message.answer_document(
            FSInputFile(tmp.name, filename=filename)
        )
    finally:
        os.unlink(tmp.name)

    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("edit_booking:"))
async def edit_booking_start(callback: CallbackQuery, state: FSMContext):
    track_user(callback.from_user.id)
    if not storage.is_allowed(callback.from_user.id):
        await callback.answer("🔒 Нужно приглашение для доступа.", show_alert=True)
        return

    ts = callback.data.split(":", 1)[1]
    booking = next((b for b in storage.bookings if b["timestamp"] == ts), None)

    if not booking:
        await callback.answer("Запись не найдена", show_alert=True)
        return

    await state.update_data(edit_ts=ts)

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👤 ФИО", callback_data="edit_field:fio")],
        [InlineKeyboardButton(text="🎂 Дата рождения", callback_data="edit_field:birth_date")],
        [InlineKeyboardButton(text="📄 Номер документа", callback_data="edit_field:doc_number")],
        [InlineKeyboardButton(text="⬅ Назад", callback_data="back_to_main")],
    ])

    await callback.message.answer(
        f"✏️ Редактирование записи\n\n"
        f"ФИО: {booking.get('fio', '—')}\n"
        f"Дата рождения: {booking.get('birth_date', '—')}\n"
        f"Документ: {booking.get('doc_number', '—')}\n\n"
        f"Что изменить?",
        reply_markup=kb
    )
    await callback.answer()


@router.callback_query(lambda c: c.data.startswith("edit_field:"))
async def edit_field_select(callback: CallbackQuery, state: FSMContext):
    track_user(callback.from_user.id)
    field = callback.data.split(":", 1)[1]
    await state.update_data(edit_field=field)

    prompts = {
        "fio": "👤 Введите новое ФИО:",
        "birth_date": "🎂 Введите новую дату рождения (ДД.ММ.ГГГГ):",
        "doc_number": "📄 Введите новый номер документа:",
    }
    states = {
        "fio": EditForm.fio,
        "birth_date": EditForm.birth_date,
        "doc_number": EditForm.doc_number,
    }

    await callback.message.answer(prompts[field])
    await state.set_state(states[field])
    await callback.answer()


@router.message(EditForm.fio)
@router.message(EditForm.birth_date)
@router.message(EditForm.doc_number)
async def edit_field_save(message: Message, state: FSMContext):
    track_user(message.from_user.id)
    new_value = (message.text or "").strip()

    data = await state.get_data()
    ts = data.get("edit_ts")
    field = data.get("edit_field")

    if not ts or not field:
        await message.answer("⚠️ Данные потеряны. Начните заново.")
        await state.clear()
        return

    if field == "birth_date" and not valid_birth_date(new_value):
        await message.answer("❌ Неверный формат даты. Введите так: ДД.ММ.ГГГГ")
        return

    if field == "fio" and len(new_value) < 5:
        await message.answer("❌ ФИО слишком короткое. Введите корректно.")
        return

    if field == "doc_number" and len(new_value) < 3:
        await message.answer("❌ Номер документа слишком короткий.")
        return

    booking = next((b for b in storage.bookings if b["timestamp"] == ts), None)
    if not booking:
        await message.answer("⚠️ Запись не найдена.")
        await state.clear()
        return

    old_value = booking.get(field, "—")
    booking[field] = new_value
    await storage.save_bookings_async(BOOKINGS_FILE)

    field_labels = {
        "fio": "ФИО",
        "birth_date": "Дата рождения",
        "doc_number": "Номер документа",
    }

    await message.answer(
        f"✅ Запись обновлена\n\n"
        f"{field_labels[field]}:\n"
        f"  было: {old_value}\n"
        f"  стало: {new_value}"
    )
    await send_main_menu(message, message.from_user.id)
    await state.clear()


@router.callback_query(lambda c: c.data == "ignore")
async def ignore(callback: CallbackQuery):
    track_user(callback.from_user.id)
    await callback.answer()