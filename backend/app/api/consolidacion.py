"""Lecturas y acciones transversales exclusivas de Central."""

import csv
from datetime import date
from io import BytesIO, StringIO
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import oauth2_scheme, require_central
from app.core.tiempo_real import transmitir
from app.crud import consolidacion as crud
from app.crud.sesion import liberar_sesion
from app.db.session import get_db
from app.models.models import PuntoControl, Sesion, Usuario, Zona
from app.schemas.central import Liberacion

router = APIRouter(prefix="/api/consolidacion", tags=["Consolidación"])
Actor = Annotated[Usuario, Depends(require_central)]
BD = Annotated[Session, Depends(get_db)]
Limite = Annotated[int, Query(ge=1, le=1000)]
Inicio = Annotated[int, Query(ge=0)]


def parametros(
    departamento_id: Annotated[list[int] | None, Query(max_length=100)] = None,
    zona_id: Annotated[int | None, Query(gt=0)] = None,
    punto_id: Annotated[int | None, Query(gt=0)] = None,
    desde: date | None = None,
    hasta: date | None = None,
):
    return dict(ids=departamento_id, zona_id=zona_id, punto_id=punto_id, desde=desde, hasta=hasta)


def filtros(actor: Actor, db: BD, valores: dict = Depends(parametros)):
    return crud.filtrar(db, **valores)


Filtro = Annotated[crud.Filtros, Depends(filtros)]


@router.get("/puntos")
def puntos(db: BD, actor: Actor, f: Filtro):
    """Opciones de filtro para todas las áreas en una única consulta, sin cargar cuentas."""
    stmt = (
        select(
            PuntoControl.id,
            PuntoControl.departamento_id,
            PuntoControl.nombre,
            PuntoControl.zona_id,
            Zona.nombre.label("zona"),
        )
        .outerjoin(Zona, Zona.id == PuntoControl.zona_id)
        .where(PuntoControl.departamento_id.in_(f.departamentos))
        .order_by(PuntoControl.nombre, PuntoControl.id)
    )
    if f.zona_id is not None:
        stmt = stmt.where(PuntoControl.zona_id == f.zona_id)
    if f.punto_id is not None:
        stmt = stmt.where(PuntoControl.id == f.punto_id)
    datos = [dict(r) for r in db.execute(stmt).mappings()]
    crud.registrar_consulta(db, actor, f, "CONSULTAR_PUNTOS", "Selección de puntos de control")
    return datos


@router.get("/resumen")
def resumen(db: BD, actor: Actor, f: Filtro):
    datos = crud.resumen(db, f)
    crud.registrar_consulta(db, actor, f, "RESUMEN", "Comparativa de indicadores")
    return datos


@router.get("/tendencias")
def tendencias(db: BD, actor: Actor, f: Filtro):
    datos = crud.tendencias(db, f)
    crud.registrar_consulta(db, actor, f, "TENDENCIAS", "Análisis diario de movimientos")
    return datos


@router.get("/movimientos")
def movimientos(db: BD, actor: Actor, f: Filtro, limite: Limite = 200, offset: Inicio = 0):
    datos = crud.movimientos(db, f, limite, offset)
    crud.registrar_consulta(db, actor, f, "MOVIMIENTOS", "Consulta unificada", limite=limite, offset=offset)
    return datos


@router.get("/sesiones")
def sesiones(db: BD, actor: Actor, f: Filtro, limite: Limite = 200, offset: Inicio = 0):
    stmt = crud.sesiones_activas(f).order_by(Sesion.id.desc()).limit(limite).offset(offset)
    datos = [dict(r) for r in db.execute(stmt).mappings()]
    crud.registrar_consulta(db, actor, f, "SESIONES", "Supervisión de turnos activos", limite=limite, offset=offset)
    return datos


@router.get("/eventos")
def eventos(
    db: BD,
    actor: Actor,
    limite: Limite = 200,
    offset: Inicio = 0,
    auditoria: bool = False,
    hasta_id: Annotated[int | None, Query(gt=0)] = None,
    valores: dict = Depends(parametros),
):
    f = crud.filtrar(db, **valores, auditoria=auditoria)
    datos = crud.eventos(db, f, limite, offset, auditoria, hasta_id)
    crud.registrar_consulta(
        db,
        actor,
        f,
        "EVENTOS",
        "Revisión de eventos",
        auditoria=auditoria,
        limite=limite,
        offset=offset,
        hasta_id=hasta_id,
    )
    return datos


@router.post("/liberar")
def liberar(datos: Liberacion, db: BD, actor: Actor):
    ids = sorted(set(datos.sesiones))
    filas = db.query(Sesion).filter(Sesion.id.in_(ids)).order_by(Sesion.id).with_for_update().all()
    if len(filas) != len(ids):
        raise HTTPException(404, "Sesión inexistente")
    if any(s.estado != "ACTIVA" for s in filas):
        raise HTTPException(409, "No se liberó ninguna sesión. Revise los turnos activos")
    for sesion in filas:
        liberar_sesion(db, sesion, actor, datos.razon)
    db.commit()
    return {"liberadas": ids}


def _texto_seguro(valor):
    if isinstance(valor, str) and valor.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + valor
    return valor


@router.get("/exportar")
def exportar(db: BD, actor: Actor, f: Filtro, formato: Literal["csv", "xlsx"] = "csv"):
    filas = crud.movimientos(db, f, 50001)
    if len(filas) > 50000:
        raise HTTPException(413, "Más de 50000 filas. Reduzca el período o seleccione menos puntos")
    campos = [
        "departamento_id",
        "departamento",
        "zona_id",
        "zona",
        "punto_control_id",
        "punto_control",
        "sesion_id",
        "fecha",
        "hora",
        "tipo",
        "movimiento",
        "detalle",
        "id",
    ]
    registros = ([_texto_seguro(fila[c]) for c in campos] for fila in filas)
    if formato == "csv":
        texto = StringIO()
        writer = csv.writer(texto, delimiter=";")
        writer.writerow(campos)
        writer.writerows(registros)
        contenido = texto.getvalue().encode("utf-8-sig")
        mime = "text/csv"
    else:
        libro = Workbook(write_only=True)
        hoja = libro.create_sheet("Movimientos")
        hoja.append(campos)
        for registro in registros:
            hoja.append(registro)
        archivo = BytesIO()
        libro.save(archivo)
        contenido = archivo.getvalue()
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    crud.registrar_consulta(db, actor, f, "EXPORTAR", "Exportación de movimientos", formato=formato, filas=len(filas))
    return Response(
        contenido,
        media_type=mime,
        headers={"Content-Disposition": f'attachment; filename="movimientos.{formato}"', "Cache-Control": "no-store"},
    )


@router.get("/stream", response_class=StreamingResponse)
def stream(db: BD, actor: Actor, f: Filtro, token: str = Depends(oauth2_scheme), valores: dict = Depends(parametros)):
    engine = db.get_bind()
    crud.registrar_consulta(db, actor, f, "ABRIR_STREAM", "Suscripción al panel central")
    return StreamingResponse(
        transmitir(engine, token, valores),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
