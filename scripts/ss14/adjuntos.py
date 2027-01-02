"""Comprueba el tar de backup.sh en un contenedor sin red ni volúmenes del host."""

import hashlib
import json
import sys
import tarfile
from pathlib import Path, PurePosixPath


def verificar(entrada, destino):
    # Se recibe una sola línea JSON de la COPIA. Las rutas de la BD no se usan para escribir.
    esperados = json.loads(entrada.readline())
    pendientes = {k: v for k, v in esperados.items() if k.startswith("pending/")}
    vistos = set()
    carpetas = {"uploads", "uploads/processed", "uploads/failed", "uploads/pending"}
    total = 0
    with tarfile.open(fileobj=entrada, mode="r|gz") as tar:
        for item in tar:
            nombre = item.name
            ruta = PurePosixPath(nombre)
            if (
                nombre in vistos
                or nombre != ruta.as_posix()
                or ".." in ruta.parts
                or "\\" in nombre
            ):
                raise ValueError("Nombre duplicado o no válido")
            vistos.add(nombre)
            if item.isdir() and nombre in carpetas:
                continue
            if (
                not item.isfile()
                or item.issparse()
                or len(ruta.parts) != 3
                or ruta.parent.as_posix() not in carpetas
                or item.size < 0
            ):
                raise ValueError("Tipo o ubicación no admitidos")
            clave = ruta.relative_to("uploads").as_posix()
            if clave.startswith("pending/") and clave not in pendientes:
                raise ValueError("Archivo pendiente sin registro")
            if clave in esperados and esperados.pop(clave) != item.size // 1024:
                raise ValueError("Tamaño distinto")
            # Recrear cada archivo por separado y volver a leerlo, sin extraer rutas o permisos del tar.
            copia = destino / "ensayo"
            huella = hashlib.sha256()
            with tar.extractfile(item) as origen, copia.open("xb") as salida:
                while bloque := origen.read(65536):
                    huella.update(bloque)
                    salida.write(bloque)
            with copia.open("rb") as f:
                if (
                    copia.stat().st_size != item.size
                    or hashlib.file_digest(f, "sha256").digest() != huella.digest()
                ):
                    raise ValueError("No se pudo recuperar el archivo")
            copia.unlink()
            total += 1
    if not carpetas <= vistos or esperados:
        raise ValueError("El respaldo está incompleto")
    return total, len(pendientes)


if __name__ == "__main__":
    try:
        n, p = verificar(sys.stdin.buffer, Path("/tmp"))
    except Exception:  # noqa: BLE001 - No revelar nombres de archivos ni información del respaldo.
        sys.exit(
            "DETENIDO. Archivo incompleto, incompatible o inconsistente con las importaciones."
        )
    print(
        f"Archivos recuperados individualmente en memoria: {n}. Importaciones pendientes: {p}."
    )
    if p:
        sys.exit(
            "DETENIDO. Conciliar las importaciones pendientes antes de programar la ventana."
        )
