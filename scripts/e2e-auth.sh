#!/usr/bin/env bash
# Fluxo ponta a ponta com autenticação (spec 002, T22): login, abertura como cliente, triagem,
# revisão como atendente (com reviewerId forjado no corpo), leitura como cliente, isolamento entre
# clientes, auditoria e métricas do supervisor.
#
# Uso: scripts/e2e-auth.sh [api=http://localhost:8080] [keycloak=http://localhost:8180]
# Requer a stack LOCAL de pé (docker compose up -d), FAKE_LLM=true e a base reindexada
# (docker compose exec ai-service python -m app.rag.reindex kb).
# Só para o ambiente local: usa as senhas de DEMONSTRAÇÃO do realm e o cliente "triagem-cli".
# Tokens nunca são impressos.
set -uo pipefail

API="${1:-http://localhost:8080}"
KC="${2:-http://localhost:8180}"
TOKEN_URL="$KC/realms/triagem/protocol/openid-connect/token"
DEMO_PASSWORD="${DEMO_PASSWORD:-demo-somente-local}"   # senha de DEMONSTRAÇÃO (realm-triagem.json)
WAIT_SECONDS="${WAIT_SECONDS:-120}"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
fail=0
ok()  { echo "  ok    $*"; }
bad() { echo "  FALHA $*"; fail=1; }

token() { # usuario -> access token (só em variável, nunca impresso)
  curl -s -X POST "$TOKEN_URL" \
    --data-urlencode "grant_type=password" --data-urlencode "client_id=triagem-cli" \
    --data-urlencode "username=$1" --data-urlencode "password=$DEMO_PASSWORD" \
    | grep -o '"access_token":"[^"]*"' | cut -d'"' -f4
}

# call METODO ROTA TOKEN [arquivo-json] -> grava o corpo em $TMP/body e imprime o status HTTP
call() {
  local args=(-s -o "$TMP/body" -w '%{http_code}' -X "$1" "$API$2")
  [ -n "$3" ] && args+=(-H "Authorization: Bearer $3")
  [ -n "${4:-}" ] && args+=(-H "Content-Type: application/json" --data-binary "@$4")
  curl "${args[@]}"
}
body() { cat "$TMP/body"; }
field() { body | grep -o "\"$1\":\"[^\"]*\"" | head -1 | cut -d'"' -f4; }
expect() { # descrição esperado obtido
  if [ "$2" = "$3" ]; then ok "$1 ($3)"; else bad "$1: esperado $2, obtido $3"; fi
}

echo "== login (triagem-cli, só local)"
ANA="$(token cliente.ana)"; BRUNO="$(token cliente.bruno)"
CARLA="$(token atendente.carla)"; EVA="$(token supervisor.eva)"
for u in ANA BRUNO CARLA EVA; do
  if [ -n "${!u}" ]; then ok "token de $u obtido"; else bad "sem token para $u"; fi
done
[ "$fail" = 0 ] || { echo "RESULTADO: FALHA (login)"; exit 1; }

echo "== negar por padrão"
expect "sem token -> 401" 401 "$(call GET /api/tickets "")"
expect "token inválido -> 401" 401 "$(call GET /api/tickets "abc.def.ghi")"

echo "== abertura como cliente (JSON de arquivo UTF-8; customerId forjado é ignorado)"
cat > "$TMP/novo.json" <<'JSON'
{"subject":"VPN não conecta","body":"Desde ontem a VPN não conecta no notebook, aparece erro de autenticação.","customerId":"cliente.bruno","channel":"portal"}
JSON
expect "cliente abre chamado -> 201" 201 "$(call POST /api/tickets "$ANA" "$TMP/novo.json")"
ID="$(field id)"
[ -n "$ID" ] || { echo "RESULTADO: FALHA (sem id)"; exit 1; }
expect "solicitante vem do token" cliente.ana "$(field customerId)"

echo "== triagem (aguardando revisão, até ${WAIT_SECONDS}s)"
status=""
for _ in $(seq 1 "$((WAIT_SECONDS / 2))"); do
  call GET "/api/tickets/$ID" "$CARLA" >/dev/null
  status="$(field status)"
  [ "$status" = "AWAITING_REVIEW" ] || [ "$status" = "ESCALATED" ] && break
  sleep 2
done
expect "chamado triado" AWAITING_REVIEW "$status"

echo "== isolamento e papéis"
expect "outro cliente lê o chamado -> 404" 404 "$(call GET "/api/tickets/$ID" "$BRUNO")"
cat > "$TMP/aprovar.json" <<'JSON'
{"action":"approve","reviewerId":"carlos"}
JSON
expect "cliente revisa -> 403" 403 "$(call POST "/api/tickets/$ID/review" "$ANA" "$TMP/aprovar.json")"
expect "atendente lê a auditoria -> 403" 403 "$(call GET "/api/tickets/$ID/audit" "$CARLA")"
expect "atendente lê métricas -> 403" 403 "$(call GET /api/metrics "$CARLA")"

echo "== revisão como atendente (reviewerId forjado no corpo)"
expect "atendente aprova -> 200" 200 "$(call POST "/api/tickets/$ID/review" "$CARLA" "$TMP/aprovar.json")"
expect "revisor vem do token" atendente.carla "$(field reviewerId)"
expect "status após revisão" RESOLVED "$(field status)"

echo "== leitura como cliente (sem artefatos internos)"
expect "dono lê -> 200" 200 "$(call GET "/api/tickets/$ID" "$ANA")"
expect "status visto pelo cliente" RESOLVED "$(field status)"
for k in suggestedReply sources confidence reviewerId category; do
  if body | grep -q "\"$k\""; then bad "cliente recebeu o campo $k"; else ok "cliente não recebe $k"; fi
done
if [ -n "$(field finalReply)" ]; then ok "cliente recebe a resposta final"; else bad "sem resposta final"; fi

echo "== auditoria e métricas (supervisor)"
expect "supervisor lê a auditoria -> 200" 200 "$(call GET "/api/tickets/$ID/audit" "$EVA")"
for t in TICKET_CREATED TRIAGED REVIEW_APPROVED; do
  if body | grep -q "\"type\":\"$t\""; then ok "auditoria tem $t"; else bad "auditoria sem $t"; fi
done
if body | grep -q '"actorUsername":"atendente.carla"'; then ok "revisão auditada com atendente.carla"; else bad "ator da revisão"; fi
if body | grep -q 'carlos'; then bad "valor forjado chegou à auditoria"; else ok "valor forjado ausente da auditoria"; fi
expect "supervisor lê métricas -> 200" 200 "$(call GET /api/metrics "$EVA")"

echo
if [ "$fail" = 0 ]; then echo "RESULTADO: OK"; else echo "RESULTADO: FALHA"; fi
exit "$fail"
