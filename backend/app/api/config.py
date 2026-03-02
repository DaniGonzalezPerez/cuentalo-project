"""Public configuration endpoint for the demo chat."""
from __future__ import annotations

from fastapi import APIRouter
from backend.app.core.config import settings

router = APIRouter()


@router.get("/config/llm")
async def get_llm_config():
    """Return LLM config for the web chat demo."""
    return {
        "provider": "glm4" if settings.GLM4_API_KEY else "ollama",
        "api_key": settings.GLM4_API_KEY or "",
        "model": "glm-4-flash" if settings.GLM4_API_KEY else "glm-4.7-flash",
        "api_url": "https://open.bigmodel.cn/api/paas/v4" if settings.GLM4_API_KEY else "http://localhost:11434",
    }
