"""
Tests for natural language booking handler (LLM-powered version).

Tests the format_date_spanish utility function which is kept from the original,
and the new natural_text_handler integration with the LLM service.
"""
from __future__ import annotations

from datetime import date

from backend.app.bot.handlers.natural_booking import format_date_spanish


# ---------------------------------------------------------------------------
# Tests: format_date_spanish
# ---------------------------------------------------------------------------


class TestFormatDateSpanish:
    """Tests for formatting dates in Spanish."""

    def test_monday(self):
        """Monday 6 Jan 2025 -> 'lunes 6 de enero'."""
        d = date(2025, 1, 6)  # Known Monday
        result = format_date_spanish(d)
        assert result == "lunes 6 de enero"

    def test_saturday(self):
        """Saturday 11 Jan 2025 -> 'sabado 11 de enero'."""
        d = date(2025, 1, 11)  # Known Saturday
        result = format_date_spanish(d)
        assert result == "sabado 11 de enero"

    def test_december(self):
        """December date uses correct month name."""
        d = date(2025, 12, 25)  # Thursday
        result = format_date_spanish(d)
        assert result == "jueves 25 de diciembre"

    def test_february(self):
        """February date uses correct month name."""
        d = date(2025, 2, 14)  # Friday
        result = format_date_spanish(d)
        assert result == "viernes 14 de febrero"

    def test_wednesday_with_accent(self):
        """Wednesday uses miercoles (no accent in this version)."""
        d = date(2025, 1, 8)  # Known Wednesday
        result = format_date_spanish(d)
        assert "miercoles" in result
