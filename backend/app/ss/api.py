"""API exclusiva de expedientes. No reutiliza las rutas operativas ni el monitor de DPP."""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from app.api.cuentas import BD
from app.core.security import oauth2_scheme
from app.core.tiempo_real import transmitir
from app.models.ss import Relevo, Territorio, Tipo
from app.ss import (
    administracion,
    analisis,
    avisos,
    balance_guardias,
    buscador,
    comunicaciones,
    consultas,
    formatos,
    fotos,
    informes,
    mando,
    operacion,
    piloto,
    plazo_guardia,
    relevos,
    seguimiento,
    webhook,
)
from app.ss.esquemas import Abrir, Accion, MotivoEnvio, Prioridad, Reportar
from app.ss.permisos import CAMPO, SUPERVISOR, Ambito, ahora, central, sala

router = APIRouter()
router.include_router(administracion.router)
ss = APIRouter(prefix="/api/ss", tags=["Sala · Operación"])
monitor = APIRouter(prefix="/api/central/ss", tags=["Central · Sala"])
Sala = Annotated[Ambito, Depends(sala)]
Central = Annotated[Ambito, Depends(central)]


@monitor.get("/relevos/regla")
def regla(territorio_id: UUID, db: BD, ctx: Central):
    ctx.territorio(territorio_id)
    return dict(**plazo_guardia.vigente(db, territorio_id), editable=territorio_id in ctx.escalar)


@monitor.post("/relevos/regla")
def ajustar_plazo(datos: plazo_guardia.Ajuste, db: BD, ctx: Central):
    return operacion.ejecutar(db, ctx, "plazo_guardia", datos, lambda: plazo_guardia.configurar(db, ctx, datos))


def seguimiento_guardia(rid, datos, db, ctx):
    return operacion.ejecutar(
        db,
        ctx,
        f"correccion_guardia/{rid}",
        datos,
        lambda: plazo_guardia.corregir(db, ctx, operacion.buscar(db, ctx, Relevo, rid, True), datos),
    )


@ss.post("/relevos/{rid}/accion")
def registrar_accion(rid: UUID, datos: plazo_guardia.Medida, db: BD, ctx: Sala):
    ctx.exigir(SUPERVISOR)
    return seguimiento_guardia(rid, datos, db, ctx)


@monitor.post("/relevos/{rid}/verificar")
def verificar_accion(rid: UUID, datos: plazo_guardia.Medida, db: BD, ctx: Central):
    return seguimiento_guardia(rid, datos, db, ctx)


@ss.get("/relevos/mensual")
def mensual_sala(
    db: BD, ctx: Sala, mes: date, territorio_id: UUID | None = None, formato: Literal["pdf", "xlsx"] | None = None
):
    return balance_guardias.mensual(db, ctx, mes, territorio_id, formato)


@monitor.get("/relevos/mensual")
def mensual_central(
    db: BD, ctx: Central, mes: date, territorio_id: UUID | None = None, formato: Literal["pdf", "xlsx"] | None = None
):
    return balance_guardias.mensual(db, ctx, mes, territorio_id, formato)


FiltroBalance = Annotated[dict, Depends(balance_guardias.filtros)]


@ss.get("/relevos/balance")
def balance_sala(db: BD, ctx: Sala, f: FiltroBalance, offset: int = Query(0, ge=0, le=1000000)):
    return balance_guardias.consultar(db, ctx, f, offset)


@monitor.get("/relevos/balance")
def balance_central(db: BD, ctx: Central, f: FiltroBalance, offset: int = Query(0, ge=0, le=1000000)):
    return balance_guardias.consultar(db, ctx, f, offset)


@ss.get("/relevos/informe/{formato}")
def descargar_guardias(formato: Literal["pdf", "xlsx"], db: BD, ctx: Sala, f: FiltroBalance):
    return balance_guardias.consultar(db, ctx, f, formato=formato)


@monitor.get("/relevos/informe/{formato}")
def descargar_guardias_central(formato: Literal["pdf", "xlsx"], db: BD, ctx: Central, f: FiltroBalance):
    return balance_guardias.consultar(db, ctx, f, formato=formato)


