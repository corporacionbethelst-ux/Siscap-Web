"""Contratos de gestión, consolidación e independencia entre departamentos."""

import asyncio
import csv
import json
from io import BytesIO, StringIO
from time import perf_counter

import pytest
from openpyxl import load_workbook
from sqlalchemy import event

from app.core.tiempo_real import transmitir
from app.models.models import Evento, Usuario, Zona
from tests.conftest import token_for

AREAS = "/api/departamentos"
CENTRAL = "/api/consolidacion"
SALA = "/api/sala-situacional/panorama"
MATERIALES = "/api/movimientos/materiales"
APERTURA = "/api/sesion/apertura"
MOTIVO = {"razon": "Ensayo de gestión"}
ENTRADA = {"tipo_movimiento": "ENTRADA", "descripcion": "=1+2"}


def alta(client, admin, codigo="ENSAYO"):
    datos = dict(codigo=codigo, nombre=codigo, estado="activo", **MOTIVO)
    r = client.post(AREAS, headers=admin, json=datos)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def mapa(client, admin):
    return {d["codigo"]: d["id"] for d in client.get(AREAS, headers=admin).json()}


def asignar(client, admin, area, uid, rol="OPERADOR"):
    return client.put(f"{AREAS}/{area}/usuarios/{uid}", headers=admin, json=dict(rol=rol, **MOTIVO))


def test_acceso_central(client, auth_sala, auth_operador):
    for ruta in (
        AREAS,
        "/puntos",
        "/resumen",
        "/tendencias",
        "/movimientos",
        "/sesiones",
        "/eventos",
        "/exportar",
        "/stream",
    ):
        url = ruta if ruta == AREAS else CENTRAL + ruta
        assert client.get(url).status_code == 401
        for actor in (auth_sala, auth_operador):
            assert client.get(url, headers=actor).status_code == 403
    for actor in (auth_sala, auth_operador):
        assert client.post(CENTRAL + "/liberar", headers=actor, json=dict(sesiones=[1], **MOTIVO)).status_code == 403


def test_gestor_y_revocacion(client, auth_admin, auth_operador, apertura_payload):
    ids = mapa(client, auth_admin)
    uid = client.get("/api/auth/me", headers=auth_operador).json()["id"]
    assert asignar(client, auth_admin, ids["CENTRAL"], uid, "GESTOR_CENTRAL").status_code == 200
    assert client.get("/api/auth/me", headers=auth_operador).status_code == 401
    gestor = token_for(client, "OPERADOR")
    assert client.get(CENTRAL + "/resumen", headers=gestor).status_code == 200
    assert client.post(APERTURA, headers=gestor, json=apertura_payload).status_code == 403
    assert asignar(client, gestor, ids["DPP"], uid).status_code == 403
    area = alta(client, gestor)
    url = f"{AREAS}/{area}"
    assert client.patch(url, headers=gestor, json={"nombre": "Cambio", "razon": "  "}).status_code == 422
    assert client.patch(url, headers=gestor, json=dict(nombre="Cambio", **MOTIVO)).json()["nombre"] == "Cambio"
    for clave in ("DPP", "SS", "CENTRAL"):
        assert client.request("DELETE", f"{AREAS}/{ids[clave]}", headers=gestor, json=MOTIVO).status_code == 409
    assert asignar(client, auth_admin, area, uid).status_code == 200
    assert client.get(AREAS, headers=gestor).status_code == 401
    nuevo = token_for(client, "OPERADOR")
    assert client.request("DELETE", url, headers=auth_admin, json=MOTIVO).json()["estado"] == "inactivo"
    assert client.get("/api/personal/", headers=nuevo).status_code == 403
    assert client.get(url, headers=auth_admin).json()["estado"] == "inactivo"


