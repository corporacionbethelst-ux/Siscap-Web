"""Coordinación entre Central y Sala. El historial de cada ciclo es la fuente de las solicitudes."""

from typing import Literal
from uuid import UUID

from fastapi import HTTPException, Query
from sqlalchemy import and_, case, extract, func, literal, select, union_all
from sqlalchemy.orm import aliased

from app.models.ss import Caso, Ciclo, Hallazgo, Historial
from app.ss import consultas, operacion
from app.ss.esquemas import Clave, Envio, Prioridad
from app.ss.permisos import GESTOR, SUPERVISOR, ahora, utc


class Acusar(Envio):
    accion: Literal["acusar"]


class Responder(Envio):
    accion: Literal["responder"]
    motivo: Clave


def filtros(
    territorio_id: UUID | None = None,
    tipo_id: UUID | None = None,
    prioridad: Prioridad | None = None,
    grupo: Literal[
        "activas", "sin_acuse", "recibidas", "respondidas", "finalizadas", "proximos", "vencidos"
    ] = "activas",
    minutos: Literal["5", "15", "30", "60"] = "15",
    offset: int = Query(0, ge=0, le=1000000),
):
    return territorio_id, tipo_id, prioridad, grupo, int(minutos), offset


def solicitudes(condiciones):
    acuse, respuesta = aliased(Historial), aliased(Historial)

    def vinculo(h, accion):
        return and_(
            h.sala_id == Historial.sala_id,
            h.caso_id == Historial.caso_id,
            h.ciclo_id == Historial.ciclo_id,
            h.accion == accion,
            h.cambio["solicitud_evento"].as_integer() == Historial.evento_id,
        )

    fase = case(
        (respuesta.id.is_not(None), "respondidas"),
        (Ciclo.cierre.is_not(None), "finalizadas"),
        (acuse.id.is_not(None), "recibidas"),
        else_="sin_acuse",
    ).label("fase")
    q = (
        select(Historial, Caso, Ciclo, acuse, respuesta, fase)
        .select_from(Historial)
        .join(Caso, Caso.id == Historial.caso_id)
        .join(Ciclo, Ciclo.id == Historial.ciclo_id)
        .outerjoin(acuse, vinculo(acuse, "acusar"))
        .outerjoin(respuesta, vinculo(respuesta, "responder"))
        .where(Historial.accion == "escalar", *condiciones)
    )
    return q, fase


def registrar(db, ctx, cid, sid, datos):
    ctx.exigir(SUPERVISOR)
    # La misma exclusión que usa el cierre evita respuestas simultáneas y cambios de ciclo.
    caso = operacion.buscar(db, ctx, Caso, cid, True)
    q, _ = solicitudes([Caso.id == cid, Historial.id == sid])
    fila = db.execute(q).one_or_none()
    if not fila:
        raise HTTPException(404, "Solicitud inexistente")
    solicitud, _, ciclo, _, _, fase = fila
    if fase != ("sin_acuse" if datos.accion == "acusar" else "recibidas"):
        raise HTTPException(409, "La solicitud cambió de estado. Actualice el seguimiento.")
    caso.revision += 1
    return operacion.registrar(
        db,
        ctx,
        datos.accion,
        caso=caso,
        ciclo=ciclo,
        motivo=getattr(datos, "motivo", None),
        solicitud_evento=solicitud.evento_id,
        revision=caso.revision,
    )


