"""Cohortes de casos por creación, mapa por recepción. Fechas locales de Venezuela."""

from bisect import bisect_right
from collections import Counter, defaultdict
from datetime import UTC, date, datetime, time, timedelta, timezone
from math import floor
from uuid import UUID

from fastapi import HTTPException, Query
from sqlalchemy import select

from app.models.ss import Asignacion, Caso, Ciclo, Hallazgo, Territorio, Tipo
from app.ss.consultas import nombres
from app.ss.esquemas import Prioridad
from app.ss.permisos import GESTOR, SUPERVISOR, utc

VE = timezone(timedelta(hours=-4))


def filtros(
    desde: date,
    hasta: date,
    territorio_id: UUID | None = None,
    tipo_id: UUID | None = None,
    prioridad: Prioridad | None = None,
    responsable_id: int | None = Query(None, ge=1, le=2147483647),
):
    if desde > hasta or (hasta - desde).days > 365 or desde.year < 1900 or hasta.year > 9998:
        raise HTTPException(422, "Selecciona entre 1 y 366 días")
    return dict(
        desde=desde,
        hasta=hasta,
        territorio_id=territorio_id,
        tipo_id=tipo_id,
        prioridad=prioridad,
        responsable_id=responsable_id,
    )


def dia(t):
    return utc(t).astimezone(VE).date()


def ultimo_responsable():
    # El responsable del análisis es el último asignado, incluso tras un cierre.
    return (
        select(Asignacion.responsable_id)
        .join(Ciclo, Ciclo.id == Asignacion.ciclo_id)
        .where(Ciclo.caso_id == Caso.id)
        .order_by(Ciclo.numero.desc(), Asignacion.asignada.desc(), Asignacion.id.desc())
        .limit(1)
        .scalar_subquery()
    )


