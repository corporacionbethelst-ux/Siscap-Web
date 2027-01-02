"""Suscripciones personales y trazabilidad territorial para Central."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.cuentas import BD
from app.crud.auditoria import auditar
from app.models.ss import Salida, Suscripcion
from app.schemas.central import Motivo
from app.ss import canales, envios
from app.ss.permisos import GESTOR, SUPERVISOR, ahora, central, sala, utc


class Preferencia(Motivo):
    territorio_id: UUID
    canal: Literal["whatsapp", "correo"]
    avisos: Literal["todos", "urgentes", "ninguno"]
    guardias: bool = False
    frecuencia: Literal["nunca", "diario", "semanal", "mensual"]
    hora: str = Field(default="07:00", pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]$")
    dia: int = Field(default=0, ge=0, le=6)
    formato: Literal["pdf", "xlsx"] = "pdf"
    consentimiento: Literal[True]


class Decision(Motivo):
    resultado: Literal["aceptado", "fallido"]


def alcance(ctx):
    ctx.exigir(GESTOR, SUPERVISOR)
    return select(Suscripcion).where(
        Suscripcion.sala_id == ctx.sala,
        Suscripcion.usuario_id == ctx.usuario.id,
        Suscripcion.baja.is_(None),
        Suscripcion.territorio_id.in_(ctx.comunicar),
    )


def historial(ctx):
    ctx.exigir(GESTOR, SUPERVISOR)
    q = (
        select(Salida, Suscripcion)
        .join(Suscripcion, Suscripcion.id == Salida.suscripcion_id)
        .where(Salida.sala_id == ctx.sala, Suscripcion.territorio_id.in_(ctx.comunicar))
    )
    return q if ctx.usuario.rol == GESTOR else q.where(Salida.usuario_id == ctx.usuario.id)


def guardar(db, ctx, accion, id, datos):
    auditar(
        db,
        ctx.usuario,
        "SS_" + accion,
        [ctx.sala],
        datos.razon,
        datos={"id": id, **datos.model_dump(exclude={"razon"})},
    )
    db.commit()
    return {"id": id}


def rutas(dependencia):
    router = APIRouter(prefix="/comunicaciones")

    @router.get("")
    def panel(db: BD, ctx=Depends(dependencia), offset: int = Query(0, ge=0), incidencias: bool = False):
        personales = db.scalars(alcance(ctx).order_by(Suscripcion.creada.desc()))
        opciones = [
            dict(
                id=p.id,
                territorio_id=p.territorio_id,
                canal=p.canal,
                avisos=p.avisos,
                guardias=p.guardias,
                frecuencia=p.frecuencia,
                formato=p.formato,
                hora=p.hora,
                dia=p.dia,
                modo=p.modo,
            )
            for p in personales
        ]
        q = historial(ctx)
        if incidencias:
            q = q.where(Salida.estado.in_(("incierto", "fallido", "reintento")))
        filas = db.execute(q.order_by(Salida.creada.desc(), Salida.id).offset(offset).limit(21)).all()
        return dict(
            modo=canales.modo(),
            territorios=ctx.comunicar,
            exportar=ctx.comunicar & ctx.exportar,
            destinos={c: canales.mascara(canales.destino(ctx.usuario.id, c)) for c in ("correo", "whatsapp")}
            if ctx.comunicar
            else {},
            suscripciones=opciones,
            hay_mas=len(filas) > 20,
            envios=[
                dict(
                    id=s.id,
                    territorio_id=p.territorio_id,
                    canal=p.canal,
                    resumen=s.resumen,
                    estado=s.estado,
                    propio=s.usuario_id == ctx.usuario.id,
                    creada=utc(s.creada),
                    registro=s.registro,
                    siguiente=utc(s.proxima) if s.estado == "reintento" else None,
                )
                for s, p in filas[:20]
            ],
        )

    @router.post("", status_code=201)
    def alta(datos: Preferencia, db: BD, ctx=Depends(dependencia)):
        ctx.exigir(GESTOR, SUPERVISOR)
        ctx.territorio(datos.territorio_id)
        if datos.territorio_id not in ctx.comunicar or (
            datos.frecuencia != "nunca" and datos.territorio_id not in ctx.exportar
        ):
            raise HTTPException(403, "Falta permiso de comunicación o exportación en este territorio")
        valor = canales.destino(ctx.usuario.id, datos.canal)
        if not valor:
            raise HTTPException(409, "Canal o destino sin habilitar")
        if (not datos.guardias and datos.avisos == "ninguno" and datos.frecuencia == "nunca") or (
            datos.canal == "whatsapp" and datos.formato != "pdf"
        ):
            raise HTTPException(422, "Seleccione avisos o informes. WhatsApp solo admite PDF")
        p = Suscripcion(
            sala_id=ctx.sala,
            usuario_id=ctx.usuario.id,
            creada=ahora(),
            modo=canales.modo(),
            destino=canales.huella(valor),
            **datos.model_dump(exclude={"razon", "consentimiento"}),
        )
        db.add(p)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Ya tiene una suscripción para ese canal y territorio") from None
        return guardar(db, ctx, "SUSCRIBIR", p.id, datos)

    @router.post("/{pid}/baja")
    def baja(pid: UUID, datos: Motivo, db: BD, ctx=Depends(dependencia)):
        p = db.scalar(alcance(ctx).where(Suscripcion.id == pid).with_for_update())
        if not p:
            raise HTTPException(404, "Suscripción no disponible")
        envios.cancelar(db, p, ahora())
        return guardar(db, ctx, "BAJA", pid, datos)

    @router.post("/{pid}/simular")
    def simular(pid: UUID, datos: Motivo, db: BD, ctx=Depends(dependencia)):
        p = db.scalar(alcance(ctx).where(Suscripcion.id == pid).with_for_update())
        if not p or canales.modo() != "simulado" or p.frecuencia == "nunca" or not envios.autorizado(db, p):
            raise HTTPException(403, "Simulación no disponible")
        envios.programar(db, p, ahora(), True)
        return guardar(db, ctx, "SIMULAR", pid, datos)

    if dependencia == central:

        @router.post("/{sid}/conciliar")
        def conciliar(sid: UUID, datos: Decision, db: BD, ctx=Depends(central)):
            s = db.scalar(
                historial(ctx).where(Salida.id == sid, Salida.estado == "incierto").with_for_update(of=Salida)
            )
            if not s:
                raise HTTPException(409, "Envío no disponible para revisión")
            envios.anotar(s, datos.resultado, ahora(), manual=True)
            return guardar(db, ctx, "CONCILIAR", sid, datos)

    return router


operacion = rutas(sala)
monitor = rutas(central)
