from functools import cache

from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import DeclarativeBase, sessionmaker, with_loader_criteria

from app.core.config import get_settings

settings = get_settings()

# Los parámetros de pooling (pool_size/max_overflow) SOLO son válidos en
# dialectos con QueuePool (PostgreSQL/MySQL). En SQLite (usado por la suite
# de tests en memoria) provocarían TypeError, así que se aplican condicional-
# mente sin cambiar el comportamiento de producción.
_is_sqlite = settings.DATABASE_URL.startswith("sqlite")

if _is_sqlite:
    engine = create_engine(
        settings.DATABASE_URL,
        connect_args={"check_same_thread": False},
        echo=settings.DEBUG,
    )
else:
    engine = create_engine(
        settings.DATABASE_URL,
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=20,
        echo=settings.DEBUG,
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


@event.listens_for(SessionLocal, "do_orm_execute")
def limitar_consultas_v6(consulta):
    """Durante la transición solo se publica la operación de DPP, también en Sala."""
    if not (consulta.is_select or consulta.is_update or consulta.is_delete) or consulta.is_column_load:
        return
    consulta.statement = consulta.statement.options(*_filtros_v6())


@cache
def _filtros_v6():
    # Solo se reutiliza la expresión SQL. Los permisos se consultan en cada ejecución.
    from app.models import models as m

    dpp = m.id_departamento()
    filtros = [
        with_loader_criteria(modelo, modelo.departamento_id == dpp, include_aliases=True)
        for modelo in (m.Zona, m.PuntoControl, m.Sesion, m.MovimientoPersonal, m.MovimientoMaterial,
                       m.MovimientoVisitante, m.ImportacionLog)
    ]
    for modelo, permiso in (
        (m.Personal, m.PermisoPersonal), (m.Visitante, m.PermisoVisitante), (m.Vehiculo, m.PermisoVehiculo),
    ):
        visibles = select(permiso.identidad_id).where(permiso.departamento_id == dpp)
        filtros.append(with_loader_criteria(modelo, modelo.id.in_(visibles), include_aliases=True))
    eventos = select(m.EventoDepartamento.evento_id).where(m.EventoDepartamento.departamento_id == dpp)
    filtros.append(with_loader_criteria(m.Evento, m.Evento.id.in_(eventos), include_aliases=True))
    filtros.append(with_loader_criteria(
        m.Usuario, m.Usuario.departamento_id.in_([dpp, m.id_departamento("SS")]), include_aliases=True,
    ))
    return tuple(filtros)


def get_db():
    """Dependency para inyectar la sesión de BD en los endpoints."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
