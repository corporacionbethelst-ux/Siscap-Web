"""Confirmaciones de WhatsApp Cloud API. Descartar el contenido de los mensajes entrantes."""

import hmac
import json

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy import select

from app.api.cuentas import BD
from app.models.ss import Salida
from app.ss import canales, envios
from app.ss.permisos import ahora

router = APIRouter(prefix="/api/ss/whatsapp")
ESTADOS = {"sent": "aceptado", "delivered": "entregado", "read": "leido", "failed": "fallido"}


def activo():
    if canales.modo() != "real" or not all(
        canales.config(k) for k in ("META_VERIFICACION", "META_SECRET", "META_TELEFONO_ID")
    ):
        raise HTTPException(404)


@router.get("/webhook", response_class=PlainTextResponse)
def verificar(request: Request):
    activo()
    q = request.query_params
    if q.get("hub.mode") != "subscribe" or not hmac.compare_digest(
        q.get("hub.verify_token", "").encode(), canales.config("META_VERIFICACION").encode()
    ):
        raise HTTPException(403)
    return q.get("hub.challenge", "")


async def autenticar(request: Request):
    activo()
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 1048576:
            raise HTTPException(413)
        raw.extend(chunk)
    firma = "sha256=" + hmac.digest(canales.config("META_SECRET").encode(), raw, "sha256").hex()
    if not hmac.compare_digest(request.headers.get("X-Hub-Signature-256", "").encode(), firma.encode()):
        raise HTTPException(403)
    try:
        cuerpo = json.loads(raw)
        return [
            s
            for e in cuerpo.get("entry", [])
            for c in e.get("changes", [])
            if c.get("field") == "messages"
            and c["value"]["metadata"]["phone_number_id"] == canales.config("META_TELEFONO_ID")
            for s in c["value"].get("statuses", [])
            if isinstance(s, dict)
        ]
    except (ValueError, TypeError, AttributeError, KeyError):
        raise HTTPException(400) from None


@router.post("/webhook")
def confirmar(db: BD, estados=Depends(autenticar)):
    for item in estados:
        ref = item.get("id")
        estado = ESTADOS.get(str(item.get("status")))
        if not estado or not isinstance(ref, str) or not ref:
            continue
        s = db.scalar(select(Salida).where(Salida.canal == "whatsapp", Salida.proveedor == ref).with_for_update())
        if not s and item.get("biz_opaque_callback_data"):
            from uuid import UUID

            try:
                sid = UUID(str(item["biz_opaque_callback_data"]))
            except ValueError:
                continue
            s = db.scalar(
                select(Salida)
                .where(
                    Salida.id == sid,
                    Salida.canal == "whatsapp",
                    Salida.proveedor.is_(None),
                    Salida.estado.in_(("incierto", "procesando", "aceptado")),
                )
                .with_for_update()
            )
            if s:
                s.proveedor = ref
        if s and (
            s.estado in ("incierto", "procesando")
            or (s.estado == "aceptado" and estado != "aceptado")
            or (s.estado == "entregado" and estado == "leido")
        ):
            envios.anotar(s, estado, ahora())
            db.flush()
    db.commit()
    return {"ok": True}