@pytest.fixture()
def turnos(client, auth_admin, auth_operador, apertura_payload):
    area = alta(client, auth_admin)
    url = f"{AREAS}/{area}"
    punto = client.post(url + "/puntos", headers=auth_admin, json=dict(nombre="PRINCIPAL", zona="Macagua", **MOTIVO))
    assert punto.status_code == 201, punto.text
    cuenta = dict(usuario="otro", nombre_completo="Otro", password="demo123", rol="OPERADOR")
    uid = client.post("/api/admin/usuarios", headers=auth_admin, json=cuenta).json()["id"]
    assert asignar(client, auth_admin, area, uid).status_code == 200
    r = client.post("/api/auth/login", data={"username": "otro", "password": cuenta["password"]})
    otro = {"Authorization": "Bearer " + r.json()["access_token"]}
    perfil = client.get("/api/auth/me", headers=otro).json()
    assert perfil["departamento"]["id"] == perfil["departamento_id"] == area
    assert perfil["departamento"]["codigo"] == "ENSAYO"
    assert "password" not in perfil
    assert client.get(AREAS, headers=otro).status_code == 403
    assert client.get("/api/personal/", headers=otro).json() == []
    assert client.post(APERTURA, headers=otro, json=apertura_payload).status_code == 400
    for persona in client.get("/api/personal/", headers=auth_operador).json():
        grant = f"{url}/permisos/personal/{persona['id']}"
        assert client.put(grant, headers=auth_admin, json=dict(acceso="lectura", **MOTIVO)).status_code == 200
    sesiones = []
    for actor in (auth_operador, otro):
        r = client.post(APERTURA, headers=actor, json=apertura_payload)
        assert r.status_code == 201, r.text
        sid = r.json()["id"]
        sesiones.append(sid)
        assert client.post(f"{MATERIALES}?sesion_id={sid}", headers=actor, json=ENTRADA).status_code == 201
    return punto.json(), otro, sesiones


def test_aislamiento_y_sala_configurable(client, auth_admin, auth_operador, auth_sala, turnos):
    punto, otro, (uno, dos) = turnos
    area = punto["departamento_id"]
    ids = mapa(client, auth_admin)
    for actor, ajeno in ((auth_operador, dos), (otro, uno)):
        assert client.get(f"{MATERIALES}/turno/{ajeno}", headers=actor).status_code == 404
        assert client.get(f"/api/dashboard/estadisticas/{ajeno}", headers=actor).status_code == 404
        assert client.post(f"{MATERIALES}?sesion_id={ajeno}", headers=actor, json=ENTRADA).status_code == 400
        assert client.post(f"/api/sesion/cerrar/{ajeno}", headers=actor, json={}).status_code == 404
    assert client.get(SALA, headers=auth_sala).json()["puntos_activos"] == 1
    url = f"{AREAS}/{area}/sala/{ids['SS']}"
    assert client.put(url, headers=auth_admin, json=dict(autorizado=True, **MOTIVO)).status_code == 200
    panel = client.get(SALA, headers=auth_sala).json()
    assert panel["movimientos_hoy"]["materiales"] == 2
    assert {s["departamento_id"] for s in panel["sesiones_activas"]} == {ids["DPP"], area}
    assert client.post(f"{MATERIALES}?sesion_id={dos}", headers=auth_sala, json=ENTRADA).status_code == 403
    assert client.put(url, headers=auth_admin, json=dict(autorizado=False, **MOTIVO)).status_code == 200
    assert client.get(SALA, headers=auth_sala).json()["movimientos_hoy"]["materiales"] == 1
    assert client.get(f"{MATERIALES}/turno/{dos}", headers=auth_sala).status_code == 404
    persona = client.get("/api/personal/", headers=otro).json()[0]
    url = f"{AREAS}/{area}/permisos/personal/{persona['id']}"
    assert client.put(url, headers=auth_admin, json=dict(acceso="revocar", **MOTIVO)).status_code == 200
    buscar = "/api/personal/buscar/" + persona["cedula"]
    assert client.get(buscar, headers=otro).status_code == 404
    assert client.get(buscar, headers=auth_operador).status_code == 200