FiltroRelevos = Annotated[tuple, Depends(relevos.filtros)]


@ss.get("/relevos")
def guardias(db: BD, ctx: Sala, f: FiltroRelevos):
    return relevos.lista(db, ctx, f)


@monitor.get("/relevos")
def guardias_central(db: BD, ctx: Central, f: FiltroRelevos):
    return relevos.lista(db, ctx, f)


@ss.get("/relevos/previa")
def preparar_relevo(territorio_id: UUID, db: BD, ctx: Sala):
    ctx.exigir(SUPERVISOR)
    return consultas.lectura(db, ctx, "PREPARAR_RELEVO", relevos.parte(db, ctx, territorio_id, ahora()))


@ss.get("/relevos/{rid}")
def ver_relevo(rid: UUID, db: BD, ctx: Sala):
    return relevos.detalle(db, ctx, rid)


@monitor.get("/relevos/{rid}")
def ver_relevo_central(rid: UUID, db: BD, ctx: Central):
    return relevos.detalle(db, ctx, rid)


@ss.post("/relevos", status_code=201)
def entregar_guardia(datos: relevos.Entrega, db: BD, ctx: Sala):
    ctx.exigir(SUPERVISOR)
    return operacion.ejecutar(db, ctx, "entregar_guardia", datos, lambda: relevos.entregar(db, ctx, datos))


@ss.post("/relevos/{rid}/recibir")
def recibir_guardia(rid: UUID, datos: relevos.Recepcion, db: BD, ctx: Sala):
    ctx.exigir(SUPERVISOR)
    return operacion.ejecutar(db, ctx, f"recibir_guardia/{rid}", datos, lambda: relevos.recibir(db, ctx, rid, datos))


@ss.post("/buscar")
def buscar_sala(datos: buscador.Busqueda, db: BD, ctx: Sala):
    return buscador.buscar(db, ctx, datos)


@monitor.post("/buscar")
def buscar_central(datos: buscador.Busqueda, db: BD, ctx: Central):
    return buscador.buscar(db, ctx, datos)


