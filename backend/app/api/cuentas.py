"""Directorio administrativo. El servidor decide el perfil según el departamento."""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import ConfigDict, Field, SecretStr, StringConstraints
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import (
    GESTOR,
    ROL_SALA,
    get_password_hash,
    perfil_valido,
    require_central,
    rol_departamento,
    validar_clave,
    verify_password,
)
from app.crud.auditoria import auditar
from app.db.session import get_db
from app.models.models import AlcanceSala, Departamento, Sesion, Usuario
from app.schemas.central import Motivo, PerfilSS, Texto
from app.ss.permisos import permisos_cuenta, retirar

router = APIRouter(prefix="/api/cuentas", tags=["Cuentas"])
BD = Annotated[Session, Depends(get_db)]


def administrador(actor: Annotated[Usuario, Depends(require_central)]):
    if actor.rol != "ADMIN":
        raise HTTPException(403, "Solo un administrador puede gestionar cuentas")
    return actor


Admin = Annotated[Usuario, Depends(administrador)]


class Temporal(Motivo):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)
    razon: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    password: SecretStr


class Alta(Temporal):
    perfil_ss: PerfilSS | None = None
    usuario: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{2,49}$")
    nombre_completo: Texto
    departamento_id: int = Field(gt=0)


class Estado(Motivo):
    estatus: Literal["ACTIVO", "INACTIVO"]


class Nombre(Motivo):
    nombre_completo: Texto


def resumen(u):
    return dict(
        id=u.id,
        usuario=u.usuario,
        nombre_completo=u.nombre_completo,
        rol=u.rol,
        departamento_id=u.departamento_id,
        estatus=u.estatus,
        temporal=u.temporal_hasta is not None,
    )


def cuenta(db, uid, *, modificar=False):
    consulta = db.query(Usuario).filter_by(id=uid)
    if modificar:
        consulta = consulta.with_for_update()
    u = consulta.first()
    if not u:
        raise HTTPException(404, "Cuenta inexistente")
    if modificar and u.rol == "ADMIN":
        raise HTTPException(403, "Las cuentas de administrador están protegidas")
    return u


def tiene_turno(db, uid):
    return db.query(Sesion.id).filter_by(usuario_id=uid, estado="ACTIVA").first() is not None


def exigir_sin_turno(db, uid):
    if tiene_turno(db, uid):
        raise HTTPException(409, "El usuario tiene un turno abierto. Coordine su cierre normal.")


def guardar(db, actor, u, accion, motivo, **datos):
    resultado = resumen(u)
    auditar(
        db,
        actor,
        accion,
        [u.departamento_id],
        motivo,
        datos=dict(usuario_id=u.id, rol=u.rol, estatus=u.estatus, **datos),
    )
    db.commit()
    return resultado


def temporal(u, datos):
    clave = datos.password.get_secret_value()
    validar_clave(clave)
    if clave.strip() in datos.razon:
        raise HTTPException(422, "El motivo no puede contener la contraseña.")
    if u.password and verify_password(clave, u.password):
        raise HTTPException(422, "Elija una contraseña distinta de la actual.")
    u.password = get_password_hash(clave)
    u.temporal_hasta = datetime.now(UTC) + timedelta(hours=24)


@router.get("")
def directorio(
    db: BD,
    actor: Admin,
    buscar: str = Query("", max_length=150),
    departamento_id: int | None = None,
    offset: int = Query(0, ge=0),
):
    consulta = db.query(Usuario)
    if departamento_id is not None:
        consulta = consulta.filter_by(departamento_id=departamento_id)
    if buscar.strip():
        q = buscar.strip().lower()
        consulta = consulta.filter(
            or_(
                func.lower(Usuario.usuario).contains(q, autoescape=True),
                func.lower(Usuario.nombre_completo).contains(q, autoescape=True),
            )
        )
    total = consulta.count()
    filas = consulta.order_by(Usuario.usuario, Usuario.id).offset(offset).limit(20).all()
    resultado = {"total": total, "cuentas": [resumen(u) for u in filas]}
    areas = {u.departamento_id for u in filas} or {actor.departamento_id}
    auditar(db, actor, "LISTAR_USUARIOS", areas, "Directorio central", lectura=True)
    db.commit()
    return resultado


