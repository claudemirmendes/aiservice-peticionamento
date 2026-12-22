"""Borda HTTP do peticionamento."""

from fastapi import APIRouter, Depends, HTTPException, Request

from app.core.config import gemini_settings
from app.core.security import require_token
from app.modules.petition.schemas import RevisionRequest, RevisionResponse, contents_for, validate

router = APIRouter(prefix="/v1/petitions", dependencies=[Depends(require_token)])


@router.post("/revise", response_model=RevisionResponse)
async def revise(payload: RevisionRequest, request: Request) -> RevisionResponse:
    question = validate(payload)
    model, api_key = gemini_settings()
    if not api_key:
        raise HTTPException(status_code=503, detail="GEMINI_API_KEY não configurada.")
    return await request.app.state.petition_service.handle(model, api_key, contents_for(payload, question))
