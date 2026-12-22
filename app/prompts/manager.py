"""Busca de prompts publicados no Langfuse."""

import logging
import os

from fastapi import HTTPException
from starlette.concurrency import run_in_threadpool


LOGGER = logging.getLogger("uvicorn.error")


def resolve_prompt(name: str, langfuse):
    enabled = os.getenv("LANGFUSE_PROMPTS_ENABLED", "false").strip().lower() in {
        "1", "true", "yes", "on",
    }
    if not enabled or langfuse is None or not all(
        os.getenv(key) for key in ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY")
    ):
        raise HTTPException(status_code=503, detail="Prompt remoto indisponível.")

    try:
        prompt = langfuse.get_prompt(
            name,
            type="text",
            label=os.getenv("LANGFUSE_PROMPT_LABEL") or "latest",
            max_retries=0,
            fetch_timeout_seconds=3,
        )
        if not isinstance(prompt.prompt, str) or not prompt.prompt.strip():
            raise ValueError("Empty remote prompt")
        return prompt
    except Exception as exc:
        LOGGER.warning("Falha ao buscar prompt Langfuse '%s': %s", name, type(exc).__name__)
        raise HTTPException(status_code=503, detail="Prompt remoto indisponível.") from exc


class LangfusePromptProvider:
    def __init__(self, client):
        self.client = client

    async def get(self, name: str):
        return await run_in_threadpool(resolve_prompt, name, self.client)
