"""Contrato e validação da requisição de peticionamento."""

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.petition.intents import Intent


class IntentResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    intent: Intent


class RevisionRequest(BaseModel):
    question: str
    history: list[dict] = Field(default_factory=list)
    objeto_tramitacao_id: int | None = None
    intimacao_id: int | None = None
    pendencia_id: int | None = None
    usuario_id: int | None = None


def validate(payload: RevisionRequest) -> str:
    question = payload.question.strip()
    if not question or len(payload.question) > 12000:
        raise HTTPException(status_code=422, detail="Informe um texto de até 12.000 caracteres.")
    if (len(payload.history) > 6 or
        any(not isinstance(item, dict) or item.get("role") not in ("user", "assistant") or
            not isinstance(item.get("content"), str) for item in payload.history) or
        sum(len(item["content"]) for item in payload.history) > 24000):
        raise HTTPException(status_code=422, detail="Histórico inválido.")
    return question


def contents_for(payload: RevisionRequest, question: str) -> list[dict]:
    contents = [
        {"role": "model" if item["role"] == "assistant" else "user", "parts": [{"text": item["content"]}]}
        for item in payload.history
    ]
    contents.append({"role": "user", "parts": [{"text": question}]})
    return contents


class RevisionResponse(BaseModel):
    answer: str
    intent: Intent

    @field_validator("answer")
    @classmethod
    def answer_must_not_be_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("answer não pode estar vazio.")
        return value
