"""Fotografías de intervención. La API nunca sirve directorios ni acepta rutas de archivo."""

import base64
import hashlib
from io import BytesIO
from uuid import uuid4

from fastapi import HTTPException, Response
from PIL import Image, ImageOps
from sqlalchemy import select

from app.crud.auditoria import auditar
from app.models.ss import Archivo, Caso, Ciclo, Evidencia, Hallazgo, Respuesta
from app.ss.permisos import ahora


def limpiar(texto):
    try:
        original = base64.b64decode(texto, validate=True)
        with Image.open(BytesIO(original), formats=["JPEG", "PNG", "WEBP"]) as imagen:
            if imagen.width * imagen.height > 12_000_000 or getattr(imagen, "is_animated", False):
                raise HTTPException(422, "La imagen debe ser estática de hasta 12 megapíxeles")
            imagen.thumbnail((1920, 1920))
            foto = ImageOps.exif_transpose(imagen).convert("RGB")
            foto.info.clear()
            salida = BytesIO()
            foto.save(salida, format="JPEG", quality=88)
            return salida.getvalue()
    except (ValueError, OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise HTTPException(422, "Fotografía dañada o de formato incompatible") from exc


def guardar(db, ctx, fotos, *, hallazgo=None, respuesta=None):
    if not fotos:
        return
    db.flush()
    for foto in fotos:
        contenido = limpiar(foto)
        evidencia = Evidencia(
            sala_id=ctx.sala,
            autor_id=ctx.usuario.id,
            clave_privada=uuid4().hex,
            hallazgo_id=hallazgo.id if hallazgo else None,
            respuesta_id=respuesta.id if respuesta else None,
            huella=hashlib.sha256(contenido).hexdigest(),
            tipo="image/jpeg",
            bytes=len(contenido),
            fecha=ahora(),
        )
        db.add(evidencia)
        db.flush()
        db.add(Archivo(evidencia_id=evidencia.id, contenido=contenido))


def adjuntar(db, ctx, tid, hallazgos, respuestas):
    """Los identificadores de los padres provienen del expediente ya autorizado."""
    padres = {x["id"]: x for x in [*hallazgos, *respuestas]}
    consulta = (
        select(Evidencia)
        .where(
            Evidencia.sala_id == ctx.sala,
            Evidencia.hallazgo_id.in_([x["id"] for x in hallazgos])
            | Evidencia.respuesta_id.in_([x["id"] for x in respuestas]),
        )
        .order_by(Evidencia.fecha)
    )
    for foto in db.scalars(consulta):
        padre = padres[foto.hallazgo_id or foto.respuesta_id]
        if tid in ctx.evidencias or foto.autor_id == ctx.usuario.id:
            padre.setdefault("evidencias", []).append(dict(id=foto.id, bytes=foto.bytes))
        else:
            padre["evidencias_restringidas"] = True


def consultar(db, ctx, eid):
    consulta = (
        select(Evidencia)
        .outerjoin(Hallazgo, Hallazgo.id == Evidencia.hallazgo_id)
        .outerjoin(Respuesta, Respuesta.id == Evidencia.respuesta_id)
        .outerjoin(Ciclo, Ciclo.id == Respuesta.ciclo_id)
        .outerjoin(Caso, Caso.id == Ciclo.caso_id)
        .where(
            Evidencia.id == eid,
            Evidencia.sala_id == ctx.sala,
            (Hallazgo.territorio_id.in_(ctx.zonas) | Caso.territorio_id.in_(ctx.zonas)),
            (
                Hallazgo.territorio_id.in_(ctx.evidencias)
                | Caso.territorio_id.in_(ctx.evidencias)
                | (Evidencia.autor_id == ctx.usuario.id)
            ),
        )
    )
    foto = db.scalar(consulta)
    archivo = db.get(Archivo, eid) if foto else None
    if not archivo:
        raise HTTPException(404, "Evidencia inexistente")
    contenido = archivo.contenido
    if hashlib.sha256(contenido).hexdigest() != foto.huella:
        raise HTTPException(409, "No se pudo verificar la fotografía")
    auditar(db, ctx.usuario, "SS_VER_FOTO", [ctx.sala], "Consulta privada", lectura=True, datos={"evidencia": str(eid)})
    db.commit()
    return Response(
        contenido,
        media_type="image/jpeg",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )
