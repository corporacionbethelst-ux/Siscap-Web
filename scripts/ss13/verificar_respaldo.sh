#!/usr/bin/env bash
# Comprueba los dos archivos de backup.sh sin confiar en rutas registradas en otro equipo.
set -euo pipefail
fallar() { echo "DETENIDO. $*" >&2; exit 1; }
[[ $# == 1 && -f $1 && ${1##*/} =~ ^checksums_([0-9]{8}_[0-9]{6})\.sha256$ ]] ||
    fallar 'Indique el archivo checksums_FECHA_HORA.sha256 de backup.sh.'
sello=${BASH_REMATCH[1]}
carpeta=$(dirname -- "$1")
base="siscap_db_$sello.dump"
archivos="siscap_uploads_$sello.tar.gz"
declare -A sumas=()
while read -r suma ruta; do
    nombre=${ruta##*/}
    [[ $suma =~ ^[a-f0-9]{64}$ && ( $nombre == "$base" || $nombre == "$archivos" ) ]] ||
        fallar 'El manifiesto no corresponde al juego de respaldo.'
    [[ -z ${sumas[$nombre]:-} ]] || fallar 'Entrada repetida en el manifiesto.'
    sumas[$nombre]=$suma
done < "$1"
for elemento in "$base" "$archivos"; do
    ruta="$carpeta/$elemento"
    [[ -f $ruta && ! -L $ruta ]] || fallar 'Falta un archivo regular del juego de respaldo.'
    actual=$(sha256sum < "$ruta")
    [[ ${actual%% *} == "${sumas[$elemento]:-}" ]] || fallar 'Una suma no coincide. No restaurar.'
done
[[ $(head -c 5 -- "$carpeta/$base") == PGDMP ]] || fallar 'El archivo no es un respaldo Custom.'
tar -tzf "$carpeta/$archivos" >/dev/null 2>&1 || fallar 'No se pudo leer el archivo de adjuntos.'
echo 'INTEGRIDAD CORRECTA. Coinciden ambas sumas y el archivo de adjuntos es legible.'