@router.get("/{uid}")
def detalle(uid: int, db: BD, actor: Admin):
    u = cuenta(db, uid)
    area = db.get(Departamento, u.departamento_id)
    acceso = perfil_valido(u, area) and u.estatus == "ACTIVO"
    areas = select(Departamento.codigo).where(Departamento.estado == "activo", Departamento.tipo == "operativo")
    if u.rol == ROL_SALA:
        areas = areas.join(AlcanceSala, AlcanceSala.departamento_visible_id == Departamento.id).where(
            AlcanceSala.sala_id == u.departamento_id
        )
    elif u.rol not in (GESTOR, "ADMIN"):
        areas = areas.where(Departamento.id == u.departamento_id)
    visibles = list(db.scalars(areas.order_by(Departamento.codigo))) if acceso else []
    permisos = []
    if acceso:
        if u.rol in ("ADMIN", "OPERADOR"):
            permisos.extend([f"Turnos y movimientos de {area.codigo}", "Historial operativo"])
        if u.rol == "ADMIN" or (u.rol == ROL_SALA and visibles):
            permisos.append("Sala Situacional · solo lectura")
        if u.rol in ("ADMIN", GESTOR):
            permisos.extend(
                [
                    "Consolidación y auditoría",
                    "Gestión de departamentos, puntos y permisos",
                    "Liberación de turnos con motivo",
                ]
            )
        permisos.extend(permisos_cuenta(db, u))
        if u.rol == "ADMIN":
            permisos.extend(["Administración de cuentas", "Importación masiva"])
    resultado = dict(**resumen(u), permisos=permisos, areas=visibles, turno=tiene_turno(db, uid))
    auditar(
        db,
        actor,
        "CONSULTAR_CUENTA",
        [u.departamento_id],
        "Revisión de permisos efectivos",
        lectura=True,
        datos={"usuario_id": uid},
    )
    db.commit()
    return resultado


@router.post("", status_code=201)
def crear(datos: Alta, db: BD, actor: Admin):
    area = db.query(Departamento).filter_by(id=datos.departamento_id).with_for_update(read=True).first()
    if not area or area.estado != "activo" or not rol_departamento(area):
        raise HTTPException(409, "Seleccione un departamento activo compatible")
    if datos.perfil_ss and (area.codigo != "SS" or area.tipo != "observacion"):
        raise HTTPException(409, "Los perfiles de gestión de Sala requieren SS")
    usuario = Usuario(
        usuario=datos.usuario,
        nombre_completo=datos.nombre_completo,
        departamento_id=area.id,
        rol=datos.perfil_ss or rol_departamento(area),
        estatus="ACTIVO",
    )
    temporal(usuario, datos)
    db.add(usuario)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "El usuario ya existe") from exc
    return guardar(db, actor, usuario, "CREAR_USUARIO", datos.razon)


@router.put("/{uid}/nombre")
def editar(uid: int, datos: Nombre, db: BD, actor: Admin):
    u = cuenta(db, uid, modificar=True)
    u.nombre_completo = datos.nombre_completo
    return guardar(db, actor, u, "EDITAR_USUARIO", datos.razon, campos=["nombre_completo"])


@router.put("/{uid}/estado")
def estado(uid: int, datos: Estado, db: BD, actor: Admin):
    u = cuenta(db, uid, modificar=True)
    exigir_sin_turno(db, uid)
    if u.estatus == datos.estatus:
        raise HTTPException(409, "La cuenta ya tiene ese estado")
    activar = datos.estatus == "ACTIVO"
    if activar and not perfil_valido(u, db.get(Departamento, u.departamento_id)):
        raise HTTPException(409, "El departamento o perfil no está habilitado")
    if not activar:
        retirar(db, u, actor, datos.razon)
    u.estatus = datos.estatus
    u.version_acceso += 1
    return guardar(db, actor, u, "ACTIVAR_USUARIO" if activar else "DESACTIVAR_USUARIO", datos.razon)


@router.put("/{uid}/clave")
def restablecer(uid: int, datos: Temporal, db: BD, actor: Admin):
    u = cuenta(db, uid, modificar=True)
    exigir_sin_turno(db, uid)
    temporal(u, datos)
    u.version_acceso += 1
    return guardar(db, actor, u, "RESTABLECER_CLAVE", datos.razon)
