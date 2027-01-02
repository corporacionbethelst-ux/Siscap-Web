"""Centro de mando de Central. Una fila por incidente activo, sin relatos ni identidades."""

import json
from datetime import UTC, datetime, time, timedelta
from io import BytesIO
from math import floor
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select

from app.api.cuentas import BD
from app.core.security import GESTOR, autenticar, habilitar_central, oauth2_scheme
from app.core.tiempo_real import transmitir
from app.crud.auditoria import auditar
from app.db.session import SessionLocal
from app.models.ss import Caso, Ciclo, Hallazgo, Relevo
from app.ss import informes, monitoreo, plazo_guardia
from app.ss.analisis import VE
from app.ss.operacion import PLAZOS
from app.ss.permisos import Ambito, ahora, central, resolver, utc

router = APIRouter(prefix="/mando")
Central = Annotated[Ambito, Depends(central)]


def ventanas(t):
    """Calendario de Venezuela. Mismo tiempo transcurrido, limitado al mes más corto."""
    local = t.astimezone(VE)
    hoy = datetime.combine(local.date(), time.min, VE)
    lunes = hoy - timedelta(days=hoy.weekday())
    mes = hoy.replace(day=1)
    for nombre, inicio, previo in (
        ("Día", hoy, hoy - timedelta(days=1)),
        ("Semana", lunes, lunes - timedelta(days=7)),
        ("Mes", mes, (mes - timedelta(days=1)).replace(day=1)),
    ):
        yield (
            nombre,
            inicio.astimezone(UTC),
            previo.astimezone(UTC),
            min(inicio, previo + (local - inicio)).astimezone(UTC),
        )


def comparar(db, ctx, zonas, t):
    rangos = list(ventanas(t))
    resultado = [dict(periodo=n, desde=a, anterior=b, actual={}, previo={}) for n, a, b, _ in rangos]
    for clave, modelo, fecha in (
        ("hallazgos", Hallazgo, Hallazgo.recibido),
        ("casos", Caso, Caso.creado),
        ("cierres", Ciclo, Ciclo.cierre),
        ("recepciones", Relevo, Relevo.recepcion),
    ):
        columnas = []
        for _, inicio, previo, fin in rangos:
            columnas.extend(
                [
                    func.count().filter(fecha >= inicio, fecha <= t),
                    func.count().filter(fecha >= previo, fecha < inicio, fecha <= fin),
                ]
            )
        q = select(*columnas).select_from(modelo)
        if modelo is Ciclo:
            q = q.join(Caso, Caso.id == Ciclo.caso_id)
        zona = Caso.territorio_id if modelo is Ciclo else modelo.territorio_id
        fila = db.execute(
            q.where(modelo.sala_id == ctx.sala, zona.in_(zonas), fecha >= rangos[-1][2], fecha <= t)
        ).one()
        for i, r in enumerate(resultado):
            r["actual"][clave] = fila[2 * i]
            r["previo"][clave] = fila[2 * i + 1]
    return resultado


def incidencias(db, ctx, zonas, t, con_mapa):
    pendientes = select(
        Hallazgo.id, Hallazgo.territorio_id, Hallazgo.tipo_id, Hallazgo.recibido, Hallazgo.prioridad
    ).where(Hallazgo.sala_id == ctx.sala, Hallazgo.territorio_id.in_(zonas), Hallazgo.estado == "pendiente")
    filas = []
    for x in db.execute(pendientes):
        limite = utc(x.recibido) + timedelta(minutes=PLAZOS[x.prioridad][0])
        filas.append(
            dict(
                id=x.id,
                tipo="hallazgos",
                codigo="H-" + str(x.id)[:8].upper(),
                territorio_id=x.territorio_id,
                tipo_id=x.tipo_id,
                prioridad=x.prioridad,
                estado="pendiente",
                limite=limite,
                vencido=limite < t,
            )
        )
    abiertos = (
        select(
            Caso.id,
            Caso.territorio_id,
            Caso.tipo_id,
            Caso.codigo,
            Caso.estado,
            Caso.prioridad,
            Ciclo.primera_atencion,
            Ciclo.limite_atencion,
            Ciclo.limite_resolucion,
            Ciclo.resolucion,
        )
        .join(Ciclo, Ciclo.caso_id == Caso.id)
        .where(
            Caso.sala_id == ctx.sala, Caso.territorio_id.in_(zonas), Caso.estado != "cerrado", Ciclo.cierre.is_(None)
        )
    )
    for c in db.execute(abiertos):
        limite = None if c.resolucion else utc(c.limite_resolucion if c.primera_atencion else c.limite_atencion)
        filas.append(
            dict(
                id=c.id,
                tipo="casos",
                codigo=c.codigo,
                territorio_id=c.territorio_id,
                tipo_id=c.tipo_id,
                prioridad=c.prioridad,
                estado=c.estado,
                limite=limite,
                vencido=bool(limite and limite < t),
            )
        )
    if con_mapa and zonas & ctx.gps:
        # Primer hallazgo georreferenciado de cada caso. Un vínculo adicional no duplica la incidencia.
        puntos = (
            select(Hallazgo.id, Hallazgo.caso_id, Hallazgo.latitud, Hallazgo.longitud)
            .where(
                Hallazgo.sala_id == ctx.sala,
                Hallazgo.territorio_id.in_(zonas & ctx.gps),
                Hallazgo.latitud.is_not(None),
                Hallazgo.longitud.is_not(None),
                (Hallazgo.estado == "pendiente")
                | Hallazgo.caso_id.in_(
                    select(Caso.id).where(
                        Caso.sala_id == ctx.sala, Caso.territorio_id.in_(zonas & ctx.gps), Caso.estado != "cerrado"
                    )
                ),
            )
            .order_by(Hallazgo.recibido, Hallazgo.id)
        )
        indice = {(f["tipo"], f["id"]): f for f in filas}
        for h in db.execute(puntos):
            item = indice.get(("casos", h.caso_id) if h.caso_id else ("hallazgos", h.id))
            if item and "punto" not in item:
                item["punto"] = [
                    (min(floor(v * 20), tope * 20 - 1) + 0.5) / 20 for v, tope in ((h.latitud, 90), (h.longitud, 180))
                ]
    filas.sort(key=lambda f: (f["prioridad"] != "critica", not f["vencido"], f["limite"] is None, f["limite"], f["id"]))
    return filas


