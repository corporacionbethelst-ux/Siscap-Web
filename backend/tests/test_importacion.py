"""Importación de los nueve tipos admitidos, incluyendo reimportación y auditoría."""

import json

import pytest

from app.core.import_engine import mapear_columnas, procesar_importacion
from app.models.models import (
    Condicion,
    Direccion,
    EmpresaForanea,
    Gerencia,
    ImportacionLog,
    Personal,
    PuntoControl,
    Usuario,
    Vehiculo,
    Visitante,
    Zona,
)


@pytest.fixture()
def importar(db):
    admin = db.query(Usuario).filter_by(rol="ADMIN").one()

    def ejecutar(tipo, *filas):
        mapeo = mapear_columnas(list(filas[0]), tipo)
        log = procesar_importacion(db, tipo, list(filas), mapeo, admin.id, admin.usuario, "datos.csv", "datos.csv", 1)
        assert log.usuario_id == admin.id
        assert log.tipo_importacion == tipo
        assert log.total_filas == len(filas)
        return log

    return ejecutar


@pytest.mark.parametrize(
    ("tipo", "modelo", "clave", "original", "normalizado", "campo"),
    [
        ("PERSONAL", Personal, "cedula", "V-7654321", "7654321", "nombres"),
        ("VISITANTES", Visitante, "cedula", "E-1234567", "1234567", "nombres"),
        ("VEHICULOS", Vehiculo, "placa", "ab-123 cd", "AB123CD", "marca"),
        ("ZONAS", Zona, "nombre", "norte", "NORTE", "descripcion"),
    ],
)
def test_actualizacion_sin_duplicados(db, importar, tipo, modelo, clave, original, normalizado, campo):
    alta = importar(tipo, {clave: original, campo: "ORIGINAL"})
    assert (alta.insertados, alta.actualizados, alta.errores) == (1, 0, 0)
    consulta = db.query(modelo).filter_by(**{clave: normalizado})
    anterior = consulta.one().id
    cambio = importar(tipo, {clave: normalizado, campo: "MODIFICADO"})
    assert (cambio.insertados, cambio.actualizados, cambio.errores) == (0, 1, 0)
    db.expire_all()
    registro = consulta.one()
    assert registro.id == anterior
    assert getattr(registro, campo) == "MODIFICADO"
    assert db.query(ImportacionLog).filter_by(estado="COMPLETADO").count() == 2


@pytest.mark.parametrize(
    ("tipo", "modelo"),
    [
        ("GERENCIAS", Gerencia),
        ("EMPRESAS_FORANEAS", EmpresaForanea),
        ("CONDICIONES", Condicion),
        ("DIRECCIONES", Direccion),
    ],
)
def test_catalogo_omite_repetidos(db, importar, tipo, modelo):
    log = importar(tipo, {"nombre": " ejemplo "}, {"nombre": "EJEMPLO"})
    assert (log.insertados, log.omitidos, log.errores) == (1, 1, 0)
    assert db.query(modelo).filter_by(nombre="EJEMPLO").count() == 1


def test_punto_valida_zona_y_registra_fila_erronea(db, importar):
    importar("ZONAS", {"nombre": "NORTE"})
    log = importar("PUNTOS_CONTROL", {"punto": "FALLIDO", "zona": "DESCONOCIDA"}, {"punto": "MUELLE", "zona": "NORTE"})
    assert (log.estado, log.insertados, log.errores) == ("PARCIAL", 1, 1)
    assert json.loads(log.detalles_error)[0]["fila"] == 2
    assert db.query(PuntoControl).filter_by(nombre="FALLIDO").count() == 0
    punto = db.query(PuntoControl).filter_by(nombre="MUELLE").one()
    assert punto.zona.nombre == "NORTE"
    assert importar("PUNTOS_CONTROL", {"punto": "MUELLE", "zona": ""}).actualizados == 1
    assert db.query(PuntoControl).filter_by(nombre="MUELLE").one().zona_id is None


class AltaRevertida(AssertionError):
    """La fila registrada como insertada desapareció tras el rollback."""


@pytest.mark.xfail(
    strict=True,
    raises=AltaRevertida,
    reason="El rollback de una fila inválida revierte también las altas pendientes del lote (v6)",
)
def test_error_posterior_conserva_alta_anterior(db, importar):
    log = importar("PERSONAL", {"cedula": "123", "nombres": "Prueba"}, {"cedula": "456", "nombres": ""})
    assert (log.estado, log.insertados, log.errores) == ("PARCIAL", 1, 1)
    if not db.query(Personal).filter_by(cedula="123").count():
        raise AltaRevertida("El log indica un alta pero la fila válida no se guardó")
