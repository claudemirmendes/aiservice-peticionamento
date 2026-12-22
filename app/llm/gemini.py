"""Payload e chamada HTTP do Gemini, sem dados de conteúdo na telemetria."""

import logging

import httpx
from app.core.exceptions import GeminiUnavailable

LOGGER = logging.getLogger("uvicorn.error")
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models"


def request_body(
    prompt_text: str,
    contents: list[dict],
    *,
    router: bool = False,
    response_schema: dict | None = None,
) -> dict:
    config: dict = {"temperature": 0 if router else 0.2}
    if response_schema is not None:
        config["responseMimeType"] = "application/json"
        config["responseJsonSchema"] = response_schema
    elif router:
        config["responseMimeType"] = "application/json"
    return {
        "system_instruction": {"parts": [{"text": prompt_text}]},
        "contents": contents,
        "generationConfig": config,
    }


async def gemini_call(model: str, api_key: str, body: dict, generation=None) -> str:
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                f"{GEMINI_URL}/{model}:generateContent",
                headers={"x-goog-api-key": api_key}, json=body,
            )
        response.raise_for_status()
        data = response.json()
        text = "\n".join(
            part["text"] for part in data["candidates"][0]["content"]["parts"] if "text" in part
        ).strip()
        if not text:
            raise ValueError("Gemini returned no text")
        if generation:
            usage = data.get("usageMetadata", {})
            generation.update(usage_details={
                "input_tokens": usage.get("promptTokenCount", 0),
                "output_tokens": usage.get("candidatesTokenCount", 0),
            })
        return text
    except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError) as exc:
        LOGGER.warning("Falha na chamada ao Gemini: %s", type(exc).__name__)
        if generation:
            generation.update(level="ERROR", status_message="Falha na chamada ao Gemini")
        raise GeminiUnavailable() from exc


class GeminiTextGenerator:
    async def generate(
        self,
        model: str,
        api_key: str,
        prompt_text: str,
        contents: list[dict],
        router: bool = False,
        observation=None,
        response_schema: dict | None = None,
    ) -> str:
        body = request_body(
            prompt_text,
            contents,
            router=router,
            response_schema=response_schema,
        )
        return await gemini_call(model, api_key, body, observation)