def riesgo(m):
    if m["criticos"] or m["escaladas"]:
        return "rojo"
    if m["altos"] or m["incumplimientos"] or m["proximas"]:
        return "ambar"
    return "verde"


def calcular(db, ctx, tid, t, exportar=False):
    ctx.exigir(GESTOR)
    if tid:
        ctx.territorio(tid)
    zonas = {tid} if tid else ctx.zonas
    permitido = zonas <= ctx.exportar
    if exportar and not permitido:
        raise HTTPException(403, "Falta permiso de exportación en el alcance seleccionado")
    alcance = monitoreo.alcance(db, ctx)
    indicadores = dict(
        activos=0, criticos=0, altos=0, vencidos=0, demoras=0, escaladas=0, proximas=0, incumplimientos=0
    )
    ranking = {
        z["id"]: dict(id=z["id"], nombre=z["nombre"], **indicadores) for z in alcance["territorios"] if z["id"] in zonas
    }
    eventos = incidencias(db, ctx, zonas, t, not exportar)
    for x in eventos:
        zona = ranking[x["territorio_id"]]
        zona["activos"] += 1
        zona["criticos"] += int(x["prioridad"] == "critica")
        zona["altos"] += int(x["prioridad"] == "alta")
        zona["vencidos"] += int(x["vencido"])
    guardias = []
    q = (
        select(Relevo.id, Relevo.territorio_id, Relevo.entrega, Relevo.parte["plazo"])
        .where(Relevo.sala_id == ctx.sala, Relevo.territorio_id.in_(zonas), Relevo.recepcion.is_(None))
        .order_by(Relevo.entrega, Relevo.id)
    )
    for rid, z, inicio, regla in db.execute(q):
        m = plazo_guardia.medir(inicio, None, t, regla)
        if m["estado"] == "espera":
            continue
        ranking[z]["demoras"] += int(m["estado"] == "demora")
        ranking[z]["proximas"] += int(m["estado"] == "proximo")
        ranking[z]["escaladas"] += int(m["nivel"] == "central")
        guardias.append(dict(id=rid, territorio_id=z, nivel=m["nivel"] or "proximo", limite=m["limite"]))
    for zona in ranking.values():
        zona["incumplimientos"] = zona["vencidos"] + zona["demoras"]
        zona["riesgo"] = riesgo(zona)
    total = {k: sum(z[k] for z in ranking.values()) for k in indicadores}
    orden = sorted(ranking.values(), key=lambda z: (-z["incumplimientos"], -z["criticos"], z["nombre"], z["id"]))
    return dict(
        alcance=alcance,
        riesgo=riesgo(total),
        total=total,
        ranking=orden,
        eventos=eventos,
        guardias=guardias,
        comparacion=comparar(db, ctx, zonas, t),
        exportar=permitido,
    )


def registrar(db, ctx, accion, tid, **datos):
    auditar(
        db,
        ctx.usuario,
        "SS_MANDO_" + accion,
        [ctx.sala],
        "Centro de mando operacional de Sala",
        datos=dict(territorios=sorted(map(str, [tid] if tid else ctx.zonas)), **datos),
        lectura=True,
    )
    db.commit()


