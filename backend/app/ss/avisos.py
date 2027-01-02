"""El vencimiento se comunica sin modificar el caso ni imputar acciones a usuarios."""

import asyncio
import logging
from collections import defaultdict
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import and_, func, or_, select, text
from starlette.concurrency import run_in_threadpool

from app.core.security import GESTOR
from app.crud.auditoria import auditar
from app.db.session import SessionLocal
from app.models.models import Departamento, Usuario
from app.models.ss import Acceso, Aviso, Caso, Ciclo, Hallazgo, Historial, Intento, Territorio
from app.ss import plazo_guardia, seguimiento
from app.ss.operacion import PLAZOS
from app.ss.permisos import OPERADOR, SUPERVISOR, ahora, destinatario_habilitado, utc, vigentes


def procesar(db):
    # Un trabajador por base. La clave de ss_avisos deduplica por hito y destinatario.
    if db.get_bind().dialect.name == "postgresql" and not db.scalar(text("SELECT pg_try_advisory_xact_lock(847314,4)")):
        return 0
    t = ahora()
    destinos = defaultdict(set)
    q = (
        select(Acceso.sala_id, Acceso.territorio_id, Acceso.usuario_id)
        .join(Usuario, Usuario.id == Acceso.usuario_id)
        .join(Territorio, Territorio.id == Acceso.territorio_id)
        .join(Departamento, Departamento.id == Acceso.sala_id)
        .where(
            Departamento.codigo == "SS",
            Departamento.estado == "activo",
            Territorio.activo.is_(True),
            Departamento.tipo == "observacion",
            destinatario_habilitado(),
            *vigentes(t),
        )
        .execution_options(identificar_usuario=True)
    )
    for sid, tid, uid in db.execute(q):
        destinos[sid, tid].add(uid)
    if not destinos:
        return 0
    hitos = []
    vencido = or_(
        *(and_(Hallazgo.prioridad == p, Hallazgo.recibido < t - timedelta(minutes=m)) for p, (m, _) in PLAZOS.items())
    )
    for sid, tid, hid in db.execute(
        select(Hallazgo.sala_id, Hallazgo.territorio_id, Historial.id)
        .join(Historial, Historial.hallazgo_id == Hallazgo.id)
        .where(Hallazgo.estado == "pendiente", Historial.accion == "reportar", vencido)
    ):
        hitos.append((sid, tid, hid, "venc_reporte"))
    ciclos = (
        select(Caso.sala_id, Caso.territorio_id, Historial.id, Ciclo)
        .join(Ciclo, Ciclo.caso_id == Caso.id)
        .join(Historial, Historial.ciclo_id == Ciclo.id)
        .where(
            Historial.accion.in_(("abrir", "reabrir")),
            Ciclo.cierre.is_(None),
            Ciclo.resolucion.is_(None),
            or_(and_(Ciclo.primera_atencion.is_(None), Ciclo.limite_atencion < t), Ciclo.limite_resolucion < t),
        )
    )
    for sid, tid, hid, c in db.execute(ciclos):
        if not c.primera_atencion and utc(c.limite_atencion) < t:
            hitos.append((sid, tid, hid, "venc_atencion"))
        if utc(c.limite_resolucion) < t:
            hitos.append((sid, tid, hid, "venc_resolucion"))
    total = 0
    for inicio in range(0, len(hitos), 500):
        grupo = hitos[inicio : inicio + 500]
        entregados = set(
            db.execute(
                select(Aviso.historial_id, Aviso.destinatario_id, Aviso.canal).where(
                    Aviso.historial_id.in_([x[2] for x in grupo]), Aviso.canal != "interno"
                )
            ).all()
        )
        nuevos = []
        for sid, tid, hid, hito in grupo:
            for uid in destinos[sid, tid]:
                if (hid, uid, hito) not in entregados:
                    nuevos.append(Aviso(sala_id=sid, historial_id=hid, destinatario_id=uid, canal=hito))
        db.add_all(nuevos)
        db.flush()
        db.add_all(
            [Intento(sala_id=a.sala_id, aviso_id=a.id, numero=1, fecha=t, resultado="escalado_interno") for a in nuevos]
        )
        total += len(nuevos)
    db.commit()
    return total


def revisar():
    # Una transacción fallida de relevos no debe bloquear las alertas de casos.
    try:
        with SessionLocal() as db:
            plazo_guardia.revisar(db, ahora())
    except Exception:
        logging.getLogger(__name__).error("Falló la revisión de relevos de Sala")
    with SessionLocal() as db:
        procesar(db)


async def vigilar():
    while True:
        try:
            await run_in_threadpool(revisar)
        except Exception:
            logging.getLogger(__name__).exception("No se completó la revisión de plazos de Sala")
        await asyncio.sleep(15)


def propia(ctx):
    ctx.exigir(GESTOR, SUPERVISOR, OPERADOR)
    return (
        select(
            Aviso,
            Historial,
            Caso.codigo,
            func.coalesce(Intento.fecha, Historial.instante).label("fecha"),
            func.coalesce(Caso.territorio_id, Hallazgo.territorio_id).label("territorio"),
        )
        .join(Historial, Historial.id == Aviso.historial_id)
        .outerjoin(Caso, Caso.id == Historial.caso_id)
        .outerjoin(Hallazgo, Hallazgo.id == Historial.hallazgo_id)
        .outerjoin(Intento, and_(Intento.aviso_id == Aviso.id, Intento.numero == 1))
        .where(
            Aviso.sala_id == ctx.sala,
            Aviso.destinatario_id == ctx.usuario.id,
            func.coalesce(Caso.territorio_id, Hallazgo.territorio_id).in_(ctx.zonas),
        )
    )


def listar(db, ctx, leidos, offset):
    q = propia(ctx)
    sin_leer = q.where(Aviso.acuse.is_(None))
    total = db.scalar(select(func.count()).select_from(sin_leer.subquery()))
    if not leidos:
        q = sin_leer
    filas = db.execute(q.order_by(text("fecha DESC"), Aviso.id).limit(21).offset(offset)).all()
    items = [
        dict(
            id=a.id,
            accion=a.canal if a.canal != "interno" else h.accion,
            fecha=utc(fecha),
            territorio_id=tid,
            codigo=codigo or "H-" + str(h.hallazgo_id)[:8].upper(),
            caso_id=h.caso_id,
            hallazgo_id=h.hallazgo_id,
            urgente=a.canal != "interno" or h.cambio.get("prioridad") == "critica",
            leido=a.acuse is not None,
        )
        for a, h, codigo, fecha, tid in filas[:20]
    ]
    resultado = dict(pendientes=total, items=items, hay_mas=len(filas) > 20)
    if ctx.usuario.rol in (GESTOR, SUPERVISOR):
        resultado.update(plazo_guardia.resumen(db, ctx))
        resultado["seguimiento"] = seguimiento.bandeja(db, ctx, (None, None, None, "activas", 15, 0), resumen=True)
    return resultado


def leer(db, ctx, aid):
    a = db.scalar(propia(ctx).where(Aviso.id == aid).with_for_update(of=Aviso))
    if not a:
        raise HTTPException(404, "Aviso no disponible")
    if not a.acuse:
        a.acuse = ahora()
        a.estado = "leido"
        auditar(db, ctx.usuario, "SS_ACUSE", [ctx.sala], "Lectura de aviso", lectura=True, datos={"aviso": a.id})
        db.commit()
    return {"leido": True}
