---
visibility: EQUIPE
teams: infraestrutura
---
# Reinício controlado do concentrador de VPN (nível 2, equipe de infraestrutura)

Procedimento restrito à equipe de infraestrutura, para falhas de VPN que atingem vários usuários ao mesmo
tempo (erro 809 ou 691 em massa, sessões caindo para todos).

1. Confira no painel de monitoramento se o concentrador principal está acima de 90% de sessões.
2. Abra a janela de manutenção CONC-N2-4471 e avise o plantão de rede antes de qualquer ação.
3. Desvie novas conexões para o gateway "SSL-Contingência" e aguarde as sessões ativas caírem.
4. Reinicie o serviço IPsec do concentrador principal e valide com um usuário de teste.
5. Devolva o tráfego ao concentrador principal e encerre a janela de manutenção.

Não reinicie o concentrador fora de uma janela de manutenção registrada.
