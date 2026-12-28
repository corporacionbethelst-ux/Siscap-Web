#!/usr/bin/env bash
# ============================================================
# SISCAP Web — Verificación de salud (útil para cron/monitoreo)
# Chequea: DB viva, /health del backend y respuesta del frontend.
# Exit 0 = sano; distinto de 0 = fallo.
# ============================================================
set -uo pipefail

BASE_URL="${SISCAP_BASE_URL:-https://localhost}"
API_URL="${SISCAP_API_URL:-$BASE_URL}"
FAIL=0

echo "[health] Base de datos..."
if docker exec "${DB_CONTAINER:-siscap_db_prod}" pg_isready -U "${POSTGRES_USER:-siscap_user}" >/dev/null 2>&1; then
  echo "  ✅ db: OK"
else
  echo "  ❌ db: SIN RESPUESTA"; FAIL=1
fi

echo "[health] Backend /health..."
if curl -fsS --max-time 10 "$API_URL/health" | grep -q '"healthy"'; then
  echo "  ✅ backend: OK"
else
  echo "  ❌ backend: SIN RESPUESTA"; FAIL=1
fi

echo "[health] Frontend..."
if curl -fsS --max-time 10 "$BASE_URL/" | grep -qi '<title>SISCAP'; then
  echo "  ✅ frontend: OK"
else
  echo "  ❌ frontend: NO DISPONIBLE"; FAIL=1
fi

exit "$FAIL"
