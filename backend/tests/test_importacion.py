"""Importación de los nueve tipos admitidos, incluyendo reimportación y auditoría."""

import json

import pytest

from app.core.config import get_settings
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


def test_error_posterior_conserva_alta_anterior(db, importar):
    log = importar("PERSONAL", {"cedula": "123", "nombres": "Prueba"}, {"cedula": "456", "nombres": ""})
    assert (log.estado, log.insertados, log.errores) == ("PARCIAL", 1, 1)
    assert db.query(Personal).filter_by(cedula="123").one().nombres == "PRUEBA"
    assert db.query(Personal).filter_by(cedula="456").count() == 0
    assert json.loads(log.detalles_error)[0]["fila"] == 3


def test_errores_entre_lotes_conservan_todas_las_filas_validas(db, importar):
    invalidas = {1, 50, 100, 101, 199, 205}
    filas = [
        {"placa": f"ABC{i}", "marca": ""} if i not in invalidas else {"placa": "", "marca": "Sin placa"}
        for i in range(1, 206)
    ]
    log = importar("VEHICULOS", *filas)
    assert (log.estado, log.insertados, log.actualizados, log.omitidos, log.errores) == ("PARCIAL", 199, 0, 0, 6)
    assert [d["fila"] for d in json.loads(log.detalles_error)] == [i + 1 for i in sorted(invalidas)]
    assert {v.placa for v in db.query(Vehiculo)} == {f"ABC{i}" for i in range(1, 206) if i not in invalidas}


def test_postgres_rechaza_actualizacion_sin_perder_otros_cambios(db, importar):
    if db.get_bind().dialect.name != "postgresql":
        pytest.skip("SQLite no aplica el límite de VARCHAR")
    # La descripción de zona es VARCHAR(255). La restricción falla durante el flush del ORM.
    log = importar(
        "ZONAS",
        {"nombre": "NORTE", "descripcion": "Original"},
        {"nombre": "NORTE", "descripcion": "Modificada"},
        {"nombre": "NORTE", "descripcion": "x" * 256},
        {"nombre": "SUR", "descripcion": "Posterior"},
    )
    assert (log.estado, log.insertados, log.actualizados, log.errores) == ("PARCIAL", 2, 1, 1)
    assert json.loads(log.detalles_error)[0]["fila"] == 4
    assert db.query(Zona).filter_by(nombre="NORTE").one().descripcion == "Modificada"
    assert db.query(Zona).filter_by(nombre="SUR").one().descripcion == "Posterior"


def test_todas_las_filas_invalidas(db, importar):
    log = importar("VISITANTES", {"cedula": "", "nombres": "Sin ID"}, {"cedula": "456", "nombres": ""})
    assert (log.estado, log.insertados, log.actualizados, log.omitidos, log.errores) == ("FALLIDO", 0, 0, 0, 2)
    assert [d["fila"] for d in json.loads(log.detalles_error)] == [2, 3]
    assert db.query(Visitante).count() == 0


def test_csv_parcial_conserva_historial_y_proyeccion_sala(client, auth_admin, auth_sala, tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "UPLOAD_DIR", str(tmp_path))
    csv = b"cedula;nombres\n801;Alta\n801;Actualizada\n802;\n803;Posterior\n"
    subida = client.post("/api/importacion/upload", headers=auth_admin, files={"archivo": ("altas.csv", csv)})
    assert subida.status_code == 200, subida.text
    ruta = f"/api/importacion/procesar/{subida.json()['archivo_id']}?tipo=PERSONAL"
    assert client.post(ruta, headers=auth_sala).status_code == 403
    respuesta = client.post(ruta, headers=auth_admin)
    assert respuesta.status_code == 200, respuesta.text
    resultado = respuesta.json()
    assert resultado["estado"] == "PARCIAL"
    assert (resultado["insertados"], resultado["actualizados"], resultado["errores"]) == (2, 1, 1)
    assert resultado["detalles_error"][0]["fila"] == 4
    detalle = client.get(f"/api/importacion/detalle/{resultado['log_id']}", headers=auth_admin).json()
    for campo in ("estado", "total_filas", "insertados", "actualizados", "omitidos", "errores", "detalles_error"):
        assert detalle[campo] == resultado[campo]
    sala = client.get("/api/sala-situacional/personal", params={"busqueda": "80"}, headers=auth_sala)
    assert sala.status_code == 200
    assert {p["cedula"]: p["nombres"] for p in sala.json()} == {"801": "ACTUALIZADA", "803": "POSTERIOR"}


