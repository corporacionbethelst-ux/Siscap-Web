"""Medición de relevos por fecha de entrega en Venezuela. Sin notas, identidades ni expedientes."""

from datetime import UTC, date, datetime, time, timedelta
from io import BytesIO
from typing import Literal
from uuid import UUID

from fastapi import HTTPException, Response
from sqlalchemy import select

from app.core.config import get_settings
from app.crud.auditoria import auditar
from app.models.ss import HitoGuardia, Relevo, Territorio
from app.ss import analisis, informes, plazo_guardia
from app.ss.permisos import GESTOR, SUPERVISOR, ahora, utc

ETIQUETAS = {
    "todos": "Todos",
    "espera": "En espera",
    "proximo": "Por vencer",
    "demora": "En demora",
    "a_tiempo": "Recibido a tiempo",
    "tarde": "Recibido tarde",
}
PAGINA = 10


def filtros(
    desde: date,
    hasta: date,
    territorio_id: UUID | None = None,
    estado: Literal["todos", "espera", "proximo", "demora", "a_tiempo", "tarde"] = "todos",
):
    analisis.filtros(desde, hasta, responsable_id=None)
    return dict(desde=desde, hasta=hasta, territorio_id=territorio_id, estado=estado)


def vacio():
    return dict(espera=0, proximo=0, demora=0, a_tiempo=0, tarde=0, segundos=0, escalados=0, acciones=0, verificadas=0)


def consolidar(m):
    recibidos = m["a_tiempo"] + m["tarde"]
    pendientes = m["espera"] + m["proximo"] + m["demora"]
    segundos = m.pop("segundos")
    return dict(
        **m,
        recibidos=recibidos,
        pendientes=pendientes,
        total=recibidos + pendientes,
        media_s=round(segundos / recibidos) if recibidos else None,
        cumplimiento=round(100 * m["a_tiempo"] / recibidos, 1) if recibidos else None,
    )


def calcular(db, ctx, f, offset=0, exportar=False, ejecutivo=False):
    ctx.exigir(SUPERVISOR, GESTOR)
    tid = f["territorio_id"]
    if tid:
        ctx.territorio(tid)
    zonas = {tid} if tid else ctx.zonas
    permitido = zonas <= ctx.exportar
    if exportar and not permitido:
        raise HTTPException(403, "Falta permiso de exportación en uno o más territorios")
    instante = ahora()
    inicio = datetime.combine(f["desde"], time.min, analisis.VE).astimezone(UTC)
    fin = datetime.combine(f["hasta"], time.min, analisis.VE).astimezone(UTC) + timedelta(days=1)
    etiquetas = dict(
        db.execute(
            select(Territorio.id, Territorio.nombre)
            .where(Territorio.sala_id == ctx.sala, Territorio.id.in_(zonas))
            .order_by(Territorio.nombre, Territorio.id)
        ).all()
    )
    por_zona = {z: vacio() for z in etiquetas}
    total = vacio()

    def tiene(etapa):
        return select(HitoGuardia.id).where(HitoGuardia.relevo_id == Relevo.id, HitoGuardia.etapa == etapa).exists()

    filas = (
        select(
            Relevo.id,
            Relevo.territorio_id,
            Relevo.entrega,
            Relevo.recepcion,
            Relevo.parte["plazo"].label("regla"),
            tiene("accion").label("accion"),
            tiene("verificacion").label("verificada"),
        )
        .where(
            Relevo.sala_id == ctx.sala,
            Relevo.territorio_id.in_(zonas),
            Relevo.entrega >= inicio,
            Relevo.entrega < fin,
        )
        .order_by(Relevo.recepcion.is_not(None), Relevo.entrega.desc(), Relevo.id)
    )
    items = []
    metas = set()
    cantidad = 0
    for r in db.execute(filas.execution_options(yield_per=500)):
        tiempo = plazo_guardia.medir(r.entrega, r.recepcion, instante, r.regla)
        metas.add(tiempo["minutos"])
        estado = tiempo["estado"]
        for m in (total, por_zona[r.territorio_id]):
            m[estado] += 1
            m["escalados"] += int(tiempo["nivel"] == "central")
            m["acciones"] += int(r.accion)
            m["verificadas"] += int(r.verificada)
            if r.recepcion:
                m["segundos"] += tiempo["segundos"]
        if f["estado"] not in ("todos", estado):
            continue
        if not ejecutivo and (exportar or offset <= cantidad < offset + PAGINA):
            items.append(
                dict(
                    id=r.id,
                    codigo="RG-" + str(r.id)[:8].upper(),
                    territorio=etiquetas[r.territorio_id],
                    entrega=utc(r.entrega),
                    recepcion=utc(r.recepcion) if r.recepcion else None,
                    correccion="Verificada"
                    if r.verificada
                    else "Por verificar"
                    if r.accion
                    else "Sin acción"
                    if estado == "tarde"
                    else None,
                    **tiempo,
                )
            )
        cantidad += 1
    return dict(
        fecha=instante,
        minutos=next(iter(metas)) if len(metas) == 1 else None if metas else get_settings().SS_MINUTOS_RELEVO,
        reincidencias=sum(max(m["tarde"] - 1, 0) for m in por_zona.values()),
        exportar=permitido,
        total=consolidar(total),
        territorios=[
            dict(id=z, nombre=etiquetas[z], reincidencias=max(0, m["tarde"] - 1), **consolidar(m))
            for z, m in por_zona.items()
        ],
        cantidad=cantidad,
        items=items,
        seleccion=[
            str(f["desde"]),
            str(f["hasta"]),
            etiquetas[tid] if tid else "Todos los autorizados",
            ETIQUETAS[f["estado"]],
        ],
    )


