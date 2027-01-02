"""Administración central. Las bajas conservan los datos operativos y el historial."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import ROLES_SS, require_central, require_dept_access, rol_departamento
from app.crud.auditoria import auditar
from app.db.session import get_db
from app.models.models import (
    AlcanceSala,
    Departamento,
    PermisoPersonal,
    PermisoVehiculo,
    PermisoVisitante,
    Personal,
    PuntoControl,
    Sesion,
    Usuario,
    Vehiculo,
    Visitante,
    Zona,
)
from app.schemas.central import (
    Adscripcion,
    Alcance,
    AltaDepartamento,
    AltaPunto,
    CambioDepartamento,
    DepartamentoVista,
    Motivo,
    Permiso,
)
from app.ss.permisos import retirar

router = APIRouter(prefix="/api/departamentos", tags=["Departamentos"])
Actor = Annotated[Usuario, Depends(require_central)]
BD = Annotated[Session, Depends(get_db)]
Area = Annotated[Departamento, Depends(require_dept_access)]
Catalogo = Literal["personal", "vehiculos", "visitantes"]
CATALOGOS = {
    "personal": (Personal, PermisoPersonal, Personal.cedula),
    "vehiculos": (Vehiculo, PermisoVehiculo, Vehiculo.placa),
    "visitantes": (Visitante, PermisoVisitante, Visitante.cedula),
}


def guardar(db, actor, accion, ids, razon, **datos):
    auditar(db, actor, accion, ids, razon, datos=datos)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Conflicto al guardar los cambios") from exc


def operativo(area):
    if area.tipo != "operativo":
        raise HTTPException(409, "Se requiere un departamento operativo")


@router.get("", response_model=list[DepartamentoVista])
def listar(db: BD, actor: Actor):
    filas = db.query(Departamento).order_by(Departamento.orden, Departamento.id).all()
    auditar(db, actor, "LISTAR_DEPARTAMENTOS", [d.id for d in filas], "Consulta del catálogo", lectura=True)
    resultado = [DepartamentoVista.model_validate(d) for d in filas]
    db.commit()
    return resultado


@router.get("/{depto_id}", response_model=DepartamentoVista)
def detalle(db: BD, actor: Actor, area: Area):
    auditar(db, actor, "VER_DEPARTAMENTO", [area.id], "Consulta de departamento", lectura=True)
    db.commit()
    return area


@router.post("", response_model=DepartamentoVista, status_code=201)
def crear(datos: AltaDepartamento, db: BD, actor: Actor):
    area = Departamento(tipo="operativo", **datos.model_dump(exclude={"razon"}))
    db.add(area)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Código de departamento ocupado") from exc
    guardar(db, actor, "CREAR_DEPARTAMENTO", [area.id], datos.razon, codigo=area.codigo, estado=area.estado)
    return area


@router.patch("/{depto_id}", response_model=DepartamentoVista)
def editar(datos: CambioDepartamento, db: BD, actor: Actor, area: Area):
    db.refresh(area, with_for_update=True)
    cambios = datos.model_dump(exclude={"razon"}, exclude_none=True)
    if not cambios:
        raise HTTPException(422, "No hay cambios")
    if cambios.get("estado", area.estado) != "activo":
        if area.codigo in {"DPP", "SS", "CENTRAL"}:
            raise HTTPException(409, "Departamento esencial protegido")
        if db.query(Sesion).filter_by(departamento_id=area.id, estado="ACTIVA").first():
            raise HTTPException(409, "Quedan sesiones activas")
    anterior = {k: getattr(area, k) for k in cambios}
    for campo, valor in cambios.items():
        setattr(area, campo, valor)
    guardar(db, actor, "EDITAR_DEPARTAMENTO", [area.id], datos.razon, anterior=anterior, nuevo=cambios)
    return area


@router.delete("/{depto_id}", response_model=DepartamentoVista)
def desactivar(datos: Motivo, db: BD, actor: Actor, area: Area):
    return editar(CambioDepartamento(estado="inactivo", razon=datos.razon), db, actor, area)


@router.get("/{depto_id}/configuracion")
def configuracion(db: BD, actor: Actor, area: Area):
    puntos = (
        select(
            PuntoControl.id, PuntoControl.nombre, PuntoControl.estatus, PuntoControl.zona_id, Zona.nombre.label("zona")
        )
        .outerjoin(Zona, Zona.id == PuntoControl.zona_id)
        .where(PuntoControl.departamento_id == area.id)
    )
    usuarios = select(Usuario.id, Usuario.usuario, Usuario.rol, Usuario.estatus).where(
        Usuario.departamento_id == area.id
    )
    salas = select(AlcanceSala.sala_id).where(AlcanceSala.departamento_visible_id == area.id)
    datos = {
        "usuarios": [dict(u) for u in db.execute(usuarios.order_by(Usuario.id)).mappings()],
        "puntos": [dict(p) for p in db.execute(puntos.order_by(PuntoControl.id)).mappings()],
        "salas": list(db.scalars(salas)),
    }
    auditar(db, actor, "VER_CONFIGURACION", [area.id], "Supervisión de asignaciones", lectura=True)
    db.commit()
    return datos


@router.get("/{depto_id}/permisos/{catalogo}")
def listar_permisos(
    catalogo: Catalogo,
    db: BD,
    actor: Actor,
    area: Area,
    limite: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    operativo(area)
    modelo, relacion, clave = CATALOGOS[catalogo]
    stmt = (
        select(modelo.id, clave.label("identificador"), relacion.puede_editar)
        .outerjoin(relacion, and_(relacion.identidad_id == modelo.id, relacion.departamento_id == area.id))
        .order_by(modelo.id)
        .limit(limite)
        .offset(offset)
    )
    filas = [
        {"id": i, "identificador": valor, "acceso": None if editar is None else "edicion" if editar else "lectura"}
        for i, valor, editar in db.execute(stmt)
    ]
    auditar(
        db,
        actor,
        "VER_PERMISOS",
        [area.id],
        "Revisión del catálogo global",
        lectura=True,
        datos={"catalogo": catalogo, "limite": limite, "offset": offset},
    )
    db.commit()
    return filas


@router.put("/{depto_id}/usuarios/{usuario_id}")
def asignar(usuario_id: int, datos: Adscripcion, db: BD, actor: Actor, area: Area):
    # Solo ADMIN delega privilegios centrales. No permitir elevarse ni modificar otros administradores.
    if actor.rol != "ADMIN" or actor.id == usuario_id:
        raise HTTPException(403, "Asignación reservada a un administrador distinto")
    db.refresh(area, with_for_update={"read": True})
    usuario = db.query(Usuario).filter_by(id=usuario_id).with_for_update().first()
    if usuario is None:
        raise HTTPException(404, "Usuario inexistente")
    if usuario.rol == "ADMIN":
        raise HTTPException(403, "No se puede reasignar un administrador")
    perfil_ss = area.codigo == "SS" and area.tipo == "observacion" and datos.rol in ROLES_SS
    if (not perfil_ss and rol_departamento(area) != datos.rol) or area.estado != "activo":
        raise HTTPException(409, "El destino no admite ese rol")
    if db.query(Sesion).filter_by(usuario_id=usuario_id, estado="ACTIVA").first():
        raise HTTPException(409, "El usuario tiene un turno abierto")
    origen, previo = usuario.departamento_id, usuario.rol
    retirar(db, usuario, actor, datos.razon)
    usuario.version_acceso += 1
    usuario.departamento_id, usuario.rol = area.id, datos.rol
    guardar(
        db,
        actor,
        "ASIGNAR_USUARIO",
        [origen, area.id],
        datos.razon,
        usuario_id=usuario_id,
        origen=origen,
        destino=area.id,
        rol_anterior=previo,
        rol=datos.rol,
    )
    return {"usuario_id": usuario_id, "departamento_id": area.id, "rol": datos.rol}


@router.put("/{depto_id}/sala/{sala_id}")
def alcance_sala(sala_id: int, datos: Alcance, db: BD, actor: Actor, area: Area):
    operativo(area)
    sala = db.get(Departamento, sala_id)
    if not sala or sala.tipo != "observacion":
        raise HTTPException(404, "Sala inexistente")
    asignacion = db.get(AlcanceSala, (sala_id, area.id))
    if datos.autorizado and not asignacion:
        db.add(AlcanceSala(sala_id=sala_id, departamento_visible_id=area.id))
    if not datos.autorizado and asignacion:
        db.delete(asignacion)
    guardar(db, actor, "ALCANCE_SALA", [area.id, sala_id], datos.razon, autorizado=datos.autorizado, sala_id=sala_id)
    return {"autorizado": datos.autorizado}


@router.put("/{depto_id}/permisos/{catalogo}/{identidad_id}")
def permisos(
    catalogo: Catalogo,
    identidad_id: int,
    datos: Permiso,
    db: BD,
    actor: Actor,
    area: Area,
):
    operativo(area)
    modelo, relacion, _ = CATALOGOS[catalogo]
    if not db.get(modelo, identidad_id):
        raise HTTPException(404, "Identidad inexistente")
    permiso = db.get(relacion, (area.id, identidad_id), with_for_update=True)
    if datos.acceso == "revocar":
        if permiso:
            db.delete(permiso)
    else:
        if not permiso:
            permiso = relacion(departamento_id=area.id, identidad_id=identidad_id)
            db.add(permiso)
        permiso.puede_editar = datos.acceso == "edicion"
    guardar(
        db,
        actor,
        "PERMISO_MAESTRO",
        [area.id],
        datos.razon,
        catalogo=catalogo,
        identidad_id=identidad_id,
        acceso=datos.acceso,
    )
    return {"acceso": datos.acceso}


@router.post("/{depto_id}/puntos", status_code=201)
def crear_punto(datos: AltaPunto, db: BD, actor: Actor, area: Area):
    operativo(area)
    zona = None
    if datos.zona:
        zona = db.query(Zona).filter_by(departamento_id=area.id, nombre=datos.zona.upper()).first()
        if not zona:
            zona = Zona(nombre=datos.zona.upper(), departamento_id=area.id)
            db.add(zona)
    punto = PuntoControl(nombre=datos.nombre.upper(), departamento_id=area.id)
    if zona is not None:
        punto.zona = zona
    db.add(punto)
    guardar(db, actor, "ALTA_PUNTO", [area.id], datos.razon, nombre=punto.nombre, zona=datos.zona)
    return {"id": punto.id, "zona_id": punto.zona_id, "departamento_id": area.id}
