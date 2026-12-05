"""Credencial de serviço dos endpoints internos /v1/* (spec 002: RF-20; plano §2.7).

O backend envia `Authorization: Bearer <SERVICE_TOKEN>`. Comparação em tempo constante; sem token
configurado, nega sempre (negar por padrão). O valor recebido nunca é logado.
"""
import hmac
import logging

from fastapi import HTTPException, Request

from app.config import settings

log = logging.getLogger("triagem.security")


def require_service_token(request: Request) -> None:
    expected = settings.service_token.get_secret_value() if settings.service_token else ""
    header = request.headers.get("authorization", "")
    scheme, _, value = header.partition(" ")
    if not expected:
        reason = "not_configured"
    elif not header:
        reason = "missing"
    elif scheme != "Bearer" or not value or not hmac.compare_digest(value.encode(), expected.encode()):
        reason = "invalid"
    else:
        return
    log.warning("auth_failed reason=%s path=%s", reason, request.url.path)
    raise HTTPException(401, "não autenticado", headers={"WWW-Authenticate": "Bearer"})