def local(t):
    return t.astimezone(analisis.VE).strftime("%d/%m/%Y %H:%M:%S") if t else None


def ejecutivo(d):
    yield (
        "Consulta",
        ["Desde", "Hasta", "Territorio", "Detalle", "Meta (min)", "Corte (VE)"],
        [[*d["seleccion"], d["minutos"] or "Varios", local(d["fecha"])]],
    )
    yield (
        "Resumen del período",
        [
            "Territorio",
            "Entregas",
            "En espera",
            "Por vencer",
            "En demora",
            "A tiempo",
            "Tarde",
            "Media (s)",
            "En plazo %",
        ],
        [
            [
                m.get("nombre", "Total"),
                m["total"],
                m["espera"],
                m["proximo"],
                m["demora"],
                m["a_tiempo"],
                m["tarde"],
                m["media_s"],
                m["cumplimiento"],
            ]
            for m in [d["total"], *d["territorios"]]
        ],
    )
    yield (
        "Seguimiento de demoras",
        ["Territorio", "A Central", "Tarde", "Repetidas", "Sin acción", "Por verificar", "Verificadas"],
        [
            [
                m.get("nombre", "Total"),
                m["escalados"],
                m["tarde"],
                m["reincidencias"],
                m["tarde"] - m["acciones"],
                m["acciones"] - m["verificadas"],
                m["verificadas"],
            ]
            for m in [dict(**d["total"], reincidencias=d["reincidencias"]), *d["territorios"]]
        ],
    )


def secciones(d):
    yield from ejecutivo(d)
    yield (
        "Detalle de relevos",
        [
            "Código",
            "Territorio",
            "Entrega (VE)",
            "Límite (VE)",
            "Recepción (VE)",
            "Estado",
            "Tiempo (s)",
            "Exceso (s)",
            "Acción",
        ],
        [
            [
                r["codigo"],
                r["territorio"],
                local(r["entrega"]),
                local(r["limite"]),
                local(r["recepcion"]),
                ETIQUETAS[r["estado"]],
                r["segundos"],
                r["demora_s"],
                r["correccion"],
            ]
            for r in d["items"]
        ],
    )


def mensual(db, ctx, mes, territorio_id=None, formato=None, programado=False):
    if mes.day != 1 or not 1900 <= mes.year <= 9998:
        raise HTTPException(422, "Indica el primer día del mes")
    fin = (mes + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    f = filtros(mes, fin, territorio_id)
    d = calcular(db, ctx, f, exportar=bool(formato), ejecutivo=True)
    nombre = f"Guardias-{mes:%Y-%m}.{formato}"
    if formato:
        buf = BytesIO()
        if formato == "pdf":
            informes.pdf(
                d,
                buf,
                secciones=ejecutivo,
                titulo_informe="Cumplimiento mensual de guardias",
                pie="Hora VE. Repetidas desde la segunda recepción tardía por territorio. "
                "A Central incluye pendientes con segundo nivel.",
            )
        else:
            informes.excel(d, buf, secciones=ejecutivo)
        if programado:
            return nombre, buf.getvalue()
    auditar(
        db,
        ctx.usuario,
        "SS_MENSUAL_GUARDIAS",
        [ctx.sala],
        "Cumplimiento mensual de guardias",
        lectura=True,
        datos=dict(**f, formato=formato, corte=d["fecha"], territorios=[z["id"] for z in d["territorios"]]),
    )
    db.commit()
    if not formato:
        return d
    return Response(
        buf.getvalue(),
        media_type="application/pdf"
        if formato == "pdf"
        else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Cache-Control": "private, no-store", "Content-Disposition": f'attachment; filename="{nombre}"'},
    )


def consultar(db, ctx, f, offset=0, formato=None):
    d = calcular(db, ctx, f, offset, exportar=bool(formato))
    resultado = d
    if formato:
        buf = BytesIO()
        if formato == "pdf":
            informes.pdf(
                d,
                buf,
                secciones=secciones,
                titulo_informe="Relevos de guardia",
                pie="Hora de Venezuela. Media y cumplimiento sobre recepciones. El estado filtra el detalle.",
            )
            tipo = "application/pdf"
        else:
            informes.excel(d, buf, secciones=secciones)
            tipo = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        nombre = f"Relevos-{f['desde']}-{f['hasta']}.{formato}"
        resultado = Response(
            buf.getvalue(),
            media_type=tipo,
            headers={"Cache-Control": "private, no-store", "Content-Disposition": f'attachment; filename="{nombre}"'},
        )
    auditar(
        db,
        ctx.usuario,
        "SS_EXPORTAR_RELEVOS" if formato else "SS_BALANCE_RELEVOS",
        [ctx.sala],
        "Seguimiento de recepción de guardias",
        lectura=True,
        datos=dict(
            **f,
            formato=formato,
            registros=d["cantidad"],
            corte=d["fecha"],
            minutos=d["minutos"],
            territorios=[str(z["id"]) for z in d["territorios"]],
        ),
    )
    db.commit()
    return resultado
