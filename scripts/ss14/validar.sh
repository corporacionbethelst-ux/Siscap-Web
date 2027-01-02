#!/usr/bin/env bash
# Un solo argumento, el manifiesto. No acepta URL, contenedor o destino.
set -euo pipefail
raiz=$(cd -- "$(dirname -- "$0")" && pwd)
if [[ $# != 1 || ! -f $1 ]]; then
    echo 'Ejecuta bash validar.sh seguido de la ruta del archivo checksums_FECHA_HORA.sha256.'
    exit 1
fi
if [[ -f $raiz/validar_copia.sh ]]; then
    [[ $(uname -m) == x86_64 ]] || { echo 'Este paquete requiere Linux x86_64.'; exit 1; }
    codigo="$raiz/validar_copia.sh"
else
    codigo="$raiz/../ss13/validar_copia.sh"
fi
bash "$codigo" --juego "$1"