def generar(db, ctx, f, exportar=False):
    ctx.exigir(GESTOR, SUPERVISOR)
    tid = f["territorio_id"]
    if tid:
        ctx.territorio(tid)
    zonas = {tid} if tid else ctx.zonas
    permitido = zonas <= ctx.exportar
    if exportar and not permitido:
        raise HTTPException(403, "Falta permiso para exportar en uno o más territorios")
    inicio = datetime.combine(f["desde"], time.min, VE).astimezone(UTC)
    fin = datetime.combine(f["hasta"], time.min, VE).astimezone(UTC) + timedelta(days=1)
    etiquetas = dict(db.execute(select(Territorio.id, Territorio.nombre).where(Territorio.id.in_(zonas))).all())
    tipos = dict(db.execute(select(Tipo.id, Tipo.nombre).where(Tipo.sala_id == ctx.sala)).all())

    def condiciones(m):
        xs = [m.sala_id == ctx.sala, m.territorio_id.in_(zonas)]
        if f["tipo_id"]:
            xs.append(m.tipo_id == f["tipo_id"])
        if f["prioridad"]:
            xs.append(m.prioridad == f["prioridad"])
        return xs

    ultimo = ultimo_responsable()
    base = (
        select(Caso, ultimo)
        .where(*condiciones(Caso), Caso.creado >= inicio, Caso.creado < fin)
        .order_by(Caso.creado, Caso.id)
    )
    casos = db.execute(base).all()
    operadores = nombres(db, {u for _, u in casos if u})
    if f["responsable_id"] is not None:
        casos = [(c, u) for c, u in casos if u == f["responsable_id"]]
    ids = [c.id for c, _ in casos]
    ciclos = defaultdict(list)
    for i in range(0, len(ids), 1000):
        for ciclo in db.scalars(select(Ciclo).where(Ciclo.caso_id.in_(ids[i : i + 1000])).order_by(Ciclo.numero)):
            ciclos[ciclo.caso_id].append(ciclo)
    # La reincidencia usa el último cierre previo en la misma zona y tipo, aunque esté fuera del período.
    cierres = defaultdict(list)
    for z, t, h in db.execute(
        select(Caso.territorio_id, Caso.tipo_id, Ciclo.cierre)
        .join(Ciclo, Ciclo.caso_id == Caso.id)
        .where(
            Caso.sala_id == ctx.sala,
            Caso.territorio_id.in_(zonas),
            Ciclo.cierre >= inicio - timedelta(days=30),
            Ciclo.cierre < fin,
        )
        .order_by(Ciclo.cierre)
    ):
        cierres[z, t].append(utc(h))

    def nueva():
        return dict(
            hallazgos=0,
            casos=0,
            resueltos=0,
            reincidentes=0,
            reaperturas=0,
            criticos=0,
            atenciones=0,
            en_plazo=0,
            segundos=0,
        )

    por_zona = {z: nueva() for z in zonas}
    total = nueva()
    dias = {f["desde"] + timedelta(days=i): [0, 0] for i in range((f["hasta"] - f["desde"]).days + 1)}
    estados = Counter()
    composicion = Counter()
    detalle = []
    for c, _uid in casos:
        fecha = utc(c.creado)
        anteriores = cierres[c.territorio_id, c.tipo_id]
        indice = bisect_right(anteriores, fecha)
        rep = indice > 0 and fecha - anteriores[indice - 1] <= timedelta(days=30)
        resuelto = c.estado in ("resuelto", "cerrado")
        historial = ciclos[c.id]
        atenciones = [x for x in historial if x.primera_atencion]
        duracion = sum((utc(x.primera_atencion) - utc(x.inicio)).total_seconds() for x in atenciones)
        for m in (total, por_zona[c.territorio_id]):
            m["casos"] += 1
            m["resueltos"] += int(resuelto)
            m["reincidentes"] += int(rep)
            m["reaperturas"] += max(0, len(historial) - 1)
            m["criticos"] += int(c.prioridad == "critica")
            m["atenciones"] += len(atenciones)
            m["en_plazo"] += sum(x.primera_atencion <= x.limite_atencion for x in atenciones)
            m["segundos"] += duracion
        dias[dia(fecha)][1] += 1
        estados[c.estado] += 1
        composicion[tipos[c.tipo_id]] += 1
        if exportar:
            detalle.append(
                [
                    c.codigo,
                    fecha.astimezone(VE).strftime("%d/%m/%Y %H:%M"),
                    etiquetas[c.territorio_id],
                    tipos[c.tipo_id],
                    c.prioridad,
                    c.estado.replace("_", " "),
                    "Sí" if rep else "No",
                    len(historial),
                ]
            )
    puntos = Counter()
    q = select(Hallazgo.territorio_id, Hallazgo.recibido, Hallazgo.latitud, Hallazgo.longitud).where(
        *condiciones(Hallazgo), Hallazgo.recibido >= inicio, Hallazgo.recibido < fin, Hallazgo.estado != "descartado"
    )
    if f["responsable_id"] is not None:
        q = q.where(
            Hallazgo.caso_id.in_(base.with_only_columns(Caso.id).where(ultimo == f["responsable_id"]).order_by(None))
        )
    for zona, recibido, lat, lon in db.execute(q):
        por_zona[zona]["hallazgos"] += 1
        total["hallazgos"] += 1
        dias[dia(recibido)][0] += 1
        if not exportar and zona in ctx.gps and lat is not None and lon is not None:
            puntos[zona, floor(lat * 20), floor(lon * 20)] += 1
    for m in [total, *por_zona.values()]:
        m["tasa"] = round(100 * m["resueltos"] / m["casos"], 1) if m["casos"] else None
        m["tasa_reincidencia"] = round(100 * m["reincidentes"] / m["casos"], 1) if m["casos"] else None
        m["cumplimiento"] = round(100 * m["en_plazo"] / m["atenciones"], 1) if m["atenciones"] else None
        segundos = m.pop("segundos")
        m["media_s"] = round(segundos / m["atenciones"]) if m["atenciones"] else None
    resultado = dict(
        total=total,
        territorios=[
            dict(nombre=etiquetas[z], **m) for z, m in sorted(por_zona.items(), key=lambda x: etiquetas[x[0]])
        ],
        tendencia=[dict(dia=d, hallazgos=a, casos=b) for d, (a, b) in dias.items()],
        estados=estados,
        tipos=composicion,
        responsables=operadores,
        exportar=permitido,
        mapa=[
            dict(zona=etiquetas[z], lat=(i + 0.5) / 20, lon=(j + 0.5) / 20, n=n)
            for (z, i, j), n in puntos.most_common()
        ],
    )
    if exportar:
        resultado["detalle"] = detalle
        resultado["seleccion"] = [
            str(f["desde"]),
            str(f["hasta"]),
            etiquetas.get(tid, "Todos"),
            tipos.get(f["tipo_id"], "Todos"),
            f["prioridad"] or "Todas",
            "Filtrado" if f["responsable_id"] else "Todos",
        ]
    return resultado
