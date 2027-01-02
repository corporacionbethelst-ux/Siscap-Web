from sqlalchemy.orm import Session

from app.core.security import ROLES_SS, get_password_hash
from app.crud.auditoria import auditar
from app.models.models import (
    EmpresaForanea,
    Evento,
    Gerencia,
    PuntoControl,
    Sesion,
    Usuario,
    id_departamento,
)
from app.schemas.admin import UsuarioAdminResponse, UsuarioCreate, UsuarioUpdate


# ============================================================
# USUARIOS
# ============================================================
def get_usuarios(db: Session, actor):
    filas = db.query(Usuario).filter(Usuario.rol.notin_(ROLES_SS)).order_by(Usuario.id).all()
    areas = {u.departamento_id for u in filas}
    if areas - {actor.departamento_id}:
        auditar(db, actor, "LISTAR_USUARIOS", areas, "Administración de cuentas DPP y Sala", lectura=True)
        resultado = [UsuarioAdminResponse.model_validate(u) for u in filas]
        db.commit()
        return resultado
    return filas

def get_usuario_by_id(db: Session, usuario_id: int):
    return db.query(Usuario).filter(Usuario.id == usuario_id).first()

def crear_usuario(db: Session, data: UsuarioCreate, actor):
    # Verificar si el usuario ya existe
    usuarios = db.query(Usuario).execution_options(identificar_usuario=True)
    existente = usuarios.filter(Usuario.usuario == data.usuario).first()
    if existente:
        raise ValueError("El usuario ya existe")

    usuario = Usuario(
        usuario=data.usuario,
        password=get_password_hash(data.password),
        nombre_completo=data.nombre_completo,
        rol=data.rol,
        departamento_id=id_departamento("SS" if data.rol == "OBSERVADOR_SALA" else "DPP"),
        estatus="ACTIVO"
    )
    db.add(usuario)
    db.flush()
    auditar(db, actor, "CREAR_USUARIO", [usuario.departamento_id], "Alta desde Administración",
            datos={"usuario_id": usuario.id, "rol": usuario.rol})
    db.commit()
    db.refresh(usuario)
    return usuario

def actualizar_usuario(db: Session, usuario_id: int, data: UsuarioUpdate, actor):
    usuario = db.query(Usuario).filter_by(id=usuario_id).with_for_update().first()
    if not usuario or usuario.rol in ROLES_SS:
        raise ValueError("Usuario no encontrado")

    origen = usuario.departamento_id
    update_data = data.model_dump(exclude_unset=True)

    # Si hay contraseña, hashearla
    if update_data.get("password"):
        if usuario.temporal_hasta is not None:
            raise ValueError("Restablezca la contraseña temporal en Central → Usuarios")
        update_data["password"] = get_password_hash(update_data["password"])
    elif "password" in update_data:
        del update_data["password"]

    if "rol" in update_data and not update_data["rol"]:
        raise ValueError("El rol es obligatorio")
    cambia_rol = update_data.get("rol", usuario.rol) != usuario.rol
    cambia_estado = update_data.get("estatus", usuario.estatus) != usuario.estatus
    if usuario.id == actor.id and (cambia_rol or cambia_estado):
        raise ValueError("No puede cambiar su propio perfil o estado")
    if cambia_rol or cambia_estado or "password" in update_data:
        if db.query(Sesion).filter_by(usuario_id=usuario.id, estado="ACTIVA").first():
            raise ValueError("El usuario tiene un turno abierto")
        usuario.version_acceso += 1
    if cambia_rol:
        update_data["departamento_id"] = id_departamento("SS" if update_data["rol"] == "OBSERVADOR_SALA" else "DPP")
    for field, value in update_data.items():
        setattr(usuario, field, value)

    db.flush()
    areas = {origen, usuario.departamento_id}
    auditar(db, actor, "EDITAR_USUARIO", areas, "Administración de cuentas DPP y Sala",
            datos={"usuario_id": usuario.id, "rol": usuario.rol, "estatus": usuario.estatus,
                   "campos": sorted(update_data)})
    db.commit()
    db.refresh(usuario)
    return usuario

# ============================================================
# CATÁLOGOS
# ============================================================
def get_puntos_control(db: Session):
    return db.query(PuntoControl).order_by(PuntoControl.nombre).all()

def get_gerencias(db: Session):
    return db.query(Gerencia).order_by(Gerencia.nombre).all()

def get_empresas_foraneas(db: Session):
    return db.query(EmpresaForanea).order_by(EmpresaForanea.nombre).all()

def crear_punto_control(db: Session, nombre: str):
    existente = db.query(PuntoControl).filter(PuntoControl.nombre == nombre).first()
    if existente:
        raise ValueError("El punto de control ya existe")
    pc = PuntoControl(nombre=nombre, estatus="ACTIVO")
    db.add(pc)
    db.commit()
    db.refresh(pc)
    return pc

def crear_gerencia(db: Session, nombre: str):
    existente = db.query(Gerencia).filter(Gerencia.nombre == nombre).first()
    if existente:
        raise ValueError("La gerencia ya existe")
    ger = Gerencia(nombre=nombre, estatus="ACTIVO")
    db.add(ger)
    db.commit()
    db.refresh(ger)
    return ger

def crear_empresa_foranea(db: Session, nombre: str):
    existente = db.query(EmpresaForanea).filter(EmpresaForanea.nombre == nombre).first()
    if existente:
        raise ValueError("La empresa ya existe")
    emp = EmpresaForanea(nombre=nombre, estatus="ACTIVO")
    db.add(emp)
    db.commit()
    db.refresh(emp)
    return emp

# ============================================================
# SESIONES
# ============================================================
def get_sesiones(db: Session, limit: int = 100):
    return db.query(Sesion).order_by(Sesion.hora_inicio.desc()).limit(limit).all()

# ============================================================
# EVENTOS (AUDITORÍA)
# ============================================================
def get_eventos(db: Session, limit: int = 200):
    return db.query(Evento).order_by(Evento.fecha.desc(), Evento.hora.desc()).limit(limit).all()
