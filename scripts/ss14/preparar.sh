#!/usr/bin/env bash
# Genera el código candidato sin leer archivos locales de configuración ni iniciar servicios.
set -euo pipefail
umask 077
cd -- "$(dirname -- "$0")/../.."
ref=f271c5542672aaca5977764b93e64001b13eaf5f
salida=$(mktemp -d "${TMPDIR:-/tmp}/siscap-ss14.XXXXXXXX")
archivo="SISCAP_Candidata_${ref:0:7}.tar.gz"
rutas=(docker-compose.production.yml nginx/nginx.conf nginx/ssl/.gitkeep
       backend/{app,migrations,requirements.txt,alembic.ini,Dockerfile.prod,.dockerignore}
       frontend/{src,assets,tests,index.html,Dockerfile.prod,.dockerignore,nginx.conf,package.json,package-lock.json,postcss.config.js,tailwind.config.js,tsconfig.json,tsconfig.node.json,vite.config.ts})
git archive --prefix="SISCAP-${ref:0:7}/" "$ref" -- "${rutas[@]}" | gzip -n > "$salida/$archivo"
(
    cd "$salida"
    tar tzf "$archivo" > contenido.txt
    if grep -Ei '(^|/)([.]env|uploads/|Datos/)|[.](key|pem|dump|sql|xlsx|backup)$' contenido.txt; then
        echo "Contenido inesperado. No usar este paquete." >&2
        exit 1
    fi
    sha256sum "$archivo" > "$archivo.sha256"
    sha256sum --check "$archivo.sha256"
)
printf 'Fuente de la candidata %s en %s\n' "$ref" "$salida"
