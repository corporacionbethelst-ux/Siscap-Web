"""Validación de la línea base y del índice parcial sobre PostgreSQL real."""

import os
from datetime import datetime
from subprocess import CalledProcessError

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app.db.session import Base
from app.models.models import PuntoControl, Sesion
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
            conn.execute(
                text("""
                INSERT INTO zonas (nombre) VALUES ('ZONA ANTERIOR');
                INSERT INTO puntos_control (nombre, zona_id) VALUES ('Principal', 1);
                INSERT INTO usuarios (usuario, password, nombre_completo, rol) VALUES
                    ('operador', 'inactivo', 'Prueba', 'OPERADOR'),
                    ('sala', 'inactivo', 'Prueba', 'OBSERVADOR_SALA');
                INSERT INTO sesiones (usuario_id, punto_control, estado, hora_inicio)
                    VALUES (1, ' PRINCIPAL ', 'ACTIVA', now());
                INSERT INTO movimientos_personal (sesion_id, fecha, hora, cedula, tipo_movimiento)
                    VALUES (1, CURRENT_DATE, '10:00:00', '123', 'ENTRADA');
                INSERT INTO eventos (sesion_id, usuario, tipo_evento, accion, fecha, hora)
                    VALUES (1, 'operador', 'PRUEBA', 'HISTORICO', CURRENT_DATE, '10:00:00');
                INSERT INTO personal (cedula,nombres) VALUES ('123','Persona');
                INSERT INTO visitantes (cedula,nombres) VALUES ('456','Visita');
                INSERT INTO vehiculos (placa) VALUES ('ABC123');
            """)
            )
        alembic(engine, "stamp", "0001_siscap_v6")
        alembic(engine, "upgrade", "head")
        alembic(engine, "upgrade", "head")
        alembic(engine, "check")
        with engine.connect() as conn:
            dpp = conn.scalar(text("SELECT id FROM departamentos WHERE codigo='DPP'"))
            assert conn.scalars(text("SELECT nombre FROM zonas")).all() == ["ZONA ANTERIOR"]
            assert conn.execute(
                text("""
                SELECT s.punto_control_id, s.departamento_id, m.departamento_id, e.actor_id, ed.departamento_id
                FROM sesiones s JOIN movimientos_personal m ON m.sesion_id=s.id
                JOIN eventos e ON e.sesion_id=s.id JOIN eventos_departamentos ed ON ed.evento_id=e.id
            """)
            ).one() == (1, dpp, dpp, 1, dpp)
            assert conn.scalars(
                text("""
                SELECT codigo FROM usuarios JOIN departamentos d ON d.id=departamento_id ORDER BY usuarios.id
            """)
            ).all() == ["DPP", "SS"]
            for tabla in ("personal", "visitantes", "vehiculos"):
                assert conn.execute(text(f"SELECT * FROM permisos_{tabla}")).one() == (dpp, 1, True)
        alembic(engine, "downgrade", "0001_siscap_v6")
        with engine.connect() as conn:
            assert conn.execute(text("SELECT punto_control,estado FROM sesiones")).one() == (" PRINCIPAL ", "ACTIVA")
            assert conn.scalar(text("SELECT cedula FROM movimientos_personal")) == "123"
        alembic(engine, "upgrade", "head")
        alembic(engine, "check")


def test_migracion_aborta_sin_perder_sesion_no_conciliada():
    with postgres_temporal() as engine:
        alembic(engine, "upgrade", "0001_siscap_v6")
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO sesiones (punto_control,hora_inicio) VALUES ('SIN PUNTO',now())"))
        with pytest.raises(CalledProcessError):
            alembic(engine, "upgrade", "head")
        with engine.begin() as conn:
            assert "departamentos" not in inspect(conn).get_table_names()
            assert conn.scalar(text("SELECT punto_control FROM sesiones")) == "SIN PUNTO"
            conn.execute(text("INSERT INTO puntos_control (nombre) VALUES ('Sin punto')"))
        alembic(engine, "upgrade", "head")
        with engine.begin() as conn:
            conn.execute(
                text("""
                INSERT INTO departamentos (codigo,nombre,estado,tipo,orden)
                VALUES ('TEST','Solo pruebas','inactivo','operativo',9)
            """)
            )
        with pytest.raises(CalledProcessError):
            alembic(engine, "downgrade", "0001_siscap_v6")
        with engine.connect() as conn:
            assert conn.scalar(text("SELECT count(*) FROM departamentos")) == 4


def test_indice_parcial_rechaza_segunda_activa(db):
    # Escribir sin pasar por la comprobación previa del CRUD prueba la garantía de la BD.
    punto = db.query(PuntoControl).filter_by(nombre="PRINCIPAL").one()
    for estado in ("CERRADA", "LIBERADA_ADMIN", "ACTIVA"):
        db.add(
            Sesion(
                punto_control=punto.nombre,
                punto_control_id=punto.id,
                departamento_id=punto.departamento_id,
                hora_inicio=datetime.now(),
                estado=estado,
            )
        )
    db.commit()
    db.add(
        Sesion(
            punto_control=punto.nombre,
            punto_control_id=punto.id,
            departamento_id=punto.departamento_id,
            hora_inicio=datetime.now(),
            estado="ACTIVA",
        )
    )
    with pytest.raises(IntegrityError) as error:
        db.commit()
    assert error.value.orig.diag.constraint_name == "uq_sesion_activa_por_punto"
    db.rollback()
    assert db.query(Sesion).filter_by(estado="ACTIVA").count() == 1
