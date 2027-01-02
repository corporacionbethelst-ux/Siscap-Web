from datetime import UTC, datetime, timedelta

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from jose import jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.crud.auditoria import auditar
from app.db.session import get_db
from app.models.models import AlcanceSala, Departamento, Usuario

settings = get_settings()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="api/auth/login")

# ============================================================
# CATÁLOGO DE ROLES DEL SISTEMA (única fuente de verdad)
#   ADMIN           : control total (CRUD, liberación forzada, importación)
#   OPERADOR        : operativo — aislado a su punto_control activo
#   OBSERVADOR_SALA : Sala Situacional — solo lectura de las áreas habilitadas
#   GESTOR_CENTRAL  : gestión y consolidación a través de las rutas centrales
# ============================================================
GESTOR = "GESTOR_CENTRAL"
ROLES_SS = frozenset({"REPORTANTE_SS", "OPERADOR_SS", "SUPERVISOR_SS"})
ROLES_VALIDOS = {*ROLES_SS, "ADMIN", "OPERADOR", "OBSERVADOR_SALA", GESTOR}
ROL_OPERATIVO = "OPERADOR"
ROL_SALA = "OBSERVADOR_SALA"


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return pwd_context.verify(plain_password, hashed_password)
    except ValueError:
        # Un hash inválido en una cuenta heredada nunca habilita el inicio de sesión.
        return False


def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)


def create_access_token(data: dict, expires_delta: timedelta | None = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(UTC) + expires_delta
    else:
        expire = datetime.now(UTC) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    return encoded_jwt


def rol_departamento(area: Departamento):
    if area.tipo == "central" and area.codigo == "CENTRAL":
        return GESTOR
    return {"operativo": ROL_OPERATIVO, "observacion": ROL_SALA}.get(area.tipo)


def perfil_valido(usuario, area):
    return bool(
        area
        and area.estado == "activo"
        and (
            (usuario.rol == "ADMIN" and area.tipo == "operativo")
            or (usuario.rol in ROLES_SS and area.codigo == "SS" and area.tipo == "observacion")
            or (usuario.rol and usuario.rol == rol_departamento(area))
        )
    )


def validar_clave(clave: str):
    if len(clave.strip()) < 12 or len(clave.encode()) > 72 or "\x00" in clave:
        raise HTTPException(422, "Use al menos 12 caracteres y un máximo de 72 bytes.")


def validar_cuenta(db: Session, usuario: Usuario):
    area = db.get(Departamento, usuario.departamento_id, populate_existing=True)
    if usuario.estatus != "ACTIVO" or not perfil_valido(usuario, area):
        raise HTTPException(403, "Cuenta o departamento sin autorización")
    return area


def autenticar(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> Usuario:
    from jose import JWTError

    from app.crud.user import get_usuario_by_username

    for clave in ("central", "ambito", "escritura", "token_v6"):
        db.info.pop(clave, None)
    invalido = HTTPException(401, "Sesión inválida o vencida", headers={"WWW-Authenticate": "Bearer"})
    try:
        claims = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
            options={"require_exp": True, "require_sub": True},
        )
    except JWTError:
        raise invalido from None
    usuario = get_usuario_by_username(db, claims["sub"])
    if (
        not usuario
        or claims.get("rol") != usuario.rol
        or usuario.temporal_hasta is not None
        or claims.get("version_acceso", 0) != usuario.version_acceso
    ):
        raise invalido
    area = validar_cuenta(db, usuario)
    if "departamento_id" not in claims:
        # Compatibilidad acotada a tokens v6 firmados y aún vigentes, en su ámbito original.
        origen = {"ADMIN": "DPP", "OPERADOR": "DPP", ROL_SALA: "SS"}
        if origen.get(usuario.rol) != area.codigo:
            raise invalido
        db.info["token_v6"] = True
    elif claims["departamento_id"] != usuario.departamento_id:
        raise invalido
    return usuario


def habilitar_central(db: Session, usuario: Usuario):
    if usuario.rol not in ("ADMIN", GESTOR):
        raise HTTPException(403, "Se requiere gestión central")
    if db.info.get("token_v6"):
        raise HTTPException(401, "Inicie sesión de nuevo para acceder a Central")
    db.info["central"] = True
    return usuario


def require_central(usuario: Usuario = Depends(autenticar), db: Session = Depends(get_db)):
    return habilitar_central(db, usuario)


def require_dept_access(
    depto_id: int, usuario: Usuario = Depends(require_central), db: Session = Depends(get_db)
) -> Departamento:
    """Resuelve el destino explícito solo tras autorizar la administración transversal."""
    area = db.get(Departamento, depto_id)
    if area is None:
        raise HTTPException(404, "Departamento inexistente")
    return area


def get_current_user(
    request: Request, usuario: Usuario = Depends(autenticar), db: Session = Depends(get_db)
) -> Usuario:
    if usuario.rol in ROLES_SS:
        raise HTTPException(403, "Este perfil solo opera en la gestión de Sala")
    if usuario.rol == GESTOR:
        raise HTTPException(403, "El gestor opera mediante las rutas centrales")
    if usuario.rol == ROL_SALA:
        areas = tuple(
            i
            for (i,) in db.query(Departamento.id)
            .join(AlcanceSala, AlcanceSala.departamento_visible_id == Departamento.id)
            .filter(
                AlcanceSala.sala_id == usuario.departamento_id,
                Departamento.tipo == "operativo",
                Departamento.estado == "activo",
            )
            .order_by(Departamento.id)
        )
        if not areas:
            raise HTTPException(403, "Sala sin departamentos autorizados")
        db.info["ambito"] = areas
        if request.method == "GET" or request.url.path.startswith("/api/historial/"):
            auditar(
                db,
                usuario,
                "CONSULTA_SALA",
                areas,
                "Supervisión de Sala",
                lectura=True,
                datos={"ruta": request.scope["route"].path},
            )
            db.commit()
    else:
        db.info["ambito"] = (usuario.departamento_id,)
        db.info["escritura"] = usuario.departamento_id
    return usuario


def verify_admin(current_user: Usuario = Depends(get_current_user)) -> Usuario:
    """Dependencia canónica de rol ADMIN (antes duplicada en 3 routers).

    Única fuente de verdad para rutas de escritura administrativa.
    """
    if current_user.rol != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acceso denegado. Se requiere rol de administrador.",
        )
    return current_user


def require_operativo(current_user: Usuario = Depends(get_current_user)) -> Usuario:
    """Dependencia para MUTACIONES operativas del módulo Protección y Prevención.

    Regla de modularidad: OBSERVADOR_SALA es estrictamente de SOLO LECTURA;
    cualquier intento de escribir (crear/editar/eliminar) desde ese rol se
    rechaza con 403 explícito. El OPERADOR conserva su flujo normal aislado
    a su punto_control; el ADMIN mantiene control total.
    """
    if current_user.rol == ROL_SALA:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Sala Situacional es un módulo de SOLO LECTURA: no puede crear, "
                "actualizar ni eliminar datos de Protección y Prevención."
            ),
        )
    return current_user
