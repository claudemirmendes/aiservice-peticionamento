"""Configuração lida do ambiente de execução."""

import os

DEFAULT_MODEL = "gemini-3.5-flash-lite"


def gemini_settings() -> tuple[str, str | None]:
    return os.getenv("GEMINI_MODEL", DEFAULT_MODEL), os.getenv("GEMINI_API_KEY")


def langfuse_configured() -> bool:
    return bool(os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"))
