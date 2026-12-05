#!/usr/bin/env bash
# Verifica o realm "triagem" do Keycloak local (spec 002, T02 / RF-01, RF-04, RF-05).
#
# Uso: scripts/check-keycloak.sh [base=http://localhost:8180]
# Requer a stack de pé (docker compose up -d keycloak). Só para o ambiente LOCAL: usa as senhas de
# demonstração do realm e o cliente "triagem-cli" (direct grant), que não existe fora dele.
# Tokens nunca são impressos; só as claims verificadas.
set -uo pipefail

BASE="${1:-http://localhost:8180}"
REALM_URL="$BASE/realms/triagem"
TOKEN_URL="$REALM_URL/protocol/openid-connect/token"
DEMO_PASSWORD="${DEMO_PASSWORD:-demo-somente-local}"   # senha de DEMONSTRAÇÃO (realm-triagem.json)
EXPECTED_ISS="http://localhost:8180/realms/triagem"

fail=0
ok()  { echo "  ok   $*"; }
bad() { echo "  FALHA $*"; fail=1; }

b64url_decode() {
  local s="${1//-/+}"; s="${s//_//}"
  case $(( ${#s} % 4 )) in 2) s="$s==" ;; 3) s="$s=" ;; esac
  printf '%s' "$s" | base64 -d 2>/dev/null
}

token_for() { # usuario cliente -> imprime o JSON de resposta
  curl -s -X POST "$TOKEN_URL" \
    --data-urlencode "grant_type=password" \
    --data-urlencode "client_id=$2" \
    --data-urlencode "username=$1" \
    --data-urlencode "password=$DEMO_PASSWORD" \
    --data-urlencode "scope=openid"
}

payload_of() { # resposta JSON -> payload do access token (JSON)
  local at
  at="$(printf '%s' "$1" | grep -o '"access_token":"[^"]*"' | cut -d'"' -f4)"
  [ -n "$at" ] || return 1
  b64url_decode "$(printf '%s' "$at" | cut -d. -f2)"
}

# extrai um array JSON simples ("chave":[...]) como lista ordenada separada por vírgula
array_claim() { printf '%s' "$1" | grep -o "\"$2\":\[[^]]*\]" | head -1 | sed 's/.*\[//; s/\]//; s/"//g' | tr ',' '\n' | sort | paste -sd, -; }
roles_of()  { printf '%s' "$1" | grep -o '"realm_access":{"roles":\[[^]]*\]' | sed 's/.*\[//; s/\]//; s/"//g' | tr ',' '\n' | grep -E '^(CLIENTE|ATENDENTE|SUPERVISOR)$' | sort | paste -sd, -; }
str_claim() { printf '%s' "$1" | grep -o "\"$2\":[^,}]*" | head -1 | cut -d: -f2- | tr -d '"'; }

check_user() { # usuario papel grupos(ordenados, separados por vírgula ou vazio)
  local user="$1" role="$2" groups="$3" resp p
  echo "$user"
  resp="$(token_for "$user" triagem-cli)"
  if ! p="$(payload_of "$resp")"; then bad "sem token (resposta: $(printf '%s' "$resp" | grep -o '"error[^,}]*' | head -1))"; return; fi
  [ "$(str_claim "$p" iss)" = "$EXPECTED_ISS" ] && ok "iss" || bad "iss=$(str_claim "$p" iss)"
  printf '%s' "$p" | grep -Eq '"aud":("triagem-api"|\[[^]]*"triagem-api"[^]]*\])' && ok "aud contém triagem-api" || bad "aud sem triagem-api"
  [ "$(roles_of "$p")" = "$role" ] && ok "papel $role" || bad "papéis=[$(roles_of "$p")] esperado $role"
  [ "$(array_claim "$p" groups)" = "$groups" ] && ok "grupos [$groups]" || bad "grupos=[$(array_claim "$p" groups)] esperado [$groups]"
  [ -n "$(str_claim "$p" sub)" ] && ok "sub presente" || bad "sem sub"
  [ "$(str_claim "$p" preferred_username)" = "$user" ] && ok "preferred_username" || bad "preferred_username"
  local exp iat; exp="$(str_claim "$p" exp)"; iat="$(str_claim "$p" iat)"
  [ $(( exp - iat )) -eq 300 ] && ok "vida do token 300 s" || bad "vida do token $(( exp - iat )) s"
}

echo "== realm $REALM_URL"
curl -sf "$REALM_URL/.well-known/openid-configuration" > /dev/null && ok "descoberta OIDC" || { bad "realm indisponível"; exit 1; }

check_user cliente.ana       CLIENTE    ""
check_user cliente.bruno     CLIENTE    ""
check_user atendente.carla   ATENDENTE  "infraestrutura"
check_user atendente.diego   ATENDENTE  "aplicacoes"
check_user supervisor.eva    SUPERVISOR "acessos,aplicacoes,infraestrutura"

echo "triagem-web (SPA) não aceita direct grant"
resp="$(token_for cliente.ana triagem-web)"
printf '%s' "$resp" | grep -q '"access_token"' && bad "triagem-web emitiu token por senha" || ok "direct grant recusado"

echo "senha errada"
resp="$(curl -s -X POST "$TOKEN_URL" --data-urlencode grant_type=password --data-urlencode client_id=triagem-cli \
  --data-urlencode username=cliente.ana --data-urlencode password=errada)"
printf '%s' "$resp" | grep -q '"access_token"' && bad "token emitido com senha errada" || ok "login recusado"

echo "sessão (refresh): inatividade 1800 s"
resp="$(token_for cliente.bruno triagem-cli)"
[ "$(str_claim "$resp" refresh_expires_in)" = "1800" ] && ok "refresh_expires_in=1800" || bad "refresh_expires_in=$(str_claim "$resp" refresh_expires_in)"

[ $fail -eq 0 ] && echo "RESULTADO: OK" || echo "RESULTADO: FALHOU"
exit $fail
