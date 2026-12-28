from functools import lru_cache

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
def limitar_consultas(consulta):
    """Las rutas v6 usan el ámbito autenticado. Sin contexto se conserva DPP."""
    if not (consulta.is_select or consulta.is_update or consulta.is_delete) or consulta.is_column_load:
        return
    if consulta.execution_options.get("identificar_usuario") or consulta.session.info.get("central"):
        return
    consulta.statement = consulta.statement.options(*_filtros(consulta.session.info.get("ambito")))


@lru_cache(maxsize=128)
def _filtros(ambito):
    from app.models import models as m

    areas = ambito if ambito is not None else (m.id_departamento(),)
    filtros = [
        with_loader_criteria(modelo, modelo.departamento_id.in_(areas), include_aliases=True)
        for modelo in (m.Zona, m.PuntoControl, m.Sesion, m.MovimientoPersonal, m.MovimientoMaterial,
                       m.MovimientoVisitante, m.ImportacionLog, m.ImportacionPendiente)
    ]
    for modelo, permiso in (
        (m.Personal, m.PermisoPersonal), (m.Visitante, m.PermisoVisitante), (m.Vehiculo, m.PermisoVehiculo),
    ):
        visibles = select(permiso.identidad_id).where(permiso.departamento_id.in_(areas))
        filtros.append(with_loader_criteria(modelo, modelo.id.in_(visibles), include_aliases=True))
    eventos = select(m.EventoDepartamento.evento_id).where(m.EventoDepartamento.departamento_id.in_(areas))
    filtros.append(with_loader_criteria(
        m.Evento, m.Evento.id.in_(eventos) & ~m.Evento.tipo_evento.in_(["CENTRAL", "LECTURA"]), include_aliases=True
    ))
    # La administración v6 conserva las cuentas de Sala, sin exponer gestores centrales.
    usuarios = [*areas, m.id_departamento("SS")]
    filtros.append(with_loader_criteria(m.Usuario, m.Usuario.departamento_id.in_(usuarios), include_aliases=True))
    return tuple(filtros)


@event.listens_for(SessionLocal, "before_flush")
def asignar_departamento(db, contexto, objetos):
    """La API operativa no acepta el ámbito de escritura desde el cliente."""
    from app.models import models as m

    area = db.info.get("escritura")
    if area is None:
        return
    for fila in db.new:
        if isinstance(fila, (m.PuntoControl, m.Zona, m.ImportacionLog, m.PermisoVehiculo,
                             m.PermisoPersonal, m.PermisoVisitante)) and fila.departamento_id is None:
            fila.departamento_id = area


def get_db():
    """Dependency para inyectar la sesión de BD en los endpoints."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
