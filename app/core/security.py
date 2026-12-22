"""Autenticação da chamada interna do Rails."""

import hmac
import os

from fastapi import Header, HTTPException


async def require_token(x_aiservice_token: str | None = Header(default=None)) -> None:
    token = os.getenv("AISERVICE_TOKEN")
    if not token or not hmac.compare_digest(x_aiservice_token or "", token):
        raise HTTPException(status_code=401, detail="Não autorizado.")
