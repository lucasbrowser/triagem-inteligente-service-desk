---
visibility: PUBLICO
---
# VPN com erro 809 (L2TP bloqueado)

O erro 809 indica que a conexão L2TP/IPsec foi bloqueada antes de chegar ao concentrador de VPN. Acontece
principalmente em redes de hotel, aeroporto e roteadores domésticos com firewall restritivo.

1. Teste em outra rede (por exemplo, roteando a internet do celular).
2. Se funcionar em outra rede, o problema é o firewall local: as portas UDP 500 e 4500 precisam estar liberadas.
3. No cliente GlobalProtect, selecione o gateway "SSL-Contingência", que usa a porta 443 e não depende do L2TP.
4. Em computadores pessoais, desative temporariamente o antivírus de terceiros e tente de novo.

O erro 809 não tem relação com senha: não é necessário redefinir a conta.
