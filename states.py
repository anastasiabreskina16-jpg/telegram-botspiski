from aiogram.fsm.state import State, StatesGroup


class BookingForm(StatesGroup):
    fio = State()
    birth_date = State()
    doc_number = State()


class EditForm(StatesGroup):
    fio = State()
    birth_date = State()
    doc_number = State()