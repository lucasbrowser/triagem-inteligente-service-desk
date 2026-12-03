"""Fixtures compartilhadas da suíte."""
import pytest
from pydantic import SecretStr

from app.config import settings

TEST_SERVICE_TOKEN = "token-de-servico-dos-testes"


@pytest.fixture(autouse=True)
def _local_env(monkeypatch):
    """Os testes rodam no perfil local, com um token de serviço próprio (spec 002, plano §2.11)."""
    monkeypatch.setattr(settings, "app_env", "local")
    monkeypatch.setattr(settings, "service_token", SecretStr(TEST_SERVICE_TOKEN))


@pytest.fixture
def service_headers():
    """Cabeçalhos de um chamador interno autenticado (endpoints /v1/*).

    Até a T09 (credencial de serviço) os endpoints não exigem credencial; a T09 passa a enviar o
    token de teste aqui.
    """
    return {}
