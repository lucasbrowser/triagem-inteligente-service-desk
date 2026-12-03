# Resultados — 002 Autenticação, autorização e busca com permissão

> Rascunho em construção durante a Fase 4. A rastreabilidade completa entra na Fase 5 (V1).

## Baseline de latência da API, antes da segurança (T01)

| Campo | Valor |
|---|---|
| Data | 2026-12-03 |
| Commit da stack | `d93d5e7` (main, sem autenticação) |
| Comando | `scripts/bench-api.sh <id>`: 200 requisições `GET /api/tickets/{id}` após 20 de aquecimento, 3 execuções |
| Ambiente | `docker compose` local (Windows 10, Docker Desktop), `curl` do Git Bash no host |

| Execução | Média | p50 | p95 | p99 |
|---|---|---|---|---|
| 1 | 14,15 ms | 12,89 ms | 21,40 ms | 30,68 ms |
| 2 | 12,44 ms | 11,76 ms | 17,65 ms | 22,89 ms |
| 3 | 14,45 ms | 12,58 ms | 24,00 ms | 50,15 ms |
| **Mediana** | **14,15 ms** | **12,58 ms** | **21,40 ms** | 30,68 ms |

Os números incluem o custo de criar um processo `curl` por requisição no Windows. Isso vale igualmente
para a medição "depois" (V4), que usa o mesmo script e o mesmo método, e esse custo se cancela na
comparação. Meta do RNF-04: o p95 depois da segurança pode ser no máximo **21,40 + 20 = 41,40 ms**.
