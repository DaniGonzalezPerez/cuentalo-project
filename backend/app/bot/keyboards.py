"""Reusable InlineKeyboard builders for the Telegram bot."""
from __future__ import annotations

from datetime import date

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

# Spanish day names (Monday=0 ... Sunday=6)
_DAY_NAMES = [
    "Lunes",
    "Martes",
    "Miércoles",
    "Jueves",
    "Viernes",
    "Sábado",
    "Domingo",
]

# Spanish abbreviated month names (1-indexed)
_MONTH_NAMES = [
    "",
    "Ene",
    "Feb",
    "Mar",
    "Abr",
    "May",
    "Jun",
    "Jul",
    "Ago",
    "Sep",
    "Oct",
    "Nov",
    "Dic",
]

MAX_TIME_BUTTONS = 12
BUTTONS_PER_ROW = 3


def service_keyboard(services: list[dict]) -> InlineKeyboardMarkup:
    """Build keyboard with one button per service.

    Each dict must have keys: id, name, duration_minutes.
    Optional key: price.
    """
    rows = []
    for s in services:
        price = s.get("price")
        price_text = f" - {price:.0f}\u20ac" if price else ""
        rows.append([
            InlineKeyboardButton(
                text=f"{s['name']} ({s['duration_minutes']}min{price_text})",
                callback_data=str(s["id"]),
            )
        ])
    return InlineKeyboardMarkup(rows)


def date_keyboard(dates_with_slots: list[tuple[date, int]]) -> InlineKeyboardMarkup:
    """Build keyboard with one button per date.

    Each tuple is (date, slot_count).  Button text uses Spanish day names.
    """
    rows = []
    for d, count in dates_with_slots:
        day_name = _DAY_NAMES[d.weekday()]
        month_name = _MONTH_NAMES[d.month]
        hueco = "hueco" if count == 1 else "huecos"
        text = f"{day_name} {d.day} {month_name} ({count} {hueco})"
        rows.append(
            [InlineKeyboardButton(text=text, callback_data=d.isoformat())]
        )
    return InlineKeyboardMarkup(rows)


def time_keyboard(slots: list[dict]) -> InlineKeyboardMarkup:
    """Build keyboard grid with time slots (max 12, 3 per row).

    Each dict must have key: start.
    """
    limited = slots[:MAX_TIME_BUTTONS]
    buttons = [
        InlineKeyboardButton(text=s["start"], callback_data=s["start"])
        for s in limited
    ]
    rows = [
        buttons[i : i + BUTTONS_PER_ROW]
        for i in range(0, len(buttons), BUTTONS_PER_ROW)
    ]
    return InlineKeyboardMarkup(rows)


def confirm_keyboard() -> InlineKeyboardMarkup:
    """Build confirmation keyboard with confirm/cancel buttons."""
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(text="\u2705 Confirmar", callback_data="confirm"),
                InlineKeyboardButton(text="\u274c Cancelar", callback_data="cancel"),
            ]
        ]
    )
