"""Consumidor de avisos confirmados y agenda de informes de Sala."""

import asyncio
import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from io import BytesIO
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import String, cast, func, select, text
from starlette.concurrency import run_in_threadpool

from app.core.security import validar_cuenta
from app.db.session import SessionLocal
from app.models.models import Usuario
from app.models.ss import (
    Acceso,
    Aviso,
    Caso,
    Hallazgo,
    Historial,
    HitoGuardia,
    Intento,
    Relevo,
    Salida,
    Suscripcion,
    Territorio,
)
from app.ss import analisis, avisos, balance_guardias, canales, informes
from app.ss.permisos import GESTOR, SUPERVISOR, ahora, resolver, utc, vigentes

PENDIENTES = ("pendiente", "reintento")


def anotar(s, estado, t, **datos):
    s.estado = estado
    s.registro = [*s.registro, dict(estado=estado, fecha=utc(t).isoformat(), **datos)]


def cancelar(db, p, t):
    p.baja = t
    for s in db.scalars(
        select(Salida).where(Salida.suscripcion_id == p.id, Salida.estado.in_(PENDIENTES)).with_for_update()
    ):
        anotar(s, "cancelado", t)


def autorizado(db, p):
    u = db.scalar(
        select(Usuario)
        .where(Usuario.id == p.usuario_id)
        .execution_options(identificar_usuario=True, populate_existing=True)
    )
    if p.baja or not u or u.temporal_hasta or u.rol not in (GESTOR, SUPERVISOR) or p.modo != canales.modo():
        return None
    try:
        validar_cuenta(db, u)
        ctx = resolver(db, u, u.rol == GESTOR)
    except HTTPException:
        return None
    # Una nueva concesión tras una revocación requiere nuevo consentimiento.
    necesarias = {"monitoreo" if u.rol == GESTOR else "gestion", "comunicar"}
    if p.frecuencia != "nunca":
        necesarias.add("exportar")
    permisos = set(
        db.scalars(
            select(Acceso.capacidad).where(
                Acceso.usuario_id == u.id,
                Acceso.sala_id == ctx.sala,
                Acceso.territorio_id == p.territorio_id,
                Acceso.desde <= p.creada,
                *vigentes(ahora()),
            )
        )
    )
    valor = canales.destino(u.id, p.canal)
    if (
        p.sala_id == ctx.sala
        and p.territorio_id in ctx.comunicar
        and necesarias <= permisos
        and valor
        and p.destino == canales.huella(valor)
    ):
        return ctx, valor
    return None


def nueva(p, t, clave, resumen, desde=None, hasta=None):
    return Salida(
        sala_id=p.sala_id,
        usuario_id=p.usuario_id,
        suscripcion_id=p.id,
        canal=p.canal,
        clave=clave,
        resumen=resumen,
        desde=desde,
        hasta=hasta,
        creada=t,
        proxima=t,
    )


def agenda(p, t, prueba=False):
    local = utc(t).astimezone(analisis.VE)
    semanal = p.frecuencia == "semanal"
    fecha = local.date()
    if not prueba:
        if local.time() < time.fromisoformat(p.hora):
            fecha -= timedelta(days=1)
        if semanal:
            fecha -= timedelta(days=(fecha.weekday() - p.dia) % 7)
    if p.frecuencia == "mensual":
        fecha = fecha.replace(day=1)
        fin = fecha - timedelta(days=1)
        turno = datetime.combine(fecha, time.fromisoformat(p.hora), analisis.VE)
        return turno.astimezone(UTC), str(fin.replace(day=1)), str(fin)
    turno = datetime.combine(fecha, time.fromisoformat(p.hora), analisis.VE)
    fin = fecha - timedelta(days=1 + (fecha.weekday() if semanal else 0))
    return turno.astimezone(UTC), str(fin - timedelta(days=6 if semanal else 0)), str(fin)


