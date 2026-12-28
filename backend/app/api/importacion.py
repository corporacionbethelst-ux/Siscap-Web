"""
Endpoints REST para el sistema de importación masiva.
"""
import json
import logging
import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from app.core.import_engine import (
    TIPOS_IMPORTACION,
    mapear_columnas,
    obtener_tipos_disponibles,
    procesar_importacion,
    validar_columnas_requeridas,
)
from app.core.security import verify_admin
from app.core.upload_config import (
    get_upload_paths,
    validate_file_extension,
    validate_file_size,
)
from app.db.session import get_db
from app.models.models import ImportacionLog, ImportacionPendiente, Usuario
from app.schemas.importacion import (
    ImportacionLogResponse,
    PreviewFila,
    PreviewResponse,
    ResultadoImportacion,
    TipoImportacion,
    UploadResponse,
)
from app.utils.excel_parser import detectar_tipo_por_columnas, parse_excel_file

router = APIRouter(prefix="/api/importacion", tags=["Importación Masiva"])

logger = logging.getLogger(__name__)


def _ruta(pendiente: ImportacionPendiente) -> Path:
    # Ningún componente del directorio procede del nombre enviado por el cliente.
    return get_upload_paths()["pending"] / (str(pendiente.id) + Path(str(pendiente.nombre)).suffix.lower())


def _pendiente(db, usuario, archivo_id, *, bloquear=False):
    consulta = db.query(ImportacionPendiente).filter_by(
        id=archivo_id, usuario_id=usuario.id, departamento_id=usuario.departamento_id,
    )
    if bloquear:
        consulta = consulta.with_for_update()
    pendiente = consulta.first()
    if not pendiente or not _ruta(pendiente).is_file():
        raise HTTPException(status_code=404, detail="Archivo no encontrado o expirado")
    return pendiente


# ============================================================
# ENDPOINT: Subir archivo
# ============================================================
@router.post("/upload", response_model=UploadResponse)
async def upload_archivo(
    archivo: UploadFile = File(...),
    tipo_sugerido: str = Query(None, description="Tipo de importación sugerido"),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(verify_admin)
):
    """
    Sube un archivo Excel/CSV al servidor para su posterior procesamiento.
    """
    # Validar extensión
    nombre = Path((archivo.filename or "").replace(chr(92), "/")).name
    if not nombre or len(nombre) > 255 or chr(0) in nombre:
        raise HTTPException(400, "Nombre de archivo inválido")
    es_valido, error_msg = validate_file_extension(nombre)
    if not es_valido:
        raise HTTPException(status_code=400, detail=error_msg)

    # Leer contenido para validar tamaño
    contenido = await archivo.read()
    tamano_bytes = len(contenido)

    es_valido, error_msg = validate_file_size(tamano_bytes)
    if not es_valido:
        raise HTTPException(status_code=400, detail=error_msg)

    # Generar ID único para el archivo
    archivo_id = str(uuid.uuid4())

    # Guardar en carpeta pending
    pendiente = ImportacionPendiente(
        id=archivo_id, usuario_id=current_user.id, departamento_id=current_user.departamento_id,
        nombre=nombre, tamano_kb=tamano_bytes // 1024,
    )
    ruta_destino = _ruta(pendiente)
    with ruta_destino.open("xb") as f:
        try:
            f.write(contenido)
            f.flush()
            db.add(pendiente)
            db.commit()
        except Exception:
            db.rollback()
            ruta_destino.unlink(missing_ok=True)
            raise

    # Detectar tipo automáticamente si no se especificó
    tipo_detectado: str | None = tipo_sugerido
    if not tipo_detectado:
        try:
            columnas, _, _ = parse_excel_file(str(ruta_destino), max_preview=0)
            tipo_detectado = detectar_tipo_por_columnas(columnas)
        except Exception:
            tipo_detectado = None

    return UploadResponse(
        archivo_id=archivo_id,
        nombre_archivo=nombre,
        tamano_kb=tamano_bytes // 1024,
        tipo_detectado=tipo_detectado,
        mensaje="Archivo subido correctamente. Use /preview para ver el contenido."
    )


# ============================================================
# ENDPOINT: Preview del archivo
# ============================================================
@router.get("/preview/{archivo_id}", response_model=PreviewResponse)
def preview_archivo(
    archivo_id: str,
    tipo: str = Query(..., description="Tipo de importación"),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(verify_admin)
):
    """
    Muestra las primeras 10 filas del archivo para que el usuario confirme.
    """
    pendiente = _pendiente(db, current_user, archivo_id)

    if tipo not in TIPOS_IMPORTACION:
        raise HTTPException(status_code=400, detail=f"Tipo inválido: {tipo}")

    try:
        columnas, filas_preview, total_filas = parse_excel_file(str(_ruta(pendiente)), max_preview=10)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error al leer archivo: {e!s}") from e

    # Mapear columnas
    mapeo = mapear_columnas(columnas, tipo)
    es_valido, errores = validar_columnas_requeridas(mapeo, tipo)

    if not es_valido:
        raise HTTPException(status_code=400, detail={
            "mensaje": "El archivo no tiene las columnas requeridas",
            "errores": errores,
            "columnas_detectadas": columnas
        })

    # Convertir filas a PreviewFila
    filas_preview_obj = []
    for idx, fila in enumerate(filas_preview, start=2):
        # Validar fila
        fila_valida = True
        error_fila = None
        campo_clave = TIPOS_IMPORTACION[tipo]["columna_clave"]
        col_clave_archivo = mapeo.get(campo_clave)

        if col_clave_archivo and not fila.get(col_clave_archivo, "").strip():
            fila_valida = False
            error_fila = f"Campo clave '{campo_clave}' vacío"

        filas_preview_obj.append(PreviewFila(
            numero_fila=idx,
            datos=fila,
            es_valida=fila_valida,
            error=error_fila
        ))

    advertencias = []
    if total_filas > 1000:
        advertencias.append(f"Archivo grande: {total_filas} filas. El procesamiento puede tardar.")

    return PreviewResponse(
        archivo_id=archivo_id,
        nombre_archivo=pendiente.nombre,
        tipo_importacion=tipo,
        total_filas=total_filas,
        filas_preview=filas_preview_obj,
        columnas_detectadas=columnas,
        advertencias=advertencias
    )