@router.get("/panel")
def panel(db: BD, ctx: Central, territorio_id: UUID | None = None):
    d = calcular(db, ctx, territorio_id, ahora())
    registrar(db, ctx, "CONSULTA", territorio_id)
    return d


def instantanea(engine, token, parametros):
    with SessionLocal(bind=engine) as db:
        if engine.dialect.name == "postgresql":
            db.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        usuario = habilitar_central(db, autenticar(token, db))
        ctx = resolver(db, usuario, True)
        return json.dumps(jsonable_encoder(panel(db, ctx, **parametros)), ensure_ascii=False)


@router.get("/stream", response_class=StreamingResponse)
def stream(db: BD, ctx: Central, territorio_id: UUID | None = None, token: str = Depends(oauth2_scheme)):
    if territorio_id:
        ctx.territorio(territorio_id)
    engine = db.get_bind()
    registrar(db, ctx, "STREAM", territorio_id)
    return StreamingResponse(
        transmitir(engine, token, dict(territorio_id=territorio_id), instantanea=instantanea, sala=True),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


def local(t):
    return t.astimezone(VE).strftime("%d/%m/%Y %H:%M:%S") if t else None


def tablas(d):
    yield (
        "Situación operacional",
        ["Territorio", "Riesgo", "Activos", "Críticos", "Altos", "Vencidos", "Demoras", "A Central", "Total faltas"],
        [
            [
                z["nombre"],
                z["riesgo"].replace("ambar", "ámbar"),
                z["activos"],
                z["criticos"],
                z["altos"],
                z["vencidos"],
                z["demoras"],
                z["escaladas"],
                z["incumplimientos"],
            ]
            for z in [dict(nombre="Total", riesgo=d["riesgo"], **d["total"]), *d["ranking"]]
        ],
    )
    yield (
        "Comparación al corte",
        ["Período", "Inicio (VE)", "Hallazgos", "Casos", "Cierres", "Recepciones"],
        [
            [
                r["periodo"] + sufijo,
                local(r[desde]),
                *[r[k][campo] for campo in ("hallazgos", "casos", "cierres", "recepciones")],
            ]
            for r in d["comparacion"]
            for k, desde, sufijo in (("actual", "desde", " actual"), ("previo", "anterior", " anterior"))
        ],
    )
    zonas = {z["id"]: z["nombre"] for z in d["ranking"]}
    yield (
        "Críticos activos",
        ["Código", "Territorio", "Clase", "Estado", "Límite (VE)", "Vencido"],
        [
            [
                x["codigo"],
                zonas[x["territorio_id"]],
                "Caso" if x["tipo"] == "casos" else "Hallazgo",
                x["estado"].replace("_", " "),
                local(x["limite"]),
                "Sí" if x["vencido"] else "No",
            ]
            for x in d["eventos"]
            if x["prioridad"] == "critica"
        ],
    )
    yield (
        "Alertas de guardia",
        ["Territorio", "Nivel", "Límite (VE)"],
        [
            [
                zonas[g["territorio_id"]],
                {"central": "Central", "supervision": "Supervisión", "proximo": "Por vencer"}[g["nivel"]],
                local(g["limite"]),
            ]
            for g in d["guardias"]
        ],
    )
    yield (
        "Criterios",
        ["Corte (VE)", "Indicador", "Cálculo"],
        [
            [d["corte"], "Total faltas", "Vencidos + guardias en demora"],
            [d["corte"], "Período anterior", "Mismo tiempo transcurrido, hasta su fin"],
            [d["corte"], "Rojo", "Críticos o guardias escaladas a Central"],
            [d["corte"], "Ámbar", "Alta prioridad, vencidos o alerta de guardia"],
        ],
    )


@router.get("/informe/{formato}")
def informe(formato: Literal["pdf", "xlsx"], db: BD, ctx: Central, territorio_id: UUID | None = None):
    t = ahora()
    d = calcular(db, ctx, territorio_id, t, True)
    d["corte"] = local(t)
    d["seleccion"] = [d["corte"] + " VE"]
    buf = BytesIO()
    if formato == "pdf":
        informes.pdf(
            d,
            buf,
            secciones=tablas,
            titulo_informe="Gerencia de Seguridad Integral",
            pie="Hora de Venezuela. Activos = casos abiertos y hallazgos pendientes.",
        )
        tipo = "application/pdf"
    else:
        informes.excel(d, buf, secciones=tablas)
        tipo = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    registrar(db, ctx, "EXPORTAR", territorio_id, formato=formato, corte=t, riesgo=d["riesgo"], total=d["total"])
    nombre = f"Mando-{t.astimezone(VE):%Y-%m-%d}.{formato}"
    return Response(
        buf.getvalue(),
        media_type=tipo,
        headers={"Cache-Control": "private, no-store", "Content-Disposition": f'attachment; filename="{nombre}"'},
    )