def programar(db, p, t, prueba=False):
    turno, desde, hasta = agenda(p, t, prueba)
    if not prueba and turno < utc(p.creada):
        return
    clave = f"{p.modo}:{p.frecuencia}:{p.territorio_id}:{hasta}" if not prueba else "prueba:" + str(uuid4())
    if db.scalar(
        select(Salida.id).where(
            Salida.sala_id == p.sala_id,
            Salida.usuario_id == p.usuario_id,
            Salida.canal == p.canal,
            Salida.clave == clave,
        )
    ):
        return
    zona = db.get(Territorio, p.territorio_id)
    periodo = desde if desde == hasta else f"{desde} al {hasta}"
    tipo = "Cumplimiento mensual de guardias" if p.frecuencia == "mensual" else f"Informe {p.frecuencia}"
    db.add(nueva(p, t, clave, f"{zona.codigo} · {tipo} · {periodo}", desde, hasta))


def captar(db, p, ctx, t):
    fecha = func.coalesce(Intento.fecha, Historial.instante)
    territorio = func.coalesce(Caso.territorio_id, Hallazgo.territorio_id)
    # El ID del aviso ya distingue destinatario y vencimientos de una misma acción.

    clave = "aviso:" + cast(Aviso.id, String)
    previa = (
        select(Salida.id)
        .where(
            Salida.sala_id == p.sala_id,
            Salida.usuario_id == p.usuario_id,
            Salida.canal == p.canal,
            Salida.clave == clave,
        )
        .exists()
    )
    q = avisos.propia(ctx).add_columns(clave).where(territorio == p.territorio_id, fecha >= p.creada, ~previa)
    if p.avisos == "urgentes":
        q = q.where((Aviso.canal != "interno") | (Historial.cambio["prioridad"].as_string() == "critica"))
    zona = db.get(Territorio, p.territorio_id)
    for a, h, codigo, _, _, k in db.execute(q.order_by(fecha, Aviso.id).limit(100)):
        referencia = codigo or "H-" + str(h.hallazgo_id)[:8].upper()
        accion = h.accion if a.canal == "interno" else a.canal
        prioridad = h.cambio.get("prioridad")
        detalle = {
            "reportar": "Nuevo hallazgo",
            "descartar": "Hallazgo descartado",
            "abrir": "Caso abierto",
            "asignar": "Responsable asignado",
            "verificar": "Verificación iniciada",
            "aceptar": "Atención iniciada",
            "resolver": "Caso resuelto",
            "cerrar": "Caso cerrado",
            "reabrir": "Caso reabierto",
            "escalar": "Caso escalado",
            "acusar": "Solicitud recibida en Sala",
            "responder": "Respuesta de Sala registrada",
            "vincular": "Hallazgo vinculado",
            "desvincular": "Hallazgo desvinculado",
            "venc_reporte": "verificación vencida",
            "venc_atencion": "atención vencida",
            "venc_resolucion": "resolución vencida",
        }.get(accion, accion)
        if prioridad in ("critica", "alta", "media", "baja"):
            detalle += " · Prioridad " + ("crítica" if prioridad == "critica" else prioridad)
        db.add(nueva(p, t, k, f"{zona.codigo} · {referencia} · {detalle}"))


def captar_guardias(db, p, ctx, t):
    etapa = "central" if ctx.usuario.rol == GESTOR else "supervision"
    q = (
        select(Relevo.id)
        .join(HitoGuardia, HitoGuardia.relevo_id == Relevo.id)
        .where(
            Relevo.sala_id == p.sala_id,
            Relevo.territorio_id == p.territorio_id,
            Relevo.recepcion.is_(None),
            HitoGuardia.etapa == etapa,
            HitoGuardia.fecha >= p.creada,
            HitoGuardia.fecha <= t,
        )
    )
    for rid in db.scalars(q):
        clave = f"guardia:{etapa}:{rid}"
        if db.scalar(
            select(Salida.id).filter_by(sala_id=p.sala_id, usuario_id=p.usuario_id, canal=p.canal, clave=clave)
        ):
            continue
        zona = db.get(Territorio, p.territorio_id)
        titulo = "Escalado a Central" if etapa == "central" else "Aviso a supervisión"
        db.add(nueva(p, t, clave, f"{zona.codigo} · RG-{str(rid)[:8].upper()} · Recepción demorada · {titulo}"))


