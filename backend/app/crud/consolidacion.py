"""Consultas de Central. El número de consultas no depende del número de áreas."""

from dataclasses import asdict, dataclass
from datetime import date

from fastapi import HTTPException
from sqlalchemy import func, literal, select, union_all

from app.crud.auditoria import auditar
from app.models.models import (
    Departamento,
    Evento,
    EventoDepartamento,
    MovimientoMaterial,
    MovimientoPersonal,
    MovimientoVisitante,
    PuntoControl,
    Sesion,
    Zona,
)


@dataclass(frozen=True)
class Filtros:
    departamentos: tuple[int, ...]
    zona_id: int | None
    punto_id: int | None
    desde: date
    hasta: date

    def condiciones(self):
        condiciones = [Sesion.departamento_id.in_(self.departamentos)]
        if self.zona_id is not None:
            condiciones.append(PuntoControl.zona_id == self.zona_id)
        if self.punto_id is not None:
            condiciones.append(Sesion.punto_control_id == self.punto_id)
        return condiciones


def filtrar(db, ids, zona_id, punto_id, desde, hasta, *, auditoria=False):
    fin = hasta or date.today()
    inicio = desde or fin
    if inicio > fin or (fin - inicio).days >= 366:
        raise HTTPException(422, "El período debe comprender entre 1 y 366 días")
    consulta = select(Departamento.id)
    if not auditoria:
        consulta = consulta.where(Departamento.tipo == "operativo")
    if ids:
        consulta = consulta.where(Departamento.id.in_(ids))
    areas = set(db.scalars(consulta))
    if ids and set(ids) != areas:
        raise HTTPException(404, "Departamento fuera del ámbito de consulta")
    if zona_id is not None:
        zona = db.get(Zona, zona_id)
        if not zona or zona.departamento_id not in areas:
            raise HTTPException(404, "Zona fuera del ámbito solicitado")
        areas = {zona.departamento_id}
    if punto_id is not None:
        punto = db.get(PuntoControl, punto_id)
        if not punto or punto.departamento_id not in areas or (zona_id is not None and punto.zona_id != zona_id):
            raise HTTPException(404, "Punto fuera del ámbito solicitado")
        areas = {punto.departamento_id}
    return Filtros(tuple(sorted(areas)), zona_id, punto_id, inicio, fin)


def registrar_consulta(db, actor, filtros, accion, razon, **info):
    auditar(db, actor, accion, filtros.departamentos, razon, lectura=True, datos={**asdict(filtros), **info})
    db.commit()


def _movimientos(f):
    partes = []
    for modelo, tipo, detalle in (
        (MovimientoPersonal, "PERSONAL", MovimientoPersonal.nombres),
        (MovimientoMaterial, "MATERIALES", MovimientoMaterial.descripcion),
        (MovimientoVisitante, "VISITANTES", MovimientoVisitante.nombres),
    ):
        partes.append(
            select(
                modelo.id,
                modelo.departamento_id,
                modelo.sesion_id,
                modelo.fecha,
                modelo.hora,
                modelo.tipo_movimiento.label("movimiento"),
                literal(tipo).label("tipo"),
                detalle.label("detalle"),
                Sesion.punto_control_id,
                Sesion.punto_control,
                PuntoControl.zona_id,
                Sesion.zona,
            )
            .select_from(modelo)
            .join(Sesion, Sesion.id == modelo.sesion_id)
            .join(PuntoControl, PuntoControl.id == Sesion.punto_control_id)
            .where(
                modelo.departamento_id.in_(f.departamentos), modelo.fecha.between(f.desde, f.hasta), *f.condiciones()
            )
        )
    return union_all(*partes).subquery()


def movimientos(db, f, limite, offset=0):
    m = _movimientos(f)
    stmt = (
        select(m, Departamento.codigo.label("departamento"))
        .join(Departamento, Departamento.id == m.c.departamento_id)
        .order_by(m.c.fecha.desc(), m.c.hora.desc(), m.c.tipo, m.c.id.desc())
        .limit(limite)
        .offset(offset)
    )
    return [dict(r) for r in db.execute(stmt).mappings()]


