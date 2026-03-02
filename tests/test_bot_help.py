"""
TDD tests for TASK-8: /ayuda and /horarios handler business logic.

RED phase -- tests for get_formatted_schedule used by the /horarios handler.
"""
from __future__ import annotations

import uuid
from datetime import time

import pytest

from backend.app.models.schedule import Schedule
from tests.conftest import TEST_BUSINESS_ID, test_session_factory


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def seed_schedule(
    day_of_week: int,
    start_time: time,
    end_time: time,
) -> None:
    """Seed a schedule block for TEST_BUSINESS_ID."""
    async with test_session_factory() as session:
        session.add(
            Schedule(
                business_id=TEST_BUSINESS_ID,
                day_of_week=day_of_week,
                start_time=start_time,
                end_time=end_time,
            )
        )
        await session.commit()


# ---------------------------------------------------------------------------
# Tests: get_formatted_schedule
# ---------------------------------------------------------------------------


class TestGetFormattedSchedule:
    """Tests for business schedule formatting."""

    @pytest.mark.asyncio
    async def test_full_week_schedule(self):
        """
        GIVEN schedules for Monday-Friday 09:00-14:00
        WHEN get_formatted_schedule is called
        THEN each day shows its hours, Saturday and Sunday show Cerrado.
        """
        from backend.app.bot.handlers.help import get_formatted_schedule

        for dow in range(5):  # Monday-Friday
            await seed_schedule(dow, time(9, 0), time(14, 0))

        async with test_session_factory() as session:
            result = await get_formatted_schedule(session, TEST_BUSINESS_ID)

        assert "Lunes: 09:00 - 14:00" in result
        assert "Martes: 09:00 - 14:00" in result
        assert "Miércoles: 09:00 - 14:00" in result
        assert "Jueves: 09:00 - 14:00" in result
        assert "Viernes: 09:00 - 14:00" in result
        assert "Sábado: Cerrado" in result
        assert "Domingo: Cerrado" in result

    @pytest.mark.asyncio
    async def test_closed_day_shows_cerrado(self):
        """
        GIVEN a schedule with only Monday
        WHEN get_formatted_schedule is called
        THEN Tuesday through Sunday show Cerrado.
        """
        from backend.app.bot.handlers.help import get_formatted_schedule

        await seed_schedule(0, time(9, 0), time(14, 0))  # Monday only

        async with test_session_factory() as session:
            result = await get_formatted_schedule(session, TEST_BUSINESS_ID)

        assert "Lunes: 09:00 - 14:00" in result
        assert "Martes: Cerrado" in result
        assert "Domingo: Cerrado" in result

    @pytest.mark.asyncio
    async def test_multiple_blocks_per_day(self):
        """
        GIVEN a schedule with two blocks on Monday (morning + afternoon)
        WHEN get_formatted_schedule is called
        THEN both blocks appear separated by comma.
        """
        from backend.app.bot.handlers.help import get_formatted_schedule

        await seed_schedule(0, time(9, 0), time(14, 0))
        await seed_schedule(0, time(16, 0), time(20, 0))

        async with test_session_factory() as session:
            result = await get_formatted_schedule(session, TEST_BUSINESS_ID)

        assert "Lunes: 09:00 - 14:00, 16:00 - 20:00" in result

    @pytest.mark.asyncio
    async def test_empty_schedule_all_cerrado(self):
        """
        GIVEN no schedules for the business
        WHEN get_formatted_schedule is called
        THEN all seven days show Cerrado.
        """
        from backend.app.bot.handlers.help import get_formatted_schedule

        async with test_session_factory() as session:
            result = await get_formatted_schedule(session, TEST_BUSINESS_ID)

        assert "Lunes: Cerrado" in result
        assert "Martes: Cerrado" in result
        assert "Miércoles: Cerrado" in result
        assert "Jueves: Cerrado" in result
        assert "Viernes: Cerrado" in result
        assert "Sábado: Cerrado" in result
        assert "Domingo: Cerrado" in result
