"""Validación de la línea base y del índice parcial sobre PostgreSQL real."""

import os
from datetime import datetime

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app.db.session import Base
from app.models.models import Sesion
from tests.postgres import alembic, postgres_temporal

pytestmark = pytest.mark.skipif(not os.environ.get("TEST_POSTGRES_URL"), reason="Requiere TEST_POSTGRES_URL")


def test_migracion_desde_cero_y_reversion():
    with postgres_temporal() as engine:
        alembic(engine, "upgrade", "head")
        assert set(inspect(engine).get_table_names()) == {*Base.metadata.tables, "alembic_version"}
        alembic(engine, "check")
        alembic(engine, "downgrade", "base")
        assert inspect(engine).get_table_names() == ["alembic_version"]
        alembic(engine, "upgrade", "head")
        alembic(engine, "check")


def test_adopcion_v6_con_datos():
    # Fijar la estructura v6 aunque el modelo cambie en revisiones futuras.
    with postgres_temporal() as engine:
        alembic(engine, "upgrade", "0001_siscap_v6")
        alembic(engine, "stamp", "base")
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO zonas (nombre) VALUES ('ZONA ANTERIOR')"))
        alembic(engine, "stamp", "0001_siscap_v6")
        alembic(engine, "upgrade", "head")
        alembic(engine, "check")
        with engine.connect() as conn:
            assert conn.scalars(text("SELECT nombre FROM zonas")).all() == ["ZONA ANTERIOR"]


def test_indice_parcial_rechaza_segunda_activa(db):
    # Escribir sin pasar por la comprobación previa del CRUD prueba la garantía de la BD.
    for estado in ("CERRADA", "LIBERADA_ADMIN", "ACTIVA"):
        db.add(Sesion(punto_control="PRINCIPAL", hora_inicio=datetime.now(), estado=estado))
    db.commit()
    db.add(Sesion(punto_control="PRINCIPAL", hora_inicio=datetime.now(), estado="ACTIVA"))
    with pytest.raises(IntegrityError) as error:
        db.commit()
    assert error.value.orig.diag.constraint_name == "uq_sesion_activa_por_punto"
    db.rollback()
    assert db.query(Sesion).filter_by(estado="ACTIVA").count() == 1