def test_lote_atomico_y_auditoria(client, db, auth_admin, turnos):
    punto, otro, (uno, dos) = turnos
    area = punto["departamento_id"]
    assert client.request("DELETE", f"{AREAS}/{area}", headers=auth_admin, json=MOTIVO).status_code == 409
    uid = client.get("/api/auth/me", headers=otro).json()["id"]
    assert asignar(client, auth_admin, mapa(client, auth_admin)["DPP"], uid).status_code == 409
    url = CENTRAL + "/liberar"
    assert client.post(url, headers=auth_admin, json={"sesiones": [uno]}).status_code == 422
    assert client.post(url, headers=auth_admin, json=dict(sesiones=[uno, dos + 1], **MOTIVO)).status_code == 404
    assert len(client.get(CENTRAL + "/sesiones", headers=auth_admin).json()) == 2
    lote = dict(sesiones=[dos, uno, uno], **MOTIVO)
    assert client.post(url, headers=auth_admin, json=lote).json() == {"liberadas": [uno, dos]}
    assert client.post(url, headers=auth_admin, json=lote).status_code == 409
    assert client.get(CENTRAL + "/sesiones", headers=auth_admin).json() == []
    eventos = client.get(CENTRAL + "/eventos", headers=auth_admin).json()
    assert {e["sesion_id"] for e in eventos} == {uno, dos}
    assert all(e["razon"] == MOTIVO["razon"] for e in eventos)
    assert db.query(Evento).filter_by(accion="LIBERACION_PUNTO").count() == 2
    assert all(e.actor_id and e.razon and e.departamentos for e in db.query(Evento))
    assert client.get("/api/sala-situacional/eventos", headers=auth_admin).json()[0]["sesion_id"] == uno


def test_consolidacion_y_exportar(client, auth_admin, turnos, motor):
    punto, _, (_, sesion) = turnos
    area = punto["departamento_id"]
    ids = mapa(client, auth_admin)

    def obtener(recurso, **params):
        return client.get(CENTRAL + "/" + recurso, params=params, headers=auth_admin)

    def medir():
        consultas = []

        def contar(conn, cursor, sentencia, *args):
            if sentencia.startswith("SELECT"):
                consultas.append(sentencia)

        event.listen(motor, "before_cursor_execute", contar)
        try:
            t = perf_counter()
            r = obtener("resumen")
            duracion = perf_counter() - t
            assert r.status_code == 200, r.text
            return r.json(), len(consultas), duracion
        finally:
            event.remove(motor, "before_cursor_execute", contar)

    _, num, _ = medir()
    for codigo in ("PRUEBA_1", "PRUEBA_2"):
        alta(client, auth_admin, codigo)
    panel, consultas, duracion = medir()
    print(f"Resumen de cuatro áreas en {duracion:.3f}s con {consultas} SELECT")
    assert duracion < 2 and consultas == num
    assert len(panel["departamentos"]) == 4
    assert panel["totales"]["turnos_activos"] == panel["totales"]["entradas"] == 2
    assert len(obtener("resumen", departamento_id=[ids["DPP"], area]).json()["departamentos"]) == 2
    assert obtener("resumen", departamento_id=ids["DPP"], punto_id=punto["id"]).status_code == 404
    assert obtener("resumen", desde="2025-03-01", hasta="2025-01-01").status_code == 422
    assert obtener("movimientos", hasta="2000-01-01").json() == []
    filtros = dict(zona_id=punto["zona_id"], punto_id=punto["id"])
    puntos = obtener("puntos", departamento_id=area).json()
    assert len(puntos) == 1 and puntos[0]["id"] == punto["id"] and puntos[0]["zona_id"] == punto["zona_id"]
    assert obtener("tendencias", **filtros).json()[0]["entradas"] == 1
    filas = obtener("movimientos", **filtros).json()
    assert len(filas) == 1 and filas[0]["sesion_id"] == sesion
    archivo = obtener("exportar", **filtros)
    registros = list(csv.DictReader(StringIO(archivo.content.decode("utf-8-sig")), delimiter=";"))
    assert len(registros) == 1 and registros[0]["detalle"] == "'=1+2"
    libro = load_workbook(BytesIO(obtener("exportar", formato="xlsx").content))
    assert libro.active.max_row == 3 and libro.active["L2"].data_type == "s"
    auditoria = obtener("eventos", auditoria=True, departamento_id=area).json()
    assert {e["accion"] for e in auditoria} >= {"EXPORTAR", "RESUMEN", "PERMISO_MAESTRO"}


