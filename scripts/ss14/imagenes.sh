#!/usr/bin/env bash
# Solo código versionado de las dos revisiones revisadas. No lee .env ni el directorio de datos.
set -euo pipefail
cd -- "$(dirname -- "$0")/../.."
anterior=632146ec59f5caf13c0140cea3c1803d098e7089
candidata=f271c5542672aaca5977764b93e64001b13eaf5f
motor=$(docker context inspect --format '{{(index .Endpoints "docker").Host}}')
[[ $motor == unix://* && ${DOCKER_HOST:-unix://} == unix://* ]] || { echo "Se requiere Docker local." >&2; exit 1; }
construir() {
    local commit=$1
    local -a opciones=()
    if [[ -r /etc/ssl/certs/ca-certificates.crt ]]; then
        opciones+=(--secret id=ca_bundle,src=/etc/ssl/certs/ca-certificates.crt)
    fi
    # La receta actual permite montar el certificado local solo durante pip.
    # Cada revisión aporta sus dependencias, modelo, migraciones y aplicación.
    git archive --add-file=backend/Dockerfile.prod "$commit:backend" app migrations alembic.ini requirements.txt |
        docker build -q "${opciones[@]}" --label "org.opencontainers.image.revision=$commit" -f Dockerfile.prod -
}
construir "$anterior"
construir "$candidata"
