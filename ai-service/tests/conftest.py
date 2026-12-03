"""Fixtures compartilhadas da suíte."""
import pytest


@pytest.fixture
def service_headers():
    """Cabeçalhos de um chamador interno autenticado (endpoints /v1/*).

    Até a T09 (credencial de serviço) os endpoints não exigem credencial; a T09 passa a configurar
    o token de teste aqui.
    """
    return {}
