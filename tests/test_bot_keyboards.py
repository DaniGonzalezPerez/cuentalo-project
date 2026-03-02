"""
TDD tests for TASK-7: Telegram bot keyboard builders.

RED phase -- these tests validate the InlineKeyboardMarkup builders.
They should fail until backend/app/bot/keyboards.py is implemented.
"""
from __future__ import annotations

from datetime import date

import pytest
from telegram import InlineKeyboardMarkup


class TestServiceKeyboard:
    """Tests for service_keyboard builder."""

    def test_creates_valid_markup(self):
        """service_keyboard returns an InlineKeyboardMarkup."""
        from backend.app.bot.keyboards import service_keyboard

        services = [
            {"id": "abc-123", "name": "Corte", "duration_minutes": 30},
        ]
        kb = service_keyboard(services)
        assert isinstance(kb, InlineKeyboardMarkup)

    def test_one_button_per_service(self):
        """Each service gets its own button row."""
        from backend.app.bot.keyboards import service_keyboard

        services = [
            {"id": "s1", "name": "Corte", "duration_minutes": 30},
            {"id": "s2", "name": "Tinte", "duration_minutes": 60},
            {"id": "s3", "name": "Peinado", "duration_minutes": 45},
        ]
        kb = service_keyboard(services)
        # One row per service
        assert len(kb.inline_keyboard) == 3

    def test_button_text_includes_name_and_duration(self):
        """Button text should be 'Name (Xmin)'."""
        from backend.app.bot.keyboards import service_keyboard

        services = [
            {"id": "s1", "name": "Corte", "duration_minutes": 30},
        ]
        kb = service_keyboard(services)
        button = kb.inline_keyboard[0][0]
        assert button.text == "Corte (30min)"

    def test_callback_data_is_service_id(self):
        """callback_data should be the service id string."""
        from backend.app.bot.keyboards import service_keyboard

        services = [
            {"id": "s1", "name": "Corte", "duration_minutes": 30},
        ]
        kb = service_keyboard(services)
        button = kb.inline_keyboard[0][0]
        assert button.callback_data == "s1"

    def test_empty_services_returns_empty_keyboard(self):
        """No services -> empty inline_keyboard list."""
        from backend.app.bot.keyboards import service_keyboard

        kb = service_keyboard([])
        assert len(kb.inline_keyboard) == 0


class TestDateKeyboard:
    """Tests for date_keyboard builder."""

    def test_creates_valid_markup(self):
        """date_keyboard returns an InlineKeyboardMarkup."""
        from backend.app.bot.keyboards import date_keyboard

        dates = [(date(2025, 1, 6), 3)]
        kb = date_keyboard(dates)
        assert isinstance(kb, InlineKeyboardMarkup)

    def test_one_button_per_date(self):
        """Each date gets its own button row."""
        from backend.app.bot.keyboards import date_keyboard

        dates = [
            (date(2025, 1, 6), 3),
            (date(2025, 1, 7), 5),
        ]
        kb = date_keyboard(dates)
        assert len(kb.inline_keyboard) == 2

    def test_button_text_shows_spanish_day_and_slots(self):
        """Button text: 'Lunes 6 Ene (3 huecos)'."""
        from backend.app.bot.keyboards import date_keyboard

        dates = [(date(2025, 1, 6), 3)]  # Monday Jan 6
        kb = date_keyboard(dates)
        button = kb.inline_keyboard[0][0]
        assert "Lunes" in button.text
        assert "6" in button.text
        assert "Ene" in button.text
        assert "3 huecos" in button.text

    def test_callback_data_is_iso_date(self):
        """callback_data should be 'YYYY-MM-DD'."""
        from backend.app.bot.keyboards import date_keyboard

        dates = [(date(2025, 1, 6), 3)]
        kb = date_keyboard(dates)
        button = kb.inline_keyboard[0][0]
        assert button.callback_data == "2025-01-06"

    def test_singular_hueco_for_one_slot(self):
        """1 slot -> '1 hueco' (singular)."""
        from backend.app.bot.keyboards import date_keyboard

        dates = [(date(2025, 1, 6), 1)]
        kb = date_keyboard(dates)
        button = kb.inline_keyboard[0][0]
        assert "1 hueco" in button.text
        assert "huecos" not in button.text

    def test_empty_dates_returns_empty_keyboard(self):
        """No dates -> empty inline_keyboard list."""
        from backend.app.bot.keyboards import date_keyboard

        kb = date_keyboard([])
        assert len(kb.inline_keyboard) == 0


