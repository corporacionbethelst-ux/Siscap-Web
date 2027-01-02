"""Partes de guardia. Los dos cortes se forman en el servidor, sin tocar turnos ni expedientes."""

import hashlib
import json
from datetime import timedelta
from typing import Literal
from uuid import UUID, uuid4

from fastapi import HTTPException, Query
from pydantic import Field
from sqlalchemy import func, literal, select, union_all

from app.crud.auditoria import auditar
from app.models.ss import Caso, Ciclo, Hallazgo, Relevo, Territorio
from app.ss import consultas, operacion, plazo_guardia, seguimiento
from app.ss.esquemas import Clave, Envio
from app.ss.permisos import GESTOR, SUPERVISOR, ahora, utc


class Recepcion(Envio):
    version: str = Field(pattern="^[0-9a-f]{64}$")
    nota: str = Field(default="", max_length=500)


class Entrega(Recepcion):
    territorio_id: UUID
    nota: Clave


def parte(db, ctx, tid, instante):
    ctx.territorio(tid)

    def zona(modelo):
        return [modelo.sala_id == ctx.sala, modelo.territorio_id == tid]

    # Una sola sentencia para que un reporte recién vinculado no se cuente a la vez como pendiente y caso.
    q, fase = seguimiento.solicitudes(zona(Caso))
    solicitudes = (
        q.with_only_columns(
            Caso.id.label("cid"),
            func.count().label("activas"),
            func.count().filter(fase == "sin_acuse").label("sin_acuse"),
        )
        .where(fase.in_(["sin_acuse", "recibidas"]))
        .group_by(Caso.id)
        .subquery()
    )
    casos = (
        select(
            Caso.id,
            Caso.codigo,
            Caso.estado,
            Caso.tipo_id,
            Caso.prioridad,
            Caso.revision,
            Ciclo.primera_atencion,
            Ciclo.limite_atencion,
            Ciclo.limite_resolucion,
            solicitudes.c.activas,
            solicitudes.c.sin_acuse,
        )
        .join(Ciclo, Ciclo.caso_id == Caso.id)
        .outerjoin(solicitudes, solicitudes.c.cid == Caso.id)
        .where(*zona(Caso), Caso.estado != "cerrado", Ciclo.cierre.is_(None))
    )
    pendientes = select(
        Hallazgo.id,
        literal(None),
        Hallazgo.estado,
        Hallazgo.tipo_id,
        Hallazgo.prioridad,
        literal(None),
        literal(None),
        Hallazgo.recibido,
        literal(None),
        literal(0),
        literal(0),
    ).where(*zona(Hallazgo), Hallazgo.estado == "pendiente")
    filas = []
    for x in db.execute(union_all(casos, pendientes)):
        if not x.codigo:
            hito = "Verificación"
            limite = utc(x.limite_atencion) + timedelta(minutes=operacion.PLAZOS[x.prioridad][0])
        elif x.estado == "resuelto":
            hito, limite = "Validar cierre", None
        elif x.primera_atencion:
            hito, limite = "Resolución", utc(x.limite_resolucion)
        else:
            hito, limite = "Primera atención", utc(x.limite_atencion)
        filas.append(
            dict(
                id=str(x.id),
                caso=bool(x.codigo),
                codigo=x.codigo or "H-" + str(x.id)[:8].upper(),
                tipo_id=str(x.tipo_id),
                estado=x.estado,
                revision=x.revision,
                prioridad=x.prioridad,
                hito=hito,
                limite=limite.isoformat() if limite else None,
                vencido=bool(limite and limite < instante),
                solicitudes=x.activas or 0,
                sin_acuse=x.sin_acuse or 0,
            )
        )
    filas.sort(key=lambda x: (x["prioridad"] != "critica", not x["vencido"], x["limite"] or "Z", x["id"]))
    totales = dict(
        casos=sum(x["caso"] for x in filas),
        hallazgos=sum(not x["caso"] for x in filas),
        criticos=sum(x["prioridad"] == "critica" for x in filas),
        vencidos=sum(x["vencido"] for x in filas),
        solicitudes=sum(x["solicitudes"] for x in filas),
        sin_acuse=sum(x["sin_acuse"] for x in filas),
    )
    version = hashlib.sha256(json.dumps([str(tid), filas], sort_keys=True).encode()).hexdigest()
    return dict(items=filas, totales=totales, version=version)


def comprobar(db, ctx, tid, t, datos):
    actual = parte(db, ctx, tid, t)
    if actual["version"] != datos.version:
        raise HTTPException(409, "El parte cambió. Revisa las novedades antes de confirmar.")
    return actual


def registrar(db, ctx, rid, tid, accion):
    evento = auditar(
        db,
        ctx.usuario,
        "SS_" + accion,
        [ctx.sala],
        "Relevo de guardia de Sala",
        datos=dict(relevo_id=rid, territorio_id=tid),
    )
    db.flush()
    return evento.id