def sigue_pendiente(db, s, p, ctx):
    _, etapa, rid = s.clave.split(":")
    esperada = "central" if ctx.usuario.rol == GESTOR else "supervision"
    return (
        p.guardias
        and etapa == esperada
        and db.scalar(
            select(Relevo.id).where(
                Relevo.id == UUID(rid),
                Relevo.sala_id == p.sala_id,
                Relevo.territorio_id == p.territorio_id,
                Relevo.recepcion.is_(None),
            )
        )
    )


def preparar(db, t):
    if canales.modo() == "apagado":
        return
    if db.get_bind().dialect.name == "postgresql" and not db.scalar(text("SELECT pg_try_advisory_xact_lock(847314,5)")):
        return
    for s in db.scalars(
        select(Salida).where(Salida.estado == "procesando", Salida.proxima <= t).with_for_update(skip_locked=True)
    ):
        anotar(s, "incierto", t)
    for p in db.scalars(select(Suscripcion).where(Suscripcion.baja.is_(None)).with_for_update(skip_locked=True)):
        acceso = autorizado(db, p)
        if not acceso:
            cancelar(db, p, t)
            continue
        if p.guardias:
            captar_guardias(db, p, acceso[0], t)
        if p.avisos != "ninguno":
            captar(db, p, acceso[0], t)
        if p.frecuencia != "nunca":
            programar(db, p, t)
    db.commit()


def adjunto(db, s, p, ctx):
    if p.frecuencia == "mensual":
        return balance_guardias.mensual(
            db, ctx, date.fromisoformat(s.desde), p.territorio_id, p.formato, programado=True
        )
    f = analisis.filtros(date.fromisoformat(s.desde), date.fromisoformat(s.hasta), p.territorio_id, responsable_id=None)
    datos = analisis.generar(db, ctx, f, True)
    buf = BytesIO()
    (informes.pdf if p.formato == "pdf" else informes.excel)(datos, buf)
    return f"Sala-{s.desde}-{s.hasta}.{p.formato}", buf.getvalue()


@dataclass(frozen=True)
class Mensaje:
    id: UUID
    canal: str
    resumen: str


def despachar(db, t):
    if canales.modo() == "apagado":
        return False
    s = db.scalar(
        select(Salida)
        .where(Salida.estado.in_(PENDIENTES), Salida.proxima <= t)
        .order_by(Salida.proxima, Salida.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if not s:
        db.rollback()
        return False
    sid = s.id
    numero = 1 + sum(r["estado"] == "procesando" for r in s.registro)
    anotar(s, "procesando", t, numero=numero)
    s.proxima = t + timedelta(minutes=10)
    db.commit()
    p = db.get(Suscripcion, s.suscripcion_id)
    archivo = None
    try:
        acceso = autorizado(db, p)
        if acceso and s.clave.startswith("guardia:") and not sigue_pendiente(db, s, p, acceso[0]):
            acceso = None
        if acceso and s.desde:
            archivo = adjunto(db, s, p, acceso[0])
            db.expire_all()
            acceso = autorizado(db, p)
        # Liberar la conexión antes de la E/S externa.
        mensaje = Mensaje(s.id, s.canal, s.resumen)
        db.rollback()
    except Exception:
        db.rollback()
        estado, referencia = "fallido", None
    else:
        if not acceso:
            estado, referencia = "cancelado", None
        else:
            estado, referencia = canales.enviar(mensaje, acceso[1], archivo)
    s = db.scalar(select(Salida).where(Salida.id == sid).with_for_update().execution_options(populate_existing=True))
    if s.estado == "procesando":
        if estado == "reintento":
            if numero >= 3:
                estado = "fallido"
            else:
                s.proxima = t + timedelta(minutes=1 if numero == 1 else 5)
        s.proveedor = referencia
        anotar(s, estado, ahora(), bytes_adjunto=len(archivo[1]) if archivo else 0)
    db.commit()
    return True


def ciclo():
    with SessionLocal() as db:
        preparar(db, ahora())
    for _ in range(25):
        with SessionLocal() as db:
            if not despachar(db, ahora()):
                break


async def vigilar():
    while True:
        try:
            await run_in_threadpool(ciclo)
        except Exception:
            logging.getLogger(__name__).error("No se completó el ciclo de comunicaciones de Sala")
        await asyncio.sleep(5)