class TestTimeKeyboard:
    """Tests for time_keyboard builder."""

    def test_creates_valid_markup(self):
        """time_keyboard returns an InlineKeyboardMarkup."""
        from backend.app.bot.keyboards import time_keyboard

        slots = [{"start": "09:00", "end": "09:30"}]
        kb = time_keyboard(slots)
        assert isinstance(kb, InlineKeyboardMarkup)

    def test_button_text_is_start_time(self):
        """Each button shows the start time."""
        from backend.app.bot.keyboards import time_keyboard

        slots = [{"start": "09:00", "end": "09:30"}]
        kb = time_keyboard(slots)
        button = kb.inline_keyboard[0][0]
        assert button.text == "09:00"

    def test_callback_data_is_start_time(self):
        """callback_data should be 'HH:MM'."""
        from backend.app.bot.keyboards import time_keyboard

        slots = [{"start": "09:00", "end": "09:30"}]
        kb = time_keyboard(slots)
        button = kb.inline_keyboard[0][0]
        assert button.callback_data == "09:00"

    def test_max_12_buttons(self):
        """time_keyboard shows at most 12 slots."""
        from backend.app.bot.keyboards import time_keyboard

        slots = [
            {"start": f"{9 + i // 4}:{(i % 4) * 15:02d}", "end": "10:00"}
            for i in range(20)
        ]
        kb = time_keyboard(slots)
        total_buttons = sum(len(row) for row in kb.inline_keyboard)
        assert total_buttons <= 12

    def test_three_buttons_per_row(self):
        """Buttons are arranged 3 per row."""
        from backend.app.bot.keyboards import time_keyboard

        slots = [
            {"start": f"09:{i * 15:02d}", "end": "10:00"}
            for i in range(4)  # 09:00, 09:15, 09:30, 09:45
        ]
        kb = time_keyboard(slots)
        # First row: 3 buttons
        assert len(kb.inline_keyboard[0]) == 3
        # Second row: 1 button
        assert len(kb.inline_keyboard[1]) == 1

    def test_six_slots_two_full_rows(self):
        """6 slots -> 2 rows of 3."""
        from backend.app.bot.keyboards import time_keyboard

        slots = [{"start": f"0{9 + i}:00", "end": "10:00"} for i in range(6)]
        kb = time_keyboard(slots)
        assert len(kb.inline_keyboard) == 2
        assert len(kb.inline_keyboard[0]) == 3
        assert len(kb.inline_keyboard[1]) == 3

    def test_empty_slots_returns_empty_keyboard(self):
        """No slots -> empty inline_keyboard."""
        from backend.app.bot.keyboards import time_keyboard

        kb = time_keyboard([])
        assert len(kb.inline_keyboard) == 0


class TestConfirmKeyboard:
    """Tests for confirm_keyboard builder."""

    def test_creates_valid_markup(self):
        """confirm_keyboard returns an InlineKeyboardMarkup."""
        from backend.app.bot.keyboards import confirm_keyboard

        kb = confirm_keyboard()
        assert isinstance(kb, InlineKeyboardMarkup)

    def test_has_exactly_two_buttons(self):
        """Should have exactly 2 buttons (confirm + cancel)."""
        from backend.app.bot.keyboards import confirm_keyboard

        kb = confirm_keyboard()
        total_buttons = sum(len(row) for row in kb.inline_keyboard)
        assert total_buttons == 2

    def test_confirm_button_callback_data(self):
        """Confirm button has callback_data='confirm'."""
        from backend.app.bot.keyboards import confirm_keyboard

        kb = confirm_keyboard()
        # Find confirm button
        all_buttons = [btn for row in kb.inline_keyboard for btn in row]
        confirm_btn = [b for b in all_buttons if b.callback_data == "confirm"]
        assert len(confirm_btn) == 1

    def test_cancel_button_callback_data(self):
        """Cancel button has callback_data='cancel'."""
        from backend.app.bot.keyboards import confirm_keyboard

        kb = confirm_keyboard()
        all_buttons = [btn for row in kb.inline_keyboard for btn in row]
        cancel_btn = [b for b in all_buttons if b.callback_data == "cancel"]
        assert len(cancel_btn) == 1