def test_tiempo_real_y_revocacion(client, motor, db, auth_admin, auth_operador, apertura_payload):
    params = dict(ids=None, zona_id=None, punto_id=None, desde=None, hasta=None)
    token = auth_admin["Authorization"].split()[1]

    async def comprobar():
        flujo = transmitir(motor, token, params)

        async def recibir():
            mensaje = await asyncio.wait_for(anext(flujo), timeout=4)
            return json.loads(mensaje.split("data: ")[1])

        try:
            assert (await recibir())["totales"]["turnos_activos"] == 0
            r = client.post(APERTURA, headers=auth_operador, json=apertura_payload)
            assert r.status_code == 201
            assert (await recibir())["totales"]["turnos_activos"] == 1
            db.query(Usuario).filter_by(rol="ADMIN").update({"estatus": "INACTIVO"})
            db.commit()
            sid = r.json()["id"]
            assert client.post(f"{MATERIALES}?sesion_id={sid}", headers=auth_operador, json=ENTRADA).status_code == 201
            assert (await recibir())["estado"] == 403
        finally:
            await flujo.aclose()

    asyncio.run(comprobar())


def test_sesiones_v6_limitadas_a_su_origen(client, auth_admin):
    from app.core.security import create_access_token

    def anterior(usuario, rol):
        return {"Authorization": "Bearer " + create_access_token(dict(sub=usuario, rol=rol))}

    admin = anterior("admin_test", "ADMIN")
    sala = anterior("sala_test", "OBSERVADOR_SALA")
    operador = anterior("operador_test", "OPERADOR")
    assert client.get("/api/admin/usuarios", headers=admin).status_code == 200
    assert client.get(AREAS, headers=admin).status_code == 401
    assert client.get(SALA, headers=sala).status_code == 200
    uid = client.get("/api/auth/me", headers=operador).json()["id"]
    assert asignar(client, auth_admin, alta(client, auth_admin), uid).status_code == 200
    assert client.get("/api/personal/", headers=operador).status_code == 401


def test_auditoria_incluye_central_y_sala(client, auth_admin, auth_sala):
    ids = mapa(client, auth_admin)
    assert client.get(f"{AREAS}/{ids['CENTRAL']}", headers=auth_admin).status_code == 200
    assert client.get(SALA, headers=auth_sala).status_code == 200
    assert client.get("/api/admin/usuarios", headers=auth_admin).status_code == 200
    r = client.get(CENTRAL + "/eventos?auditoria=true", headers=auth_admin)
    assert {"VER_DEPARTAMENTO", "CONSULTA_SALA", "LISTAR_USUARIOS"} <= {e["accion"] for e in r.json()}
    r = client.get(
        CENTRAL + "/eventos", params={"auditoria": True, "departamento_id": ids["CENTRAL"]}, headers=auth_admin
    )
    assert all(e["departamento_id"] == ids["CENTRAL"] for e in r.json())


