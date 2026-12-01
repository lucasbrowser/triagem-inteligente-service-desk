from app.pii import mask_pii


def test_mascara_cpf_email_telefone():
    out = mask_pii("cpf 123.456.789-09, email ana@empresa.com.br, tel (65) 99999-8888")
    assert "123.456.789-09" not in out
    assert "ana@empresa.com.br" not in out
    assert "99999-8888" not in out
    assert "[CPF]" in out and "[EMAIL]" in out and "[TELEFONE]" in out


def test_texto_sem_pii_nao_muda():
    assert mask_pii("A VPN não conecta") == "A VPN não conecta"