def sesiones_activas(f):
    return (
        select(
            Sesion.id,
            Sesion.departamento_id,
            Sesion.punto_control_id,
            Sesion.punto_control,
            Sesion.zona,
            Sesion.turno_codigo,
            Sesion.hora_inicio,
            Sesion.usuario_nombre,
        )
        .join(PuntoControl, PuntoControl.id == Sesion.punto_control_id)
        .where(*f.condiciones(), Sesion.estado == "ACTIVA")
    )


def _eventos(f):
    stmt = (
        select(
            Evento.id,
            Evento.fecha,
            Evento.hora,
            Evento.sesion_id,
            Evento.actor_id,
            Evento.usuario,
            Evento.accion,
            Evento.tipo_evento,
            Evento.razon,
            Evento.detalle,
            EventoDepartamento.departamento_id,
        )
        .join(EventoDepartamento, EventoDepartamento.evento_id == Evento.id)
        .where(EventoDepartamento.departamento_id.in_(f.departamentos), Evento.fecha.between(f.desde, f.hasta))
    )
    if f.zona_id is not None or f.punto_id is not None:
        stmt = (
            stmt.join(Sesion, Sesion.id == Evento.sesion_id)
            .join(PuntoControl, PuntoControl.id == Sesion.punto_control_id)
            .where(*f.condiciones())
        )
    return stmt


def eventos(db, f, limite, offset, auditoria, hasta_id=None):
    stmt = _eventos(f)
    if hasta_id is not None:
        # Las propias lecturas se auditan. Mantener estable el inicio al paginar.
        stmt = stmt.where(Evento.id <= hasta_id)
    if not auditoria:
        stmt = stmt.where(Evento.tipo_evento == "SEGURIDAD")
    stmt = stmt.order_by(Evento.id.desc(), EventoDepartamento.departamento_id).limit(limite).offset(offset)
    return [dict(r) for r in db.execute(stmt).mappings()]


def resumen(db, f):
    activos = sesiones_activas(f).subquery()
    turnos = (
        select(activos.c.departamento_id, func.count().label("activos")).group_by(activos.c.departamento_id).subquery()
    )
    alertas = _eventos(f).where(Evento.tipo_evento == "SEGURIDAD").subquery()
    criticos = (
        select(alertas.c.departamento_id, func.count().label("cantidad")).group_by(alertas.c.departamento_id).subquery()
    )
    m = _movimientos(f).c
    volumen = (
        select(
            m.departamento_id,
            func.count().label("movimientos"),
            func.count().filter(m.movimiento == "ENTRADA").label("entradas"),
            func.count().filter(m.movimiento == "SALIDA").label("salidas"),
            *(func.count().filter(m.tipo == t).label(t.lower()) for t in ("PERSONAL", "MATERIALES", "VISITANTES")),
        )
        .group_by(m.departamento_id)
        .subquery()
    )
    stmt = (
        select(
            Departamento.id,
            Departamento.codigo,
            Departamento.nombre,
            Departamento.estado,
            func.coalesce(turnos.c.activos, 0).label("turnos_activos"),
            func.coalesce(criticos.c.cantidad, 0).label("eventos_criticos"),
            *(
                func.coalesce(volumen.c[n], 0).label(n)
                for n in ("movimientos", "entradas", "salidas", "personal", "materiales", "visitantes")
            ),
        )
        .outerjoin(turnos, turnos.c.departamento_id == Departamento.id)
        .outerjoin(criticos, criticos.c.departamento_id == Departamento.id)
        .outerjoin(volumen, volumen.c.departamento_id == Departamento.id)
        .where(Departamento.id.in_(f.departamentos))
        .order_by(Departamento.orden, Departamento.id)
    )
    filas = [dict(r) for r in db.execute(stmt).mappings()]
    return {
        "desde": f.desde,
        "hasta": f.hasta,
        "departamentos": filas,
        "totales": {
            k: sum(r[k] for r in filas)
            for k in ("turnos_activos", "movimientos", "entradas", "salidas", "eventos_criticos")
        },
    }


def tendencias(db, f):
    m = _movimientos(f).c
    stmt = (
        select(
            m.departamento_id,
            m.fecha,
            func.count().label("movimientos"),
            func.count().filter(m.movimiento == "ENTRADA").label("entradas"),
            func.count().filter(m.movimiento == "SALIDA").label("salidas"),
        )
        .group_by(m.departamento_id, m.fecha)
        .order_by(m.fecha, m.departamento_id)
    )
    return [dict(r) for r in db.execute(stmt).mappings()]
