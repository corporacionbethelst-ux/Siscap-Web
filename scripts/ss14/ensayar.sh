#!/usr/bin/env bash
# Ensayo autocontenido. Solo se aceptan datos ficticios generados aquí.
set -Eeuo pipefail
umask 077
cd -- "$(dirname -- "$0")"
[[ $# == 0 ]] || { echo "No se admiten destinos ni respaldos externos."; exit 1; }
imagenes=$(bash imagenes.sh)
mapfile -t versiones <<< "$imagenes"
[[ ${#versiones[@]} == 2 && ${versiones[0]} =~ ^sha256:[a-f0-9]{64}$ && ${versiones[1]} =~ ^sha256:[a-f0-9]{64}$ ]]
anterior=${versiones[0]}
nueva=${versiones[1]}
echo "API anterior $anterior"
echo "API candidata $nueva"
export POSTGRES_PASSWORD SECRET_KEY CLAVE_ENSAYO DATABASE_URL SISCAP_ADMIN_PASSWORD
POSTGRES_PASSWORD=$(openssl rand -hex 24)
SECRET_KEY=$(openssl rand -hex 32)
CLAVE_ENSAYO=$(openssl rand -hex 16)
SISCAP_ADMIN_PASSWORD=$CLAVE_ENSAYO
db=$(docker run --rm -d --network none --tmpfs /var/lib/postgresql/data --tmpfs /corte \
    -e POSTGRES_PASSWORD -e POSTGRES_DB=ss14_ensayo postgres:15-alpine)
api=''
limpiar() {
    if [[ -n $api ]]; then docker stop "$api" >/dev/null || echo "Verificar el cierre de la API de ensayo." >&2; fi
    docker stop "$db" >/dev/null
}
trap limpiar EXIT
for i in {1..60}; do
    if docker exec "$db" pg_isready -q -h 127.0.0.1 -U postgres; then break; fi
    sleep 1
done
base=ss14_ensayo
comun=(--rm --network "container:$db" -e DATABASE_URL -e SECRET_KEY -e DEBUG=false
       -e SS_VIGILAR_PLAZOS=false -e SS5_MODO=apagado)
sql() {
    docker exec "$db" psql -XqAt -v ON_ERROR_STOP=1 -U postgres -d "$base" -c "$1"
}
dpp() {
    for tabla in sesiones movimientos_materiales movimientos_personal movimientos_visitantes puntos_control personal; do
        sql "SELECT to_jsonb(t)::text FROM $tabla t ORDER BY id"
    done | sha256sum
}
iniciar() {
    local imagen=$1
    DATABASE_URL="postgresql://postgres:$POSTGRES_PASSWORD@127.0.0.1:5432/$base"
    if [[ $base == ss14_retorno ]]; then
        # No migrar ni volver a sembrar el corte recuperado.
        docker run "${comun[@]}" "$imagen" alembic check
    else
        docker run "${comun[@]}" -e SISCAP_ADMIN_PASSWORD "$imagen" sh -ec \
            'alembic upgrade head && alembic check && python -m app.db.init_db'
    fi
    local uid_api
    uid_api=$(docker run --rm --network none "$imagen" id -u)
    api=$(docker run "${comun[@]}" -d --tmpfs "/app/uploads:uid=$uid_api,mode=0700" "$imagen")
}
probar() {
    docker exec -i -e CLAVE_ENSAYO -e "ARCHIVO=${archivo:-}" "$api" python - "$1" < operacion.py
    docker stop "$api" >/dev/null
    api=''
}
# Las únicas escrituras proceden del cliente de este ensayo. Los trabajadores están apagados.
echo '1/3 Generando turno DPP y archivo pendiente en la versión previa.'
iniciar "$anterior"
[[ $(sql "SELECT version_num FROM alembic_version") == 0005_cuentas ]]
# Se copia el archivo antes de detener la API porque los uploads están en memoria.
docker exec -i -e CLAVE_ENSAYO "$api" python - origen < operacion.py
archivo=$(sql "SELECT id FROM importaciones_pendientes")
[[ $archivo =~ ^[a-f0-9-]{36}$ ]]
docker exec "$api" tar czf - -C /app/uploads pending processed failed | docker exec -i "$db" sh -c 'cat >/corte/uploads.tgz'
docker stop "$api" >/dev/null
api=''
docker exec "$db" pg_dump -U postgres -Fc -f /corte/base.dump "$base"
docker exec "$db" sh -ec 'cd /corte && sha256sum base.dump uploads.tgz > manifiesto'
antes=$(dpp)
restaurar_archivos() {
    docker exec "$db" sh -ec 'cd /corte && sha256sum -c manifiesto'
    docker exec "$db" cat /corte/uploads.tgz | docker exec -i "$api" tar xzf - -C /app/uploads
}
echo '2/3 Migrando a la candidata y comprobando Sala y Central.'
inicio=$SECONDS
iniciar "$nueva"
[[ $(sql "SELECT version_num FROM alembic_version") == 0010_control_guardia ]]
restaurar_archivos
probar candidata
[[ $(dpp) == "$antes" && $(sql 'SELECT count(*) FROM ss_hallazgos') == 1 ]]
echo "Verificación de la candidata en $((SECONDS-inicio)) s."
echo '3/3 Recuperando el corte en otra base y una nueva carpeta de archivos.'
inicio=$SECONDS
base=ss14_retorno
docker exec "$db" sh -ec 'cd /corte && sha256sum -c manifiesto'
docker exec "$db" createdb -U postgres "$base"
docker exec "$db" pg_restore -U postgres --single-transaction --exit-on-error -d "$base" /corte/base.dump
[[ $(sql "SELECT version_num FROM alembic_version") == 0005_cuentas ]]
iniciar "$anterior"
restaurar_archivos
probar retorno
[[ $(dpp) == "$antes" && $(sql "SELECT to_regclass('ss_hallazgos') IS NULL") == t ]]
echo "3/3 ENSAYO FICTICIO CORRECTO. Retorno comprobado en $((SECONDS-inicio)) s."
