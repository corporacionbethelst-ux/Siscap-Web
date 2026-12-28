from pathlib import Path

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy.orm import Session

from app.core.seed import seed_database
from app.core.upload_config import get_upload_paths
from app.db.session import Base, engine

# IMPORTANTE: Importar todos los modelos para que SQLAlchemy los conozca
from app.models import models  # noqa


def init_db():
    """
    Inicializa la base de datos y el sistema de archivos:
    1. Verifica la versión del esquema PostgreSQL antes de cargar datos.
    2. Crea las carpetas de uploads.
    3. Ejecuta el script de datos iniciales (seed).
    """
    print("🔄 Inicializando base de datos...")

    if engine.dialect.name == "postgresql":
        # create_all no transforma tablas existentes y dejaría un esquema v6 incompleto.
        config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
        esperada = ScriptDirectory.from_config(config).get_current_head()
        with engine.connect() as conn:
            actual = MigrationContext.configure(conn).get_current_revision()
        if actual != esperada:
            raise RuntimeError(
                f"Se requiere la revisión {esperada} (actual: {actual}). "
                "Consulte migrations/README antes de migrar con Alembic."
            )
    else:
        Base.metadata.create_all(bind=engine)

    # 2. Crear carpetas de uploads (NUEVO)
    try:
        paths = get_upload_paths()
        print(f"✅ Carpetas de uploads creadas en: {paths['base']}")
    except Exception as e:
        print(f"⚠️ Error al crear carpetas de uploads: {e}")

    # 3. Cargar datos iniciales
    try:
        with Session(engine) as db:
            seed_database(db)
        print("✅ Datos iniciales cargados correctamente.")
    except Exception as e:
        print(f"⚠️ Error al cargar datos iniciales: {e}")