def plazos(condiciones):
    # El plazo de verificación comienza al recibir el reporte. Para los casos se usa el ciclo abierto.
    segundos = case({p: m * 60 for p, (m, _) in operacion.PLAZOS.items()}, value=Hallazgo.prioridad)
    limite = case((Ciclo.primera_atencion.is_(None), Ciclo.limite_atencion), else_=Ciclo.limite_resolucion)
    return union_all(
        select(
            Hallazgo.id.label("id"),
            Hallazgo.territorio_id.label("zona"),
            Hallazgo.tipo_id.label("tipo"),
            Hallazgo.prioridad.label("prioridad"),
            literal(None).label("codigo"),
            literal("Verificación").label("hito"),
            (extract("epoch", Hallazgo.recibido) + segundos).label("fin"),
        ).where(*condiciones(Hallazgo), Hallazgo.estado == "pendiente"),
        select(
            Caso.id,
            Caso.territorio_id,
            Caso.tipo_id,
            Caso.prioridad,
            Caso.codigo,
            case((Ciclo.primera_atencion.is_(None), "Primera atención"), else_="Resolución"),
            extract("epoch", limite),
        )
        .join(Ciclo, Ciclo.caso_id == Caso.id)
        .where(*condiciones(Caso), Ciclo.cierre.is_(None), Ciclo.resolucion.is_(None)),
    ).subquery()


def bandeja(db, ctx, f, *, resumen=False):
    ctx.exigir(SUPERVISOR, GESTOR)
    tid, tipo, prioridad, grupo, minutos, offset = f
    if tid:
        ctx.territorio(tid)

    def condiciones(modelo):
        xs = [modelo.sala_id == ctx.sala, modelo.territorio_id.in_([tid] if tid else ctx.zonas)]
        if tipo:
            xs.append(modelo.tipo_id == tipo)
        if prioridad:
            xs.append(modelo.prioridad == prioridad)
        return xs

    t = ahora().timestamp()
    limite = t + 60 * minutos
    eventos = plazos(condiciones)
    fin = eventos.c.fin
    proximos = fin.between(t, limite)
    q, fase = solicitudes(condiciones(Caso))
    grupos = ("sin_acuse", "recibidas", "respondidas", "finalizadas")
    totales = dict(
        db.execute(q.with_only_columns(*(func.count().filter(fase == g).label(g) for g in grupos))).mappings().one()
    )
    totales["activas"] = totales["sin_acuse"] + totales["recibidas"]
    totales["proximos"], totales["vencidos"] = db.execute(
        select(func.count().filter(proximos), func.count().filter(fin < t)).where(fin <= limite)
    ).one()
    if resumen:
        return totales
    items = []
    actores = set()
    if grupo in ("proximos", "vencidos"):
        filas = db.execute(
            select(eventos)
            .where(proximos if grupo == "proximos" else fin < t)
            .order_by(fin, eventos.c.id)
            .offset(offset)
            .limit(20)
        )
        for x in filas:
            items.append(
                dict(
                    id=x.id,
                    territorio_id=x.zona,
                    tipo_id=x.tipo,
                    prioridad=x.prioridad,
                    codigo=x.codigo,
                    hito=x.hito,
                    limite=float(x.fin) * 1000,
                )
            )
    else:
        q = q.where(fase.in_(grupos[:2]) if grupo == "activas" else fase == grupo)
        orden = Historial.evento_id if grupo in ("activas", "sin_acuse", "recibidas") else Historial.evento_id.desc()
        for h, c, ciclo, a, r, estado in db.execute(q.order_by(orden).offset(offset).limit(20)):
            pasos = []
            for paso in (h, a, r):
                if paso:
                    actores.add(paso.actor_id)
                    pasos.append(
                        dict(fecha=utc(paso.instante), autor=paso.actor_id, accion=paso.accion, nota=paso.motivo)
                    )
            items.append(
                dict(
                    id=h.id,
                    caso_id=c.id,
                    codigo=c.codigo,
                    territorio_id=c.territorio_id,
                    tipo_id=c.tipo_id,
                    prioridad=c.prioridad,
                    ciclo=ciclo.numero,
                    estado=estado,
                    pasos=pasos,
                )
            )
    return consultas.lectura(
        db,
        ctx,
        "SEGUIMIENTO",
        dict(totales=totales, items=items, ahora=t * 1000, nombres=consultas.nombres(db, actores) if actores else {}),
    )
