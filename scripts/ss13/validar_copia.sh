#!/usr/bin/env bash
# Nunca usa el Compose activo, sus montajes, usuarios, contraseñas ni su base de datos.
set -Eeuo pipefail
umask 077
inicio=$SECONDS
fallar() { echo "DETENIDO. $*" >&2; exit 1; }
trap 'if (( BASH_SUBSHELL == 0 )); then fallar "No se completó la etapa $etapa. No autorizar el cambio."; fi' ERR
etapa=preparacion
raiz=$(cd -- "$(dirname -- "$0")" && pwd)
manifiesto=''
if [[ $# == 2 && $1 == --juego ]]; then
    manifiesto=$2
    bash "$raiz/verificar_respaldo.sh" "$manifiesto"
    nombre=${manifiesto##*/}
    sello=${nombre#checksums_}
    sello=${sello%.sha256}
    carpeta=$(dirname -- "$manifiesto")
    adjuntos="$carpeta/siscap_uploads_$sello.tar.gz"
    set -- "$carpeta/siscap_db_$sello.dump"
fi
[[ $# == 1 && -f $1 && -r $1 ]] || fallar 'Uso: bash validar_copia.sh "/ruta/a/copia.dump"'
[[ $(head -c 5 -- "$1") == PGDMP ]] || fallar 'Se requiere un respaldo Custom de PostgreSQL (PGDMP).'
contexto=$(docker context inspect --format '{{(index .Endpoints "docker").Host}}')
[[ $contexto == unix://* && ${DOCKER_HOST:-unix://} == unix://* ]] || fallar 'Se requiere Docker local.'
if [[ -f $raiz/Dockerfile.ss14 && -d $raiz/wheels ]]; then
    imagen=$(tar -C "$raiz" -cf - Dockerfile.ss14 backend/app backend/migrations backend/alembic.ini backend/requirements.txt wheels |
        docker build -q -f Dockerfile.ss14 -)
elif [[ -f $raiz/ensayo.py && -d $raiz/wheels ]]; then
    # Lista explícita de archivos para que ningún respaldo viaje al constructor.
    imagen=$(tar -C "$raiz" -cf - Dockerfile backend/app backend/migrations backend/alembic.ini backend/requirements.txt wheels web ensayo.py | docker build -q -)
else
    # Permite usar las CA del sistema en redes con proxy TLS sin deshabilitar la validación.
    opciones=()
    if [[ -r /etc/ssl/certs/ca-certificates.crt ]]; then
        opciones+=(--secret id=ca_bundle,src=/etc/ssl/certs/ca-certificates.crt)
    fi
    imagen=$(tar -C "$raiz/../../backend" --exclude=__pycache__ -cf - Dockerfile.prod requirements.txt app migrations alembic.ini | docker build -q "${opciones[@]}" -f Dockerfile.prod -)
fi
[[ $imagen == sha256:* ]] || fallar 'No se pudo crear la imagen local de validación.'
export POSTGRES_PASSWORD SECRET_KEY
POSTGRES_PASSWORD=$(openssl rand -hex 24)
SECRET_KEY=$(openssl rand -hex 32)
clave=$(openssl rand -hex 24)
etapa=postgresql
db=$(docker run --rm -d --network none --tmpfs /var/lib/postgresql/data:rw,nosuid,nodev,noexec \
    -e POSTGRES_PASSWORD postgres:15-alpine)
trap 'docker stop "$db" >/dev/null || echo "Compruebe la limpieza del contenedor efímero $db" >&2' EXIT
for i in {1..60}; do
    if docker exec "$db" pg_isready -h 127.0.0.1 -U postgres >/dev/null; then break; fi
    sleep 1
done
docker exec -i "$db" psql -Xq -U postgres -v ON_ERROR_STOP=1 <<<"CREATE ROLE ensayo LOGIN PASSWORD '$clave' NOSUPERUSER NOCREATEDB NOCREATEROLE;"
sql() {
    docker exec -i "$db" psql -XqAt -v ON_ERROR_STOP=1 -U ensayo -d "$@" 2>/dev/null
}
migrar() {
    local base=$1
    shift
    DATABASE_URL="postgresql://ensayo:$clave@127.0.0.1:5432/$base" \
    docker run --rm --network "container:$db" -e DATABASE_URL -e SECRET_KEY -e ENVIRONMENT=test \
        -e DEBUG=false -e SS5_MODO=apagado -e SS_VIGILAR_PLAZOS=false "$imagen" python -m alembic "$@" >/dev/null 2>&1
}
restaurar() {
    docker exec "$db" createdb -U postgres -O ensayo -T template0 "$1"
    docker exec -i "$db" pg_restore -Fc -U ensayo -d "$1" --single-transaction --exit-on-error \
        --no-owner --no-privileges --no-tablespaces --no-subscriptions --no-publications 2>/dev/null
}
estructura() {
    docker exec "$db" pg_dump -U ensayo -d "$1" --schema-only --no-owner --no-privileges --exclude-table=alembic_version |
        sed -E '/^--/d; /^\\/d; /^$/d; /^SET /d' | sha256sum
}
# Huellas por fila ordenadas en PostgreSQL. Ningún valor de negocio se guarda en disco.
huella() {
    sql "$1" -v conjunto="$2" -v quitar="$quitar" <<'SQL' | sha256sum
BEGIN READ ONLY;
SELECT format('SELECT %L; SELECT encode(sha256(convert_to((to_jsonb(t) - %L::text[])::text, ''UTF8'')), ''hex'') FROM public.%I t ORDER BY 1', tablename, :'quitar', tablename)
FROM pg_tables WHERE schemaname='public' AND (:'conjunto'='todo' OR tablename IN
('movimientos_personal','movimientos_visitantes','movimientos_materiales','sesiones')) ORDER BY tablename
\gexec
COMMIT;
SQL
}
etapa=restauracion
echo '1/4 Restaurando en memoria sin red externa, sin puertos y sin iniciar la aplicación.'
restaurar ss13_copia < "$1"
quitar='{}'
inicial=$(huella ss13_copia todo)
esquema=$(estructura ss13_copia)
version=''
if [[ $(sql ss13_copia -c "SELECT to_regclass('public.alembic_version') IS NOT NULL") == t ]]; then
    version=$(sql ss13_copia -c 'SELECT version_num FROM public.alembic_version')
fi
etapa=identificacion
case "$version" in
    '')
        docker exec "$db" createdb -U postgres -O ensayo -T template0 referencia
        migrar referencia upgrade 0001_siscap_v6
        referencia=$(estructura referencia)
        [[ $referencia == "$esquema" ]] || fallar 'La estructura no corresponde exactamente a v6.'
        migrar ss13_copia stamp 0001_siscap_v6 ;;
    0001_siscap_v6|0002_departamentos|0003_central|0004_pendientes|0005_cuentas|0006_sala|0007_fotos_ss|0008_envios_ss|0009_relevos_ss|0010_control_guardia) ;;
    *) fallar 'Revisión desconocida o múltiple.' ;;
esac
echo "2/4 Origen ${version:-v6 sin versión comprobada}. Migrando la copia."
if [[ -z $version || $version == 0001_siscap_v6 ]]; then quitar='{departamento_id,punto_control_id}'; fi
antes=$(huella ss13_copia dpp)
etapa=migracion
migrar ss13_copia upgrade head
migrar ss13_copia check
etapa=integridad
despues=$(huella ss13_copia dpp)
[[ $antes == "$despues" ]] || fallar 'Variaron las sesiones o los movimientos.'
revision=$(sql ss13_copia -c 'SELECT version_num FROM alembic_version')
[[ $revision == 0010_control_guardia ]] || fallar 'La revisión no es SS-13.'
errores=$(sql ss13_copia <<'SQL'
SELECT count(*) FROM ss_evidencias e FULL JOIN ss_archivos a ON a.evidencia_id=e.id
WHERE e.id IS NULL OR a.contenido IS NULL OR octet_length(a.contenido)<>e.bytes OR encode(sha256(a.contenido),'hex')<>e.huella;
SQL
)
[[ $errores == 0 ]] || fallar 'Hay evidencias incompletas o dañadas.'
if [[ -n $manifiesto ]]; then
    etapa=secuencias
    # Los identificadores seriales crecientes deben poder avanzar sin reutilizar datos.
    secuencias=$(sql ss13_copia <<'SQL'
BEGIN READ ONLY;
SELECT format('SELECT COALESCE((SELECT max(%I) FROM public.%I) < (SELECT last_value::numeric + CASE WHEN is_called THEN %s ELSE 0 END FROM %s), true)',
              a.attname, c.relname, s.seqincrement, s.seqrelid::regclass)
FROM pg_class c JOIN pg_attribute a ON a.attrelid=c.oid
JOIN pg_sequence s ON s.seqrelid=pg_get_serial_sequence(format('public.%I', c.relname), a.attname)::regclass
WHERE c.relnamespace='public'::regnamespace AND c.relkind='r'
AND a.attnum>0 AND NOT a.attisdropped AND s.seqincrement>0
\gexec
COMMIT;
SQL
)
    [[ -n $secuencias && -z $(grep -vx t <<<"$secuencias" || true) ]] || fallar 'Revisar secuencias antes de abrir escrituras.'
    etapa=adjuntos
    lector="$raiz/../ss14/adjuntos.py"
    if [[ -f $raiz/Dockerfile.ss14 ]]; then lector="$raiz/adjuntos.py"; fi
    # Enviar solo la referencia relativa y el tamaño. Solo se escribe en tmpfs.
    referencias=$(sql ss13_copia <<'SQL'
SELECT CASE WHEN count(*)=count(DISTINCT ruta) THEN coalesce(json_object_agg(ruta, kb), '{}'::json)
            ELSE 'null'::json END FROM (
    SELECT 'pending/' || id || lower(substring(nombre from '[.][a-zA-Z0-9]+$')) AS ruta, tamano_kb AS kb
    FROM importaciones_pendientes
    UNION ALL
    SELECT CASE WHEN estado IN ('COMPLETADO','PARCIAL') THEN 'processed/' ELSE 'failed/' END
           || regexp_replace(ruta_archivo, '^.*/', ''), tamano_archivo_kb
    FROM importacion_logs
) archivos;
SQL
)
    codigo=$(cat "$lector")
    { printf '%s\n' "$referencias"; cat -- "$adjuntos"; } |
        docker run --network none --rm -i --read-only --tmpfs /tmp:mode=1777,nosuid,nodev,noexec \
        --cap-drop ALL --security-opt no-new-privileges "$imagen" python -B -c "$codigo"
fi
echo '3/4 Esquema, sesiones, movimientos y evidencias correctos. Ensayando retorno.'
etapa=retorno
restaurar ss13_retorno < "$1"
quitar='{}'
retorno=$(huella ss13_retorno todo)
estructura_retorno=$(estructura ss13_retorno)
[[ $retorno == "$inicial" && $esquema == "$estructura_retorno" ]] || fallar 'No coincide la segunda restauración.'
if [[ -n $manifiesto ]]; then
    bash "$raiz/verificar_respaldo.sh" "$manifiesto"
    echo "SS-14 · Secuencias y archivos externos verificados en la copia."
fi
echo "4/4 ENSAYO CORRECTO. Revisión $revision en $((SECONDS-inicio)) s. Retorno lógico verificado en otra base."
