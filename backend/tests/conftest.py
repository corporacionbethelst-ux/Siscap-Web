"""Pruebas API con SQLite en memoria o PostgreSQL efímero migrado con Alembic."""
import os
import sys

# --- Entorno ANTES de importar app (config.py exige DATABASE_URL/SECRET_KEY) ---
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["SECRET_KEY"] = "test-secret-key-no-usar-en-produccion"
os.environ["DEBUG"] = "false"
os.environ.setdefault("ENVIRONMENT", "test")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from app.core.security import get_password_hash
from app.core.seed import seed_departamentos
from app.db.session import Base, SessionLocal, get_db
from app.main import app as fastapi_app
from app.models.models import (
    PermisoPersonal,
    Personal,
    PuntoControl,
    Turno,
    Usuario,
    Zona,
    id_departamento,
)
from tests.postgres import alembic, postgres_temporal


# ============================================================
@pytest.fixture(scope="session")
def motor():
    if os.environ.get("TEST_POSTGRES_URL"):
        with postgres_temporal() as engine:
            alembic(engine, "upgrade", "head")
            yield engine
        return

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    with engine.connect() as conn:
        conn.exec_driver_sql("PRAGMA foreign_keys = ON")
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture()
def db(motor):
    with SessionLocal(bind=motor) as session:
        yield session


@pytest.fixture()
def client(db):
    """TestClient con get_db apuntando a la BD de prueba.

    IMPORTANTE: se construye SIN el gestor de contexto (`with`) para NO
    disparar el lifespan de la app. El lifespan ejecuta init_db() sobre el
    engine global (DATABASE_URL=sqlite:///:memory: -> otra BD en memoria
    distinta) y sembraría zonas/puntos duplicados que contaminan los tests
    al compartir la misma conexión StaticPool por nombre de tabla.
    Para pruebas de arranque real existe el fixture `client_lifespan`.
    """
    def _override_get_db():
        yield db

    fastapi_app.dependency_overrides[get_db] = _override_get_db
    c = TestClient(fastapi_app)
    try:
        yield c
    finally:
        fastapi_app.dependency_overrides.clear()


@pytest.fixture()
def client_lifespan():
    """TestClient con lifespan activo e init_db neutralizado.

    Permite ejercitar el ciclo de vida real de la app (startup/shutdown)
    sin tocar ninguna base de datos: se parcha app.main.init_db.
    """
    import app.main as app_main

    original_init_db = app_main.init_db
    app_main.init_db = lambda: None
    try:
        with TestClient(fastapi_app) as c:
            yield c
    finally:
        app_main.init_db = original_init_db


# ============================================================
# Seed determinístico (se repite por test con limpieza total)
# ============================================================
@pytest.fixture(autouse=True)
def seed(db, claves):
    """Limpieza total + datos mínimos necesarios para todos los escenarios.

    Se borran TODAS las tablas del dominio (no solo las maestras) porque el
    endpoint de apertura hace commit dentro del request y podría dejar filas
    persistidas que contaminarían el test siguiente (bloqueo exclusivo falso).
    """
    for tabla in reversed(Base.metadata.sorted_tables):
        db.execute(tabla.delete())
    db.commit()

    seed_departamentos(db)
    # Turnos (mismos códigos del seed real)
    db.add_all([
        Turno(codigo="D", nombre="DIURNO (7AM-3PM)", hora_inicio="07:00",
              hora_fin="15:00", duracion_horas=8, cruza_medianoche=False, activo=True),
        Turno(codigo="V", nombre="VESPERTINO (3PM-11PM)", hora_inicio="15:00",
              hora_fin="23:00", duracion_horas=8, cruza_medianoche=False, activo=True),
        Turno(codigo="N", nombre="NOCTURNO (11PM-7AM)", hora_inicio="23:00",
              hora_fin="07:00", duracion_horas=8, cruza_medianoche=True, activo=True),
        Turno(codigo="24H", nombre="24 HORAS (7AM-7AM)", hora_inicio="07:00",
              hora_fin="07:00", duracion_horas=24, cruza_medianoche=True, activo=True),
    ])

    # Zona + puntos de control
    zona = Zona(nombre="Macagua", descripcion="Planta Macagua", estatus="ACTIVO")
    db.add(zona)
    db.flush()
    db.add_all([
        PuntoControl(nombre="PRINCIPAL", estatus="ACTIVO", zona_id=zona.id),
        PuntoControl(nombre="PERIMETRAL", estatus="ACTIVO", zona_id=zona.id),
    ])

    # Personal maestro (supervisor y centralista exigidos en apertura)
    db.add_all([
        Personal(permisos=[PermisoPersonal(puede_editar=True)],
                 cedula="V-10.000.001", nombres="PEDRO SUPERVISOR", empresa="CVG",
                 gerencia="SEGURIDAD", tipo="INTERNO", estatus="ACTIVO"),
        Personal(permisos=[PermisoPersonal(puede_editar=True)],
                 cedula="V-10.000.002", nombres="MARIA CENTRALISTA", empresa="CVG",
                 gerencia="OPERACIONES", tipo="INTERNO", estatus="ACTIVO"),
        Personal(permisos=[PermisoPersonal(puede_editar=True)],
                 cedula="V-10.000.003", nombres="LUIS TRABAJADOR", empresa="CVG",
                 gerencia="MANTENIMIENTO", tipo="INTERNO", estatus="ACTIVO"),
    ])

    # Un usuario por rol
    db.add_all([
        Usuario(usuario="admin_test", password=claves["ADMIN"],
                nombre_completo="Administrador Test", rol="ADMIN", estatus="ACTIVO"),
        Usuario(usuario="operador_test", password=claves["OPERADOR"],
                nombre_completo="Operador Test", rol="OPERADOR", estatus="ACTIVO"),
        Usuario(usuario="sala_test", password=claves["OBSERVADOR_SALA"],
                nombre_completo="Observador Sala", departamento_id=id_departamento("SS"),
                rol="OBSERVADOR_SALA", estatus="ACTIVO"),
    ])
    db.commit()
    yield


# ============================================================
# Helpers de autenticación
# ============================================================
CREDS = {
    "ADMIN": ("admin_test", "admin123"),
    "OPERADOR": ("operador_test", "oper123"),
    "OBSERVADOR_SALA": ("sala_test", "sala123"),
}


@pytest.fixture(scope="session")
def claves():
    """Reutiliza los hashes de las credenciales fijas sin omitir la verificación de login."""
    return {rol: get_password_hash(password) for rol, (_, password) in CREDS.items()}


def token_for(client: TestClient, rol: str) -> dict:
    """Obtiene cabecera Authorization Bearer para el rol dado (vía login real)."""
    usuario, password = CREDS[rol]
    r = client.post("/api/auth/login", data={"username": usuario, "password": password})
    assert r.status_code == 200, f"Login falló para {rol}: {r.text}"
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def auth_admin(client):
    return token_for(client, "ADMIN")


@pytest.fixture()
def auth_operador(client):
    return token_for(client, "OPERADOR")


@pytest.fixture()
def auth_sala(client):
    return token_for(client, "OBSERVADOR_SALA")


# ============================================================
# Payload canónico de apertura de sesión
# ============================================================
@pytest.fixture()
def apertura_payload():
    return {
        "zona": "Macagua",
        "punto_control": "PRINCIPAL",
        "grupo_trabajo": "A",
        "turno_codigo": "D",
        "supervisor_cedula": "V-10.000.001",
        "centralista_cedula": "V-10.000.002",
        "forzar_zona": False,
        "razon_forzado": None,
    }