# ============================================================
# ENDPOINT: Procesar importación
# ============================================================
@router.post("/procesar/{archivo_id}", response_model=ResultadoImportacion)
def procesar_archivo(
    archivo_id: str,
    tipo: str = Query(..., description="Tipo de importación"),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(verify_admin)
):
    """
    Confirma y procesa el archivo, ejecutando UPSERT en la base de datos.
    """
    if tipo not in TIPOS_IMPORTACION:
        raise HTTPException(status_code=400, detail=f"Tipo inválido: {tipo}")

    pendiente = _pendiente(db, current_user, archivo_id, bloquear=True)
    ruta_archivo = str(_ruta(pendiente))

    try:
        # Leer todas las filas
        columnas, filas, _total_filas = parse_excel_file(ruta_archivo, max_preview=0)

        # Mapear columnas
        mapeo = mapear_columnas(columnas, tipo)
        es_valido, errores = validar_columnas_requeridas(mapeo, tipo)

        if not es_valido:
            raise HTTPException(status_code=400, detail={
                "mensaje": "Columnas requeridas no encontradas",
                "errores": errores
            })

        # Consumir en la misma transacción que el primer lote. Otra confirmación
        # espera el bloqueo y después de confirmar ya no encontrará el pendiente.
        db.delete(pendiente)
        db.flush()
        log = procesar_importacion(
            db=db,
            tipo=tipo,
            filas=filas,
            mapeo=mapeo,
            usuario_id=current_user.id,
            usuario_nombre=current_user.nombre_completo,
            nombre_archivo=pendiente.nombre,
            ruta_archivo=ruta_archivo,
            tamano_kb=pendiente.tamano_kb
        )

        # Mover archivo según resultado
        paths = get_upload_paths()
        destino = paths["processed"] if log.estado in ["COMPLETADO", "PARCIAL"] else paths["failed"]
        ruta_final = str(destino / Path(ruta_archivo).name)
        try:
            shutil.move(ruta_archivo, ruta_final)
        except OSError:
            # Los datos ya fueron confirmados. No pedir que se reimporte el lote.
            logger.exception("No se pudo archivar la importación %s", log.id)
        else:
            log.ruta_archivo = ruta_final
            db.commit()

        return ResultadoImportacion(
            log_id=log.id,
            nombre_archivo=log.nombre_archivo,
            tipo_importacion=log.tipo_importacion,
            total_filas=log.total_filas,
            insertados=log.insertados,
            actualizados=log.actualizados,
            omitidos=log.omitidos,
            errores=log.errores,
            estado=log.estado,
            detalles_error=json.loads(log.detalles_error) if log.detalles_error else [],
            tiempo_procesamiento_seg=log.tiempo_procesamiento_seg
        )

    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        logger.exception("Error de procesamiento de la carga %s", archivo_id)
        raise HTTPException(500, "No se pudo procesar el archivo. Revise el historial antes de reintentar.") from exc


# ============================================================
# ENDPOINT: Historial de importaciones
# ============================================================
@router.get("/historial", response_model=list[ImportacionLogResponse])
def listar_historial(
    limit: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(verify_admin)
):
    """Lista las importaciones realizadas, más recientes primero."""
    logs = db.query(ImportacionLog).order_by(ImportacionLog.fecha_importacion.desc()).limit(limit).all()
    return logs


# ============================================================
# ENDPOINT: Detalle de una importación
# ============================================================
@router.get("/detalle/{log_id}")
def obtener_detalle(
    log_id: int,
    db: Session = Depends(get_db),
    current_user: Usuario = Depends(verify_admin)
):
    """Obtiene el detalle completo de una importación, incluyendo errores."""
    log = db.query(ImportacionLog).filter(ImportacionLog.id == log_id).first()
    if not log:
        raise HTTPException(status_code=404, detail="Importación no encontrada")

    detalles = __import__("json").loads(log.detalles_error) if log.detalles_error else []

    return {
        "id": log.id,
        "nombre_archivo": log.nombre_archivo,
        "tipo_importacion": log.tipo_importacion,
        "usuario_nombre": log.usuario_nombre,
        "fecha_importacion": log.fecha_importacion.isoformat() if log.fecha_importacion else None,
        "total_filas": log.total_filas,
        "insertados": log.insertados,
        "actualizados": log.actualizados,
        "omitidos": log.omitidos,
        "errores": log.errores,
        "estado": log.estado,
        "detalles_error": detalles,
        "tiempo_procesamiento_seg": log.tiempo_procesamiento_seg
    }


# ============================================================
# ENDPOINT: Tipos disponibles
# ============================================================
@router.get("/tipos", response_model=list[TipoImportacion])
def listar_tipos(current_user: Usuario = Depends(verify_admin)):
    """Lista todos los tipos de importación disponibles."""
    return obtener_tipos_disponibles()
