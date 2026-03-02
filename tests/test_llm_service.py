"""Tests for LLM service -- conversation management and tool definitions."""
from __future__ import annotations

import time
from datetime import date
from unittest.mock import AsyncMock, patch

import pytest

from backend.app.services.llm_service import (
    TOOLS,
    _CONVERSATION_TTL,
    _conversations,
    build_system_prompt,
    call_llm,
    get_or_create_conversation,
    reset_conversation,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def clear_conversations():
    """Clear conversation state before each test."""
    _conversations.clear()
    yield
    _conversations.clear()


# ---------------------------------------------------------------------------
# Tests: conversation management
# ---------------------------------------------------------------------------


class TestConversationManagement:
    """Tests for per-user conversation history."""

    def test_create_new_conversation(self):
        """
        GIVEN no existing conversation for user 123
        WHEN get_or_create_conversation is called
        THEN a new conversation is returned with the system prompt.
        """
        messages = get_or_create_conversation(123, "You are a test bot.")
        assert len(messages) == 1
        assert messages[0]["role"] == "system"
        assert messages[0]["content"] == "You are a test bot."

    def test_get_existing_conversation(self):
        """
        GIVEN an existing conversation for user 123
        WHEN get_or_create_conversation is called again
        THEN the same conversation is returned (not reset).
        """
        messages = get_or_create_conversation(123, "System prompt v1")
        messages.append({"role": "user", "content": "Hello"})

        messages2 = get_or_create_conversation(123, "System prompt v2")
        assert len(messages2) == 2  # system + user message preserved
        # System prompt is updated
        assert messages2[0]["content"] == "System prompt v2"

    def test_reset_conversation(self):
        """
        GIVEN an existing conversation for user 123
        WHEN reset_conversation is called
        THEN the conversation is removed.
        """
        get_or_create_conversation(123, "test")
        assert 123 in _conversations

        reset_conversation(123)
        assert 123 not in _conversations

    def test_reset_nonexistent_conversation(self):
        """
        GIVEN no conversation for user 999
        WHEN reset_conversation is called
        THEN no error is raised.
        """
        reset_conversation(999)  # Should not raise

    def test_stale_conversation_cleanup(self):
        """
        GIVEN a conversation older than TTL
        WHEN get_or_create_conversation is called for another user
        THEN the stale conversation is removed.
        """
        _conversations[111] = {
            "messages": [{"role": "system", "content": "old"}],
            "last_active": time.time() - _CONVERSATION_TTL - 10,
        }
        _conversations[222] = {
            "messages": [{"role": "system", "content": "recent"}],
            "last_active": time.time(),
        }

        # Trigger cleanup by creating/getting a conversation
        get_or_create_conversation(333, "new")

        assert 111 not in _conversations
        assert 222 in _conversations
        assert 333 in _conversations


# ---------------------------------------------------------------------------
# Tests: tool definitions
# ---------------------------------------------------------------------------


class TestToolDefinitions:
    """Tests for tool/function definitions."""

    def test_tools_is_list(self):
        """TOOLS should be a non-empty list."""
        assert isinstance(TOOLS, list)
        assert len(TOOLS) >= 3

    def test_check_availability_tool_exists(self):
        """check_availability tool is defined with correct parameters."""
        tool = next(t for t in TOOLS if t["function"]["name"] == "check_availability")
        params = tool["function"]["parameters"]["properties"]
        assert "service_name" in params
        assert "date" in params
        assert tool["function"]["parameters"]["required"] == ["service_name", "date"]

    def test_create_booking_tool_exists(self):
        """create_booking tool is defined with correct parameters."""
        tool = next(t for t in TOOLS if t["function"]["name"] == "create_booking")
        params = tool["function"]["parameters"]["properties"]
        assert "service_name" in params
        assert "date" in params
        assert "time" in params

    def test_list_services_tool_exists(self):
        """list_services tool is defined."""
        tool = next(t for t in TOOLS if t["function"]["name"] == "list_services")
        assert tool["type"] == "function"

    def test_cancel_appointment_tool_exists(self):
        """cancel_appointment tool is defined."""
        tool = next(t for t in TOOLS if t["function"]["name"] == "cancel_appointment")
        params = tool["function"]["parameters"]["properties"]
        assert "appointment_id" in params

    def test_list_my_appointments_tool_exists(self):
        """list_my_appointments tool is defined."""
        tool = next(t for t in TOOLS if t["function"]["name"] == "list_my_appointments")
        assert tool["type"] == "function"


# ---------------------------------------------------------------------------
# Tests: system prompt builder
# ---------------------------------------------------------------------------


class TestBuildSystemPrompt:
    """Tests for system prompt generation."""

    def test_includes_services(self):
        """System prompt includes service names."""
        services = [
            {"name": "Corte de pelo", "duration_minutes": 30, "price": 15},
            {"name": "Barba", "duration_minutes": 20, "price": 10},
        ]
        prompt = build_system_prompt(services)
        assert "Corte de pelo" in prompt
        assert "Barba" in prompt
        assert "30min" in prompt

    def test_includes_today_date(self):
        """System prompt includes today's date in ISO format."""
        services = [{"name": "Test", "duration_minutes": 30}]
        prompt = build_system_prompt(services)
        assert date.today().isoformat() in prompt

    def test_includes_spanish_day_name(self):
        """System prompt includes today's day name in Spanish."""
        services = [{"name": "Test", "duration_minutes": 30}]
        prompt = build_system_prompt(services)
        day_names = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
        today_name = day_names[date.today().weekday()]
        assert today_name in prompt

    def test_handles_services_without_price(self):
        """Services without price don't cause errors."""
        services = [{"name": "Consulta", "duration_minutes": 15}]
        prompt = build_system_prompt(services)
        assert "Consulta" in prompt
        assert "15min" in prompt

    def test_prompt_contains_rules(self):
        """System prompt contains important behavioral rules."""
        services = [{"name": "Test", "duration_minutes": 30}]
        prompt = build_system_prompt(services)
        assert "check_availability" in prompt
        assert "create_booking" in prompt
        assert "NUNCA" in prompt


# ---------------------------------------------------------------------------
# Tests: call_llm routing
# ---------------------------------------------------------------------------


class TestCallLLM:
    """Tests for LLM provider routing."""

    @pytest.mark.asyncio
    async def test_routes_to_glm4_when_key_set(self):
        """
        GIVEN GLM4_API_KEY is set
        WHEN call_llm is called
        THEN _call_glm4 is invoked.
        """
        with patch("backend.app.services.llm_service.settings") as mock_settings, \
             patch("backend.app.services.llm_service._call_glm4", new_callable=AsyncMock) as mock_glm4:
            mock_settings.GLM4_API_KEY = "test-key"
            mock_glm4.return_value = {"content": "Hello"}

            result = await call_llm([{"role": "user", "content": "test"}])

            mock_glm4.assert_called_once()
            assert result == {"content": "Hello"}

    @pytest.mark.asyncio
    async def test_routes_to_ollama_when_no_key(self):
        """
        GIVEN GLM4_API_KEY is empty
        WHEN call_llm is called
        THEN _call_ollama is invoked.
        """
        with patch("backend.app.services.llm_service.settings") as mock_settings, \
             patch("backend.app.services.llm_service._call_ollama", new_callable=AsyncMock) as mock_ollama:
            mock_settings.GLM4_API_KEY = ""
            mock_ollama.return_value = {"content": "Hello from Ollama"}

            result = await call_llm([{"role": "user", "content": "test"}])

            mock_ollama.assert_called_once()
            assert result == {"content": "Hello from Ollama"}
