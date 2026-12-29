from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Form, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    autenticar,
    create_access_token,
    get_current_user,  # noqa: F401 - importado por los routers v6
    get_password_hash,
    validar_clave,
    validar_cuenta,
    verify_password,
)
from app.crud.auditoria import auditar
from app.crud.user import get_usuario_by_username
from app.db.session import get_db
from app.models.models import Usuario
from app.schemas.user import Token, UsuarioResponse

settings = get_settings()
router = APIRouter(prefix="/api/auth", tags=["Autenticación"])


@router.get("/entorno")
def entorno():
    # El paquete restaurado usa el modo endurecido de producción para evitar el seed.
    if settings.DATABASE_URL == "postgresql://copia@/siscap_validacion?host=/var/run/postgresql":
        return {"entorno": "copia"}
    return {"entorno": settings.ENVIRONMENT}


@router.post("/login", response_model=Token)
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
    nueva_clave: str | None = Form(None),
):
    usuario = get_usuario_by_username(db, usuario=form_data.username)
    if not usuario or not verify_password(form_data.password, usuario.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario o contraseña incorrectos",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if usuario.estatus != "ACTIVO":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Usuario inactivo o bloqueado")

    validar_cuenta(db, usuario)
    if usuario.temporal_hasta is not None:
        vencimiento = usuario.temporal_hasta
        if vencimiento.tzinfo is None:
            vencimiento = vencimiento.replace(tzinfo=UTC)
        if vencimiento <= datetime.now(UTC):
            raise HTTPException(403, "La clave temporal venció. Solicite otra al administrador.")
        if not nueva_clave:
            raise HTTPException(428, "Cambie la contraseña temporal para continuar.")
        validar_clave(nueva_clave)
        if verify_password(nueva_clave, usuario.password):
            raise HTTPException(422, "Elija una contraseña distinta de la temporal.")
        version = usuario.version_acceso
        db.refresh(usuario, with_for_update=True)
        if usuario.version_acceso != version or usuario.temporal_hasta is None:
            raise HTTPException(409, "La cuenta cambió. Inicie sesión nuevamente.")
        validar_cuenta(db, usuario)
        usuario.password = get_password_hash(nueva_clave)
        usuario.temporal_hasta = None
        usuario.version_acceso += 1
        auditar(
            db,
            usuario,
            "CAMBIAR_CLAVE",
            [usuario.departamento_id],
            "Sustitución de clave temporal",
            datos={"usuario_id": usuario.id},
        )
        db.flush()
    elif nueva_clave is not None:
        raise HTTPException(409, "La cuenta no tiene un cambio de contraseña pendiente.")
    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={
            "sub": usuario.usuario,
            "rol": usuario.rol,
            "departamento_id": usuario.departamento_id,
            "version_acceso": usuario.version_acceso,
        },
        expires_delta=access_token_expires,
    )
    if nueva_clave is not None:
        db.commit()
    return {"access_token": access_token, "token_type": "bearer"}


@router.get("/me", response_model=UsuarioResponse)
def read_users_me(current_user: Usuario = Depends(autenticar)):
    return current_user
