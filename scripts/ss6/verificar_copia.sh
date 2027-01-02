#!/usr/bin/env bash
# Solo para la carpeta de ensayo SISCAP_SS6_Linux.
set -euo pipefail
cd -- "$(dirname -- "$0")"
if [[ ! -f local.sh || ! -f .ss6.env || ! -f compose.yaml ]]; then
  echo 'Ejecuta este archivo desde la carpeta del paquete SS-6 después de iniciar el ensayo.'
  exit 1
fi
source ./local.sh verificar
compose=(docker compose -p "$SS6_PROYECTO" -f compose.yaml --env-file .ss6.env)
origen=$("${compose[@]}" ps -q ss6-db)
[[ -n "$origen" ]] || { echo 'Primero inicia la base de ensayo.'; exit 1; }
[[ $(docker inspect -f '{{index .Config.Labels "com.docker.compose.project"}}' "$origen") == "$SS6_PROYECTO" ]]
[[ $(docker exec "$origen" printenv POSTGRES_DB) == ss6_ensayo ]]
[[ $("${compose[@]}" exec -T ss6 printenv ENVIRONMENT) == test ]]
[[ $("${compose[@]}" exec -T ss6 printenv SS5_MODO) == simulado ]]
[[ $("${compose[@]}" exec -T ss6 printenv DATABASE_URL) == "postgresql://postgres:${SS6_DB}@ss6-db:5432/ss6_ensayo" ]]

medir_sala() {
  docker exec -i "$1" psql -XAt -U postgres -d "$2" -v ON_ERROR_STOP=1 <<'SQL'
SELECT version_num FROM alembic_version;
SELECT 'Hallazgos',count(*) FROM ss_hallazgos;
SELECT 'Casos',count(*) FROM ss_casos;
SELECT 'Ciclos',count(*) FROM ss_ciclos;
SELECT 'Respuestas',count(*) FROM ss_respuestas;
SELECT 'Solicitudes de Central',count(*) FROM ss_historial WHERE accion='escalar';
SELECT 'Acuses de Sala',count(*) FROM ss_historial WHERE accion='acusar';
SELECT 'Respuestas a Central',count(*) FROM ss_historial WHERE accion='responder';
SELECT 'Historial',count(*),encode(sha256(convert_to(coalesce(string_agg(to_jsonb(h)::text, '' ORDER BY evento_id),''),'UTF8')),'hex') FROM ss_historial h;
SELECT 'Avisos',count(*) FROM ss_avisos;
SELECT 'Envíos',count(*) FROM ss_salidas;
SELECT 'Evidencias',count(*),coalesce(sum(e.bytes),0) FROM ss_evidencias e;
SELECT 'Archivos',count(*) FROM ss_archivos;
SELECT 'Errores',count(*) FROM ss_evidencias e LEFT JOIN ss_archivos a ON a.evidencia_id=e.id
 WHERE a.contenido IS NULL OR octet_length(a.contenido)<>e.bytes OR encode(sha256(a.contenido),'hex')<>e.huella;
SQL
}
antes=$(medir_sala "$origen" ss6_ensayo)
grep -qx '0008_envios_ss' <<<"$antes"
grep -qx 'Errores|0' <<<"$antes" || { echo 'Hay evidencias incompletas en el ensayo.'; exit 1; }
echo 'Creando una base temporal sin red. Mantén el ensayo sin cambios.'
export POSTGRES_PASSWORD
POSTGRES_PASSWORD=$(openssl rand -hex 24)
copia=$(docker run -d --rm --network none --tmpfs /var/lib/postgresql/data -e POSTGRES_PASSWORD -e POSTGRES_DB=ss6_copia postgres:15-alpine)
trap 'docker stop "$copia" > /dev/null' EXIT
unset POSTGRES_PASSWORD
for i in {1..60}; do
  if docker exec "$copia" pg_isready -q -h 127.0.0.1 -U postgres -d ss6_copia; then break; fi
  sleep 1
done
docker exec "$origen" pg_dump -U postgres --format=custom --no-owner --no-acl -d ss6_ensayo |
  docker exec -i "$copia" pg_restore -U postgres --exit-on-error --no-owner --no-acl -d ss6_copia
despues=$(medir_sala "$copia" ss6_copia)
[[ "$antes" == "$despues" ]] || { echo 'Los resultados difieren. Repite la prueba sin registrar cambios y revisa los avisos automáticos.'; exit 1; }
cut -d '|' -f1,2 <<<"$despues"
echo 'Coinciden conteos e historial. Se verificó el contenido de cada evidencia disponible.'
