"""Índice histórico de Sala. Los términos de búsqueda viajan en el cuerpo de la petición."""

from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import String, cast, func, literal, or_, select, union_all
from sqlalchemy.orm import aliased

from app.models.ss import Caso, Ciclo, Hallazgo
from app.ss import analisis, consultas
from app.ss.esquemas import Prioridad
from app.ss.permisos import GESTOR, OPERADOR, SUPERVISOR, ahora, utc

PAGINA = 20


class Busqueda(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    desde: date
    hasta: date
    territorio_id: UUID | None = None
    tipo_id: UUID | None = None
    prioridad: Prioridad | None = None
    responsable_id: int | None = Field(None, ge=1, le=2147483647)
    texto: str = Field("", max_length=80, pattern=r"^[^\x00]*$")
    clase: Literal["todos", "casos", "hallazgos"] = "todos"
    estado: (
        Literal[
            "pendiente",
            "vinculado",
            "descartado",
            "reportado",
            "en_verificacion",
            "en_atencion",
            "resuelto",
            "cerrado",
            "resueltos",
            "reincidentes",
            "atendidos",
            "en_plazo",
            "fuera_plazo",
        ]
        | None
    ) = None
    offset: int = Field(0, ge=0, le=2147483647)


def indicador(db, estado):
    if estado == "resueltos":
        return Caso.estado.in_(("resuelto", "cerrado"))
    if estado == "reincidentes":
        previo = aliased(Caso)
        # Ventana de SS-4, también para cierres anteriores al período del filtro.
        limite = Caso.creado - timedelta(days=30)
        if db.get_bind().dialect.name == "sqlite":
            limite = func.datetime(Caso.creado, "-30 days").concat(func.substr(Caso.creado, 20))
        return (
            select(Ciclo.id)
            .join(previo, previo.id == Ciclo.caso_id)
            .where(
                previo.sala_id == Caso.sala_id,
                previo.territorio_id == Caso.territorio_id,
                previo.tipo_id == Caso.tipo_id,
                Ciclo.cierre.between(limite, Caso.creado),
            )
            .exists()
        )
    if estado in ("atendidos", "en_plazo", "fuera_plazo"):
        ciclos = select(Ciclo.id).where(Ciclo.caso_id == Caso.id, Ciclo.primera_atencion.is_not(None))
        if estado == "en_plazo":
            ciclos = ciclos.where(Ciclo.primera_atencion <= Ciclo.limite_atencion)
        if estado == "fuera_plazo":
            ciclos = ciclos.where(Ciclo.primera_atencion > Ciclo.limite_atencion)
        return ciclos.exists()
    return Caso.estado == estado


def buscar(db, ctx, f):
    ctx.exigir(GESTOR, SUPERVISOR, OPERADOR)
    if f.responsable_id:
        ctx.exigir(GESTOR, SUPERVISOR)
    if f.territorio_id:
        ctx.territorio(f.territorio_id)
    zonas = [f.territorio_id] if f.territorio_id else ctx.zonas
    analisis.filtros(f.desde, f.hasta, responsable_id=f.responsable_id)
    inicio = datetime.combine(f.desde, time.min, analisis.VE).astimezone(UTC)
    fin = datetime.combine(f.hasta, time.min, analisis.VE).astimezone(UTC) + timedelta(days=1)

    def condiciones(m, fecha):
        xs = [m.sala_id == ctx.sala, m.territorio_id.in_(zonas), fecha >= inicio, fecha < fin]
        if f.tipo_id:
            xs.append(m.tipo_id == f.tipo_id)
        if f.prioridad:
            xs.append(m.prioridad == f.prioridad)
        return xs

    def comunes(m):
        return m.id, m.territorio_id, m.tipo_id, m.estado, m.prioridad

    # El vínculo es de muchos a uno. No multiplicar casos por número de reportes o ciclos.
    ultimo = analisis.ultimo_responsable()
    casos = select(
        literal("casos").label("clase"),
        *comunes(Caso),
        Caso.creado.label("fecha"),
        Caso.id.label("caso_id"),
        Caso.codigo,
        Caso.titulo,
        ultimo.label("responsable"),
    ).where(*condiciones(Caso, Caso.creado))
    reportes = (
        select(
            literal("hallazgos").label("clase"),
            *comunes(Hallazgo),
            Hallazgo.recibido.label("fecha"),
            Hallazgo.caso_id,
            Caso.codigo,
            Caso.titulo,
            ultimo.label("responsable"),
        )
        .select_from(Hallazgo)
        .outerjoin(Caso, Caso.id == Hallazgo.caso_id)
        .where(*condiciones(Hallazgo, Hallazgo.recibido))
    )

    if f.estado:
        casos = casos.where(indicador(db, f.estado))
        reportes = reportes.where(Hallazgo.estado == f.estado)
    if f.texto:
        titulo = [col.icontains(f.texto, autoescape=True) for col in (Caso.titulo, Caso.codigo)]
        casos = casos.where(or_(*titulo))
        texto = [col.icontains(f.texto, autoescape=True) for col in (Hallazgo.relato, Hallazgo.ubicacion)]
        if f.texto.upper().startswith("H-") and len(f.texto) > 2:
            texto.append(cast(Hallazgo.id, String).startswith(f.texto[2:].lower(), autoescape=True))
        reportes = reportes.where(or_(*titulo, *texto))

    base = union_all(casos, reportes).subquery()
    filas = select(base)
    if f.clase != "todos":
        filas = filas.where(base.c.clase == f.clase)
    responsables = {}
    if ctx.usuario.rol != OPERADOR:
        ids = db.scalars(filas.with_only_columns(base.c.responsable).where(base.c.responsable.is_not(None)).distinct())
        responsables = consultas.nombres(db, list(ids))
    if f.responsable_id:
        filas = filas.where(base.c.responsable == f.responsable_id)
    conteos = dict(db.execute(filas.with_only_columns(base.c.clase, func.count()).group_by(base.c.clase)).all())
    pagina = filas.order_by(base.c.fecha.desc(), base.c.clase, base.c.id).offset(f.offset).limit(PAGINA)
    items = []
    for fila in db.execute(pagina).mappings():
        item = dict(fila)
        item["fecha"] = utc(item["fecha"])
        if ctx.usuario.rol == OPERADOR:
            item.pop("responsable")
        items.append(item)
    return consultas.lectura(
        db,
        ctx,
        "BUSCAR",
        dict(
            fecha=ahora(),
            casos=conteos.get("casos", 0),
            hallazgos=conteos.get("hallazgos", 0),
            items=items,
            responsables=responsables,
        ),
    )
