"""Bases efímeras para probar el esquema real sin migrar la BD de la aplicación."""

import os
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url


@contextmanager
def postgres_temporal():
    url = make_url(os.environ["TEST_POSTGRES_URL"])
    if url.get_backend_name() != "postgresql" or url.query:
        raise ValueError("Use una URL PostgreSQL de pruebas sin parámetros")
    nombre = f"siscap_test_{uuid4().hex}"
    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    engine = create_engine(url.set(database=nombre))
    try:
        with admin.connect() as conexion:
            conexion.exec_driver_sql(f"CREATE DATABASE {nombre}")
            try:
                yield engine
            finally:
                engine.dispose()
                conexion.exec_driver_sql(f"DROP DATABASE {nombre}")
    finally:
        admin.dispose()


def alembic(engine, *args):
    # Proceso separado para que Alembic no herede el Settings de SQLite en caché.
    subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=Path(__file__).resolve().parents[1],
        env={**os.environ, "DATABASE_URL": engine.url.render_as_string(hide_password=False)},
        check=True,
    )
