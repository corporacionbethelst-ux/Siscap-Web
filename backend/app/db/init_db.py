import os
from pathlib import Path

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.seed import seed_database
from app.core.upload_config import get_upload_paths
from app.db.session import Base, engine

# IMPORTANTE: Importar todos los modelos para que SQLAlchemy los conozca
from app.models import models  # noqa


def init_db(*, inicializar: bool = False):
    """
    Inicializa la base de datos y el sistema de archivos:
    1. Verifica la versión del esquema PostgreSQL antes de cargar datos.
    2. Crea las carpetas de uploads.
    3. En producción solo el servicio inicializar carga datos.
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

    get_upload_paths()
    production = get_settings().ENVIRONMENT == "production"
    if inicializar or not production:
        with Session(engine) as db:
            seed_database(db, production=production, admin_password=os.environ.get("SISCAP_ADMIN_PASSWORD"))


if __name__ == "__main__":
    init_db(inicializar=True)