def entregar(db, ctx, datos):
    tid = datos.territorio_id
    ctx.territorio(tid)
    # Serializar entregas del territorio. El índice parcial también protege escrituras simultáneas.
    db.execute(select(Territorio.id).where(Territorio.id == tid).with_for_update())
    if db.scalar(select(Relevo.id).where(Relevo.territorio_id == tid, Relevo.recepcion.is_(None))):
        raise HTTPException(409, "Ya hay un relevo pendiente de recepción en este territorio.")
    t = ahora()
    corte = comprobar(db, ctx, tid, t, datos)
    corte["plazo"] = plazo_guardia.vigente(db, tid)
    rid = uuid4()
    db.add(
        Relevo(
            id=rid,
            sala_id=ctx.sala,
            territorio_id=tid,
            saliente_id=ctx.usuario.id,
            entrega=t,
            nota=datos.nota,
            parte=corte,
            evento_entrega=registrar(db, ctx, rid, tid, "ENTREGAR_GUARDIA"),
        )
    )
    return dict(id=rid, territorio_id=tid, entrega=t)


def recibir(db, ctx, rid, datos):
    r = operacion.buscar(db, ctx, Relevo, rid, True)
    if r.saliente_id == ctx.usuario.id:
        raise HTTPException(403, "La recepción corresponde a otro supervisor del territorio.")
    if r.recepcion:
        raise HTTPException(409, "Otro supervisor ya confirmó la recepción.")
    t = ahora()
    corte = comprobar(db, ctx, r.territorio_id, t, datos)
    if plazo_guardia.registrar_niveles(db, r, t) and len(datos.nota.strip()) < 8:
        raise HTTPException(422, "Justifica la recepción tardía con al menos 8 caracteres.")
    r.evento_recepcion = registrar(db, ctx, rid, r.territorio_id, "RECIBIR_GUARDIA")
    r.entrante_id = ctx.usuario.id
    r.recepcion = t
    r.respuesta = datos.nota or None
    r.al_recibir = corte
    return dict(id=rid, territorio_id=r.territorio_id, recepcion=t)


def filtros(
    territorio_id: UUID | None = None,
    estado: Literal["todos", "pendientes", "recibidos"] = "todos",
    offset: int = Query(0, ge=0, le=1000000),
):
    return territorio_id, estado, offset


def ficha(r, ctx, personas, instante):
    return dict(
        id=r.id,
        territorio_id=r.territorio_id,
        entrega=utc(r.entrega),
        saliente=personas.get(r.saliente_id),
        entrante=personas.get(r.entrante_id),
        recepcion=utc(r.recepcion) if r.recepcion else None,
        puede_recibir=ctx.usuario.rol == SUPERVISOR and not r.recepcion and ctx.usuario.id != r.saliente_id,
        totales=r.parte["totales"],
        tiempo=plazo_guardia.medir(r.entrega, r.recepcion, instante, r.parte.get("plazo")),
    )


def lista(db, ctx, f):
    ctx.exigir(SUPERVISOR, GESTOR)
    tid, estado, offset = f
    if tid:
        ctx.territorio(tid)
    q = select(Relevo).where(Relevo.sala_id == ctx.sala, Relevo.territorio_id.in_([tid] if tid else ctx.zonas))
    if estado != "todos":
        q = q.where(Relevo.recepcion.is_(None) if estado == "pendientes" else Relevo.recepcion.is_not(None))
    instante = ahora()
    registros = db.scalars(
        q.order_by(Relevo.recepcion.is_not(None), Relevo.entrega.desc(), Relevo.id).offset(offset).limit(11)
    ).all()
    personas = consultas.nombres(db, {uid for r in registros for uid in (r.saliente_id, r.entrante_id) if uid})
    return consultas.lectura(
        db,
        ctx,
        "LISTAR_RELEVOS",
        dict(items=[ficha(r, ctx, personas, instante) for r in registros[:10]], hay_mas=len(registros) > 10),
    )


def detalle(db, ctx, rid):
    ctx.exigir(SUPERVISOR, GESTOR)
    r = operacion.buscar(db, ctx, Relevo, rid)
    personas = consultas.nombres(db, {r.saliente_id, r.entrante_id} - {None})
    datos = ficha(r, ctx, personas, ahora())
    hitos = plazo_guardia.historial(db, r.id)
    autores = consultas.nombres(db, {h.actor_id for h in hitos if h.actor_id})
    datos.update(
        puede_verificar=ctx.usuario.rol == GESTOR and r.territorio_id in ctx.escalar,
        hitos=[dict(etapa=h.etapa, fecha=utc(h.fecha), texto=h.texto, actor=autores.get(h.actor_id)) for h in hitos],
        nota=r.nota,
        respuesta=r.respuesta,
        parte={k: v for k, v in r.parte.items() if k != "plazo"},
        comparacion=r.al_recibir if r.recepcion else parte(db, ctx, r.territorio_id, ahora()),
    )
    return consultas.lectura(db, ctx, "VER_RELEVO", datos)
