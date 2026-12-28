"""Contratos v6: registro operativo por sesión y proyección global de solo lectura."""

import pytest

PERSONAL = "/api/movimientos/personal"
MATERIALES = "/api/movimientos/materiales"
VISITANTES = "/api/visitantes/movimientos"
SALA = "/api/sala-situacional"
DATOS = {
    PERSONAL: {"cedula": "V-10.000.003"},
    MATERIALES: {"descripcion": "Equipo de prueba"},
    VISITANTES: {"cedula": "900001", "tipo_visitante": "VISITANTE"},
}


@pytest.fixture()
def abrir(client, auth_operador, apertura_payload):
    def crear(punto="PRINCIPAL"):
        r = client.post(
            "/api/sesion/apertura", headers=auth_operador, json={**apertura_payload, "punto_control": punto}
        )
        assert r.status_code == 201, r.text
        return r.json()["id"]

    return crear


@pytest.fixture()
def registrar(client, auth_operador):
    def crear(ruta, sesion_id, tipo="ENTRADA"):
        if ruta == VISITANTES:
            r = client.post(
                "/api/visitantes/catalogo",
                headers=auth_operador,
                json={"cedula": "900001", "nombres": "Visita de prueba"},
            )
            assert r.status_code == 201, r.text
        r = client.post(
            ruta, params={"sesion_id": sesion_id}, headers=auth_operador, json={**DATOS[ruta], "tipo_movimiento": tipo}
        )
        assert r.status_code == 201, r.text
        assert r.json()["sesion_id"] == sesion_id
        return r.json()

    return crear


@pytest.mark.parametrize("ruta", DATOS)
def test_aislamiento_entre_turnos_del_mismo_punto(client, auth_operador, abrir, registrar, ruta):
    primero = abrir()
    entrada = registrar(ruta, primero)
    assert client.post(f"/api/sesion/cerrar/{primero}", headers=auth_operador, json={}).status_code == 200
    segundo = abrir()
    assert segundo != primero
    salida = {**DATOS[ruta], "tipo_movimiento": "SALIDA"}
    r = client.post(ruta, params={"sesion_id": primero}, headers=auth_operador, json=salida)
    assert r.status_code == 400
    r = client.post(ruta, params={"sesion_id": segundo}, headers=auth_operador, json=salida)
    assert r.status_code == 201, r.text
    assert r.json()["sesion_id"] == segundo
    for sid, esperado, entradas, salidas in [(primero, entrada, 1, 0), (segundo, r.json(), 0, 1)]:
        listado = client.get(f"{ruta}/turno/{sid}", headers=auth_operador)
        assert listado.status_code == 200
        assert listado.json() == [esperado]
        conteo = client.get(f"{ruta}/estadisticas/{sid}", headers=auth_operador)
        assert conteo.status_code == 200
        assert conteo.json() == {"entradas": entradas, "salidas": salidas}


def test_sala_consolida_dos_puntos_y_filtra_auditoria(client, auth_operador, auth_sala, abrir, registrar):
    principal = abrir()
    perimetral = abrir("PERIMETRAL")
    registrar(PERSONAL, principal)
    registrar(MATERIALES, perimetral)
    registrar(VISITANTES, perimetral)

    def consultar(recurso, **filtros):
        r = client.get(f"{SALA}/{recurso}", params=filtros, headers=auth_sala)
        assert r.status_code == 200, r.text
        return r.json()

    assert client.get(f"{PERSONAL}/turno/{perimetral}", headers=auth_operador).json() == []
    panorama = consultar("panorama")
    assert panorama["puntos_activos"] == 2
    assert {s["id"] for s in panorama["sesiones_activas"]} == {principal, perimetral}
    assert panorama["movimientos_hoy"] == {"personal": 1, "materiales": 1, "visitantes": 1}
    movimientos = consultar("movimientos")
    assert len(movimientos) == 3
    assert {(m["tipo"], m["punto_control"]) for m in movimientos} == {
        ("PERSONAL", "PRINCIPAL"),
        ("MATERIALES", "PERIMETRAL"),
        ("VISITANTES", "PERIMETRAL"),
    }
    assert consultar("movimientos", tipo="personal", punto_control="PERIMETRAL") == []
    assert [m["tipo"] for m in consultar("movimientos", cedula="900001")] == ["VISITANTES"]
    assert [p["cedula"] for p in consultar("personal", busqueda="trabajador")] == ["V-10.000.003"]
    assert [v["cedula"] for v in consultar("visitantes", busqueda="prueba")] == ["900001"]
    assert {t["codigo"] for t in consultar("turnos")} == {"D", "V", "N", "24H"}

    assert client.post(f"/api/sesion/cerrar/{principal}", json={}, headers=auth_operador).status_code == 200
    assert [s["id"] for s in consultar("sesiones", estado="ACTIVA")] == [perimetral]
    assert consultar("panorama")["puntos_activos"] == 1
    eventos = consultar("eventos", sesion_id=principal)
    assert any(e["accion"] == "CIERRE_SESION" and e["usuario"] == "operador_test" for e in eventos)
    assert consultar("eventos", sesion_id=perimetral) == []