def test_configuracion_puntos_y_permisos(client, auth_admin, auth_sala, auth_operador):
    url = f"{AREAS}/{alta(client, auth_admin)}"
    r = client.post(url + "/puntos", headers=auth_admin, json=dict(nombre="Acceso", **MOTIVO))
    assert r.status_code == 201, r.text
    config = client.get(url + "/configuracion", headers=auth_admin).json()
    assert config["puntos"][0]["id"] == r.json()["id"]
    assert not config["salas"] and not config["usuarios"]
    assert client.get(url + "/configuracion", headers=auth_sala).status_code == 403
    for catalogo in ("personal", "vehiculos", "visitantes"):
        ruta = f"{url}/permisos/{catalogo}"
        assert client.get(ruta, headers=auth_operador).status_code == 403
        assert client.get(ruta, headers=auth_admin).status_code == 200
    ruta = url + "/permisos/personal"
    ficha = client.get(ruta, headers=auth_admin).json()[0]
    assert ficha["acceso"] is None
    for acceso in ("edicion", "lectura", "revocar"):
        r = client.put(f"{ruta}/{ficha['id']}", headers=auth_admin, json=dict(acceso=acceso, **MOTIVO))
        assert r.status_code == 200
        esperado = None if acceso == "revocar" else acceso
        assert client.get(ruta, headers=auth_admin).json()[0]["acceso"] == esperado


def test_cambio_de_rol_desde_admin_respeta_turnos_y_auditoria(client, auth_admin, auth_operador, apertura_payload):
    uid = client.get("/api/auth/me", headers=auth_operador).json()["id"]
    url = f"/api/admin/usuarios/{uid}"
    cambio = {"rol": "OBSERVADOR_SALA"}
    sid = client.post(APERTURA, headers=auth_operador, json=apertura_payload).json()["id"]
    assert client.put(url, headers=auth_admin, json=cambio).status_code == 400
    assert client.post(f"/api/sesion/cerrar/{sid}", headers=auth_operador, json={}).status_code == 200
    assert client.put(url, headers=auth_admin, json=cambio).status_code == 200
    assert client.get(SALA, headers=auth_operador).status_code == 401
    assert client.get(SALA, headers=token_for(client, "OPERADOR")).status_code == 200
    ids = mapa(client, auth_admin)
    eventos = client.get(CENTRAL + "/eventos?auditoria=true", headers=auth_admin).json()
    assert {e["departamento_id"] for e in eventos if e["accion"] == "EDITAR_USUARIO"} == {ids["DPP"], ids["SS"]}


def test_auditoria_paginada_no_se_desplaza_con_sus_lecturas(client, auth_admin):
    ids = mapa(client, auth_admin)
    for _ in range(4):
        assert client.get(AREAS, headers=auth_admin).status_code == 200
    url = CENTRAL + "/eventos"
    params = {"departamento_id": ids["DPP"], "auditoria": True, "limite": 4}
    primera = client.get(url, params=params, headers=auth_admin).json()
    assert len(primera) == 4
    params.update(hasta_id=primera[0]["id"], offset=2, limite=2)
    assert client.get(url, params=params, headers=auth_admin).json() == primera[2:]


def test_perfil_sin_fecha_historica(client, db, auth_admin, auth_operador):
    db.query(Usuario).filter_by(rol="OPERADOR").update({"fecha_creacion": None})
    db.commit()
    perfil = client.get("/api/auth/me", headers=auth_operador).json()
    assert perfil["fecha_creacion"] is None and perfil["departamento"]["codigo"] == "DPP"
    cuentas = client.get("/api/admin/usuarios", headers=auth_admin).json()
    assert any(u["rol"] == "OPERADOR" and u["fecha_creacion"] is None for u in cuentas)


def test_zona_historica_disponible_sin_fecha(client, db, auth_operador):
    db.query(Zona).update({"fecha_registro": None})
    db.commit()
    zonas = client.get("/api/zonas/", headers=auth_operador).json()
    assert zonas[0]["nombre"] == "Macagua" and zonas[0]["fecha_registro"] is None
