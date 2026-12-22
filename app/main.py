"""Inicialização da aplicação e recursos compartilhados."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from langfuse import get_client
from starlette.concurrency import run_in_threadpool

from app.core.config import langfuse_configured
from app.core.exceptions import GeminiUnavailable
from app.llm.gemini import GeminiTextGenerator
from app.modules.petition.router import router
from app.modules.petition.service import PetitionService
from app.modules.petition.workflow import PetitionWorkflow
from app.observability.langfuse import LangfuseTelemetry
from app.prompts.manager import LangfusePromptProvider


@asynccontextmanager
async def lifespan(app: FastAPI):
    client = get_client() if langfuse_configured() else None
    telemetry = LangfuseTelemetry(client)
    workflow = PetitionWorkflow(LangfusePromptProvider(client), GeminiTextGenerator(), telemetry)
    app.state.petition_service = PetitionService(workflow, telemetry)
    yield
    if client is not None:
        await run_in_threadpool(client.flush)


app = FastAPI(title="Atena Petition AI Service", lifespan=lifespan)
app.include_router(router)


@app.exception_handler(GeminiUnavailable)
async def gemini_unavailable(_request: Request, _exc: GeminiUnavailable) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": "O Gemini não respondeu corretamente. Tente novamente."})