@ss.get("/campo")
def preparar_campo(db: BD, ctx: Sala, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    return consultas.lectura(db, ctx, "PREPARAR_CAMPO", piloto.material(ctx))


@ss.post("/campo/{uid}/hallazgos", status_code=201)
def sincronizar(uid: int, datos: Reportar, db: BD, ctx: Sala):
    ctx.exigir(CAMPO)
    if uid != ctx.usuario.id:
        raise HTTPException(403, "El reporte pertenece a otra cuenta")
    return reportar(datos, db, ctx)


@ss.get("/hallazgos/{hid}/coincidencias")
def posibles(hid: UUID, db: BD, ctx: Sala):
    return piloto.coincidencias(db, ctx, hid)


@monitor.get("/hallazgos/{hid}/coincidencias")
def posibles_central(hid: UUID, db: BD, ctx: Central):
    return piloto.coincidencias(db, ctx, hid)


@monitor.get("/gerencia")
def gerencia(db: BD, ctx: Central, dias: int = Query(7, ge=1, le=90), territorio_id: UUID | None = None):
    return piloto.direccion(db, ctx, dias, territorio_id)


def filtros(
    territorio_id: UUID | None = None,
    prioridad: Prioridad | None = None,
    limite: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    return dict(territorio_id=territorio_id, prioridad=prioridad, limite=limite, offset=offset)


Filtro = Annotated[dict, Depends(filtros)]


@ss.get("/catalogos")
def catalogos(db: BD, ctx: Sala):
    def lista(modelo, *extras):
        return [
            dict(id=x.id, codigo=x.codigo, nombre=x.nombre)
            for x in db.scalars(
                select(modelo)
                .where(modelo.sala_id == ctx.sala, modelo.activo.is_(True), *extras)
                .order_by(modelo.codigo)
            )
        ]

    return consultas.lectura(
        db,
        ctx,
        "CATALOGOS",
        dict(
            territorios=lista(Territorio, Territorio.id.in_(ctx.zonas)),
            tipos=lista(Tipo),
            publicar=sorted(ctx.publicar),
            exportar=sorted(ctx.exportar),
        ),
    )


@ss.get("/formatos/{tid}/{tipo}")
def consultar_formato(tid: UUID, tipo: UUID, db: BD, ctx: Sala):
    ctx.exigir(SUPERVISOR)
    ctx.territorio(tid)
    return consultas.lectura(db, ctx, "FORMATO", formatos.ficha(formatos.actual(db, ctx.sala, tid, tipo)))


@ss.post("/formatos/{tid}/{tipo}")
def publicar_formato(tid: UUID, tipo: UUID, datos: formatos.Publicar, db: BD, ctx: Sala):
    return formatos.publicar(db, ctx, tid, tipo, datos)


@ss.get("/responsables")
def responsables(territorio_id: UUID, db: BD, ctx: Sala):
    ctx.exigir(SUPERVISOR)
    ctx.territorio(territorio_id)
    filas = db.execute(operacion.operadores(ctx.sala, territorio_id, ahora())).mappings()
    return consultas.lectura(db, ctx, "RESPONSABLES", [dict(f) for f in filas])


@ss.post("/hallazgos", status_code=201)
def reportar(datos: Reportar, db: BD, ctx: Sala):
    return operacion.ejecutar(db, ctx, "reportar", datos, lambda: operacion.reportar(db, ctx, datos))


@ss.get("/hallazgos/{hid}")
def hallazgo(hid: UUID, db: BD, ctx: Sala):
    return consultas.detalle_hallazgo(db, ctx, hid)


@ss.post("/hallazgos/{hid}/descartar")
def descartar(hid: UUID, datos: MotivoEnvio, db: BD, ctx: Sala):
    return operacion.ejecutar(db, ctx, f"descartar/{hid}", datos, lambda: operacion.descartar(db, ctx, hid, datos))


@ss.get("/bandeja")
def bandeja(
    db: BD,
    ctx: Sala,
    f: Filtro,
    tipo_id: UUID | None = None,
    estado: str | None = Query(None, max_length=24),
    buscar: str | None = Query(None, max_length=80),
    asignados: bool = False,
    responsable_id: int | None = Query(None, ge=1, le=2147483647),
    horas: int | None = Query(None, ge=1, le=8760),
):
    if responsable_id:
        ctx.exigir(SUPERVISOR)
    return consultas.panel(
        db,
        ctx,
        **f,
        tipo_id=tipo_id,
        estado=estado,
        buscar=buscar,
        asignados=asignados,
        responsable_id=responsable_id,
        horas=horas,
    )


@ss.post("/casos", status_code=201)
def abrir(datos: Abrir, db: BD, ctx: Sala):
    return operacion.ejecutar(db, ctx, "abrir", datos, lambda: operacion.abrir(db, ctx, datos))


@ss.get("/casos/{cid}")
def caso(cid: UUID, db: BD, ctx: Sala):
    return consultas.expediente(db, ctx, cid)


@ss.post("/casos/{cid}/acciones")
def cambiar(cid: UUID, datos: Annotated[Accion, Body(discriminator="accion")], db: BD, ctx: Sala):
    return operacion.ejecutar(db, ctx, f"acciones/{cid}", datos, lambda: operacion.cambiar(db, ctx, cid, datos))


Grupo = Literal[
    "pendientes",
    "abiertos",
    "criticos",
    "vencidos",
    "sin_asignar",
    "por_validar",
    "cerrados",
    "criticos_vencidos",
    "en_atencion",
    "en_verificacion",
    "reportado",
]


def seleccion(f: Filtro, tipo_id: UUID | None = None, grupo: Grupo | None = None):
    return dict(**f, tipo_id=tipo_id, grupo=grupo)


Seleccion = Annotated[dict, Depends(seleccion)]
SeleccionSeguimiento = Annotated[tuple, Depends(seguimiento.filtros)]


@ss.get("/seguimiento")
def seguimiento_sala(db: BD, ctx: Sala, f: SeleccionSeguimiento):
    return seguimiento.bandeja(db, ctx, f)


@monitor.get("/seguimiento")
def seguimiento_central(db: BD, ctx: Central, f: SeleccionSeguimiento):
    return seguimiento.bandeja(db, ctx, f)


@ss.post("/casos/{cid}/solicitudes/{sid}")
def atender_solicitud(
    cid: UUID,
    sid: UUID,
    datos: Annotated[seguimiento.Acusar | seguimiento.Responder, Body(discriminator="accion")],
    db: BD,
    ctx: Sala,
):
    ctx.exigir(SUPERVISOR)
    return operacion.ejecutar(
        db, ctx, f"solicitud/{cid}/{sid}", datos, lambda: seguimiento.registrar(db, ctx, cid, sid, datos)
    )


@monitor.get("/panel")
def panel(db: BD, ctx: Central, f: Seleccion):
    return consultas.panel(db, ctx, **f)


@monitor.get("/hallazgos/{hid}")
def consultar_hallazgo(hid: UUID, db: BD, ctx: Central):
    return consultas.detalle_hallazgo(db, ctx, hid)


@monitor.get("/casos/{cid}")
def consultar_caso(cid: UUID, db: BD, ctx: Central):
    return consultas.expediente(db, ctx, cid)


@monitor.post("/casos/{cid}/escalar")
def escalar(cid: UUID, datos: MotivoEnvio, db: BD, ctx: Central):
    return operacion.ejecutar(db, ctx, f"escalar/{cid}", datos, lambda: operacion.escalar(db, ctx, cid, datos))


@monitor.get("/stream", response_class=StreamingResponse)
def stream(db: BD, ctx: Central, f: Seleccion, token: str = Depends(oauth2_scheme)):
    if f["territorio_id"]:
        ctx.territorio(f["territorio_id"])
    engine = db.get_bind()
    consultas.lectura(db, ctx, "ABRIR_STREAM", None)
    return StreamingResponse(
        transmitir(engine, token, f, instantanea=consultas.instantanea, sala=True),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@ss.get("/evidencias/{eid}")
def evidencia(eid: UUID, db: BD, ctx: Sala):
    return fotos.consultar(db, ctx, eid)


@monitor.get("/evidencias/{eid}")
def evidencia_central(eid: UUID, db: BD, ctx: Central):
    return fotos.consultar(db, ctx, eid)


Periodo = Annotated[dict, Depends(analisis.filtros)]


@ss.get("/analisis")
def analizar(db: BD, ctx: Sala, f: Periodo):
    return consultas.lectura(db, ctx, "ANALISIS", analisis.generar(db, ctx, f))


@monitor.get("/analisis")
def analizar_central(db: BD, ctx: Central, f: Periodo):
    return consultas.lectura(db, ctx, "ANALISIS", analisis.generar(db, ctx, f))


@ss.get("/informe/{formato}")
def informe(formato: Literal["pdf", "xlsx"], db: BD, ctx: Sala, f: Periodo):
    return informes.descargar(db, ctx, f, formato)


@monitor.get("/informe/{formato}")
def informe_central(formato: Literal["pdf", "xlsx"], db: BD, ctx: Central, f: Periodo):
    return informes.descargar(db, ctx, f, formato)


@ss.get("/avisos")
def avisos_sala(db: BD, ctx: Sala, leidos: bool = False, offset: int = Query(0, ge=0)):
    return avisos.listar(db, ctx, leidos, offset)


@monitor.get("/avisos")
def avisos_central(db: BD, ctx: Central, leidos: bool = False, offset: int = Query(0, ge=0)):
    return avisos.listar(db, ctx, leidos, offset)


@ss.post("/avisos/{aid}/leer")
def acuse(aid: UUID, db: BD, ctx: Sala):
    return avisos.leer(db, ctx, aid)


@monitor.post("/avisos/{aid}/leer")
def acuse_central(aid: UUID, db: BD, ctx: Central):
    return avisos.leer(db, ctx, aid)


ss.include_router(comunicaciones.operacion)
monitor.include_router(comunicaciones.monitor)
monitor.include_router(mando.router)
router.include_router(webhook.router)
router.include_router(ss)
router.include_router(monitor)
