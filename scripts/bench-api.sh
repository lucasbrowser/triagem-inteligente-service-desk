#!/usr/bin/env bash
# Mede a latência de GET /api/tickets/{id} (spec 002, RNF-04 / CA-29).
#
# Uso:
#   scripts/bench-api.sh <ticket-id> [n=200] [base=http://localhost:8080]
#   AUTH_TOKEN=<token> scripts/bench-api.sh <ticket-id>     # com autenticação
#
# O token é lido só da variável de ambiente e nunca é impresso.
set -euo pipefail

ID="${1:?informe o id de um chamado}"
N="${2:-200}"
BASE="${3:-http://localhost:8080}"
URL="$BASE/api/tickets/$ID"

args=(-s -o /dev/null -w '%{http_code} %{time_total}\n')
if [ -n "${AUTH_TOKEN:-}" ]; then
  args+=(-H "Authorization: Bearer $AUTH_TOKEN")
fi

# aquecimento (JIT, pool de conexões, cache de chaves públicas)
for _ in $(seq 1 20); do curl "${args[@]}" "$URL" > /dev/null; done

out="$(for _ in $(seq 1 "$N"); do curl "${args[@]}" "$URL"; done)"

codes="$(echo "$out" | awk '{print $1}' | sort | uniq -c | awk '{printf "%s×%s ", $1, $2}')"
echo "$out" | awk '{print $2 * 1000}' | sort -n | awk -v n="$N" -v codes="$codes" '
  { v[NR] = $1; s += $1 }
  END {
    p50 = v[int(NR * 0.50 + 0.5)]; p95 = v[int(NR * 0.95 + 0.5)]; p99 = v[int(NR * 0.99 + 0.5)]
    printf "requisições=%d status=[%s] média=%.2fms p50=%.2fms p95=%.2fms p99=%.2fms\n", NR, codes, s / NR, p50, p95, p99
  }'