def test_importar_identidad_sin_permiso_de_edicion_conserva_original(db, importar):
    from app.models.models import PermisoPersonal

    persona = Personal(cedula="999", nombres="Original", permisos=[PermisoPersonal(puede_editar=False)])
    db.add(persona)
    db.commit()
    log = importar("PERSONAL", {"cedula": "999", "nombres": "Otro"}, {"cedula": "888", "nombres": "Nueva"})
    assert (log.estado, log.actualizados, log.insertados, log.errores) == ("PARCIAL", 0, 1, 1)
    assert db.query(Personal).filter_by(cedula="999").one().nombres == "Original"
    assert db.query(Personal).filter_by(cedula="888").one().permisos[0].puede_editar


def test_alta_sin_acceso_no_duplica_ni_reasigna_identidad(db, importar, client, auth_admin):
    from sqlalchemy import select

    db.add(Personal(cedula="982", nombres="Reservada"))
    db.commit()
    log = importar("PERSONAL", {"cedula": "982", "nombres": "Otro"})
    assert (log.estado, log.errores) == ("FALLIDO", 1)
    r = client.post("/api/personal/", json={"cedula": "982", "nombres": "Otro"}, headers=auth_admin)
    assert r.status_code == 409
    assert db.query(Personal).filter_by(cedula="982").count() == 0
    tabla = Personal.__table__
    assert db.scalars(select(tabla.c.nombres).where(tabla.c.cedula == "982")).all() == ["Reservada"]


def test_pendiente_privado_reintento_y_consumo_unico(client, db, auth_admin, tmp_path, monkeypatch, claves):
    from app.models.models import ImportacionPendiente, Usuario

    monkeypatch.setattr(get_settings(), "UPLOAD_DIR", str(tmp_path))
    db.add(Usuario(usuario="otro", password=claves["ADMIN"], nombre_completo="Otro", rol="ADMIN"))
    db.commit()
    token = client.post("/api/auth/login", data={"username": "otro", "password": "admin123"}).json()["access_token"]
    otro = {"Authorization": f"Bearer {token}"}
    archivo = ("../externo.csv", b"cedula;nombres\n801;Alta\n802;\n803;Posterior\n")
    r = client.post("/api/importacion/upload", headers=auth_admin, files={"archivo": archivo})
    assert r.status_code == 200, r.text
    identificador = r.json()["archivo_id"]
    assert db.get(ImportacionPendiente, identificador).nombre == "externo.csv"
    assert (tmp_path / "pending" / f"{identificador}.csv").is_file()
    preview = f"/api/importacion/preview/{identificador}"
    procesar = f"/api/importacion/procesar/{identificador}"
    params = {"tipo": "PERSONAL"}
    assert client.get(preview, headers=otro, params=params).status_code == 404
    assert client.post(procesar, headers=otro, params=params).status_code == 404
    assert client.post(procesar, headers=auth_admin, params={"tipo": "VEHICULOS"}).status_code == 400
    assert client.get(preview, headers=auth_admin, params=params).json()["total_filas"] == 3
    r = client.post(procesar, headers=auth_admin, params=params)
    assert r.status_code == 200 and r.json()["estado"] == "PARCIAL", r.text
    assert client.post(procesar, headers=auth_admin, params=params).status_code == 404
    assert db.query(ImportacionPendiente).count() == 0
    assert db.query(ImportacionLog).count() == 1
    assert (tmp_path / "processed" / f"{identificador}.csv").is_file()
