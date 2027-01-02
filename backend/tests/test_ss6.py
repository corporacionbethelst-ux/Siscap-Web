from datetime import timedelta
from uuid import uuid4

from sqlalchemy import select

from app.models.ss import Hallazgo, Historial
from app.ss.permisos import ahora
from tests.test_ss import CENTRAL, SS, abrir, muestra, post
from tests.test_ss import equipo as equipo
from tests.test_ss4 import atender, conceder

S = SS + "/seguimiento"
C = CENTRAL + "/seguimiento"


def solicitar(client, e, c):
    post(
        client,
        CENTRAL + "/casos/" + c["id"] + "/escalar",
        e["central"],
        200,
        clave=str(uuid4()),
        motivo="Confirme recepción",
    )
    s = client.get(S, headers=e["supervisor"]).json()["items"][-1]
    return SS + "/casos/" + c["id"] + "/solicitudes/" + s["id"]


def test_circuito(client, equipo, auth_admin, db):
    e = equipo
    jefe = e["supervisor"]
    gestor = e["central"]
    conceder(client, auth_admin, e, "central", "escalar")
    c = abrir(client, e)
    ruta = solicitar(client, e, c)
    assert client.get(C, headers=gestor).json()["totales"]["sin_acuse"] == 1
    for quien in (e["campo"], e["operador"], auth_admin):
        assert client.get(S, headers=quien).status_code == 403
    assert client.get(C, headers=gestor, params={"territorio_id": e["SUR"]}).status_code == 404
    datos = dict(accion="acusar", clave=str(uuid4()))
    post(client, ruta, e["operador"], 403, **datos)
    post(client, ruta, gestor, 403, **datos)
    post(client, ruta, jefe, 409, accion="responder", motivo="Prueba", clave=str(uuid4()))
    primera = post(client, ruta, jefe, 200, **datos)
    assert post(client, ruta, jefe, 200, **datos) == primera
    post(client, ruta, jefe, 409, accion="acusar", clave=str(uuid4()))
    assert client.get(C, headers=gestor).json()["totales"]["recibidas"] == 1
    otra = solicitar(client, e, c)
    assert ruta != otra
    post(client, ruta, jefe, 200, accion="responder", clave=str(uuid4()), motivo="En revisión")
    post(client, ruta, jefe, 409, accion="responder", clave=str(uuid4()), motivo="Repetida")
    panel = client.get(C, headers=gestor, params={"grupo": "respondidas"}).json()
    assert panel["totales"]["activas"] == 1
    assert panel["items"][0]["pasos"][-1]["nota"] == "En revisión"
    assert len(panel["items"][0]["pasos"]) == 3
    assert "En revisión" not in client.get(CENTRAL + "/panel", headers=gestor).text
    assert db.scalar(select(Historial).where(Historial.accion == "responder"))
    x = client.get(CENTRAL + "/casos/" + c["id"], headers=gestor).json()
    assert x["estado"] == "reportado" and x["asignaciones"] == [] and not x["ciclos"][0]["primera_atencion"]


def test_ciclo_cerrado(client, equipo, auth_admin):
    e = equipo
    conceder(client, auth_admin, e, "central", "escalar")
    c = abrir(client, e)
    atender(client, e, c)
    ruta = solicitar(client, e, c)
    a = SS + "/casos/" + c["id"] + "/acciones"
    post(
        client,
        a,
        e["operador"],
        200,
        accion="resolver",
        revision=5,
        clave=str(uuid4()),
        actuacion="Revisión",
        resultado="OK",
        observaciones="OK",
    )
    for i, accion in enumerate(("cerrar", "reabrir"), 6):
        post(client, a, e["supervisor"], 200, accion=accion, revision=i, clave=str(uuid4()), motivo="Ensayo")
    post(client, ruta, e["supervisor"], 409, accion="acusar", clave=str(uuid4()))
    p = client.get(C, headers=e["central"], params={"grupo": "finalizadas"}).json()
    assert p["totales"]["activas"] == 0 and p["items"][0]["ciclo"] == 1


def test_alertas(client, equipo, db):
    e = equipo
    c = abrir(client, e)
    h = post(client, SS + "/hallazgos", e["campo"], **muestra(e))
    p = client.get(C, headers=e["central"], params={"grupo": "proximos", "minutos": 15}).json()
    assert {x["id"] for x in p["items"]} == {c["id"], h["id"]}
    assert all(x["limite"] > p["ahora"] for x in p["items"])
    assert "Revisar puerta" not in str(p)
    db.scalar(select(Hallazgo).where(Hallazgo.estado == "pendiente")).recibido = ahora() - timedelta(minutes=8)
    db.commit()
    r = client.get(S, headers=e["supervisor"], params={"grupo": "vencidos"}).json()
    assert len(r["items"]) == 1 and r["items"][0]["id"] == h["id"]
    assert r["totales"]["proximos"] == 1
    assert client.get(C, headers=e["central"], params={"minutos": -1}).status_code == 422
    assert not client.get(C, headers=e["central"], params={"grupo": "proximos", "prioridad": "baja"}).json()["items"]


def test_acuses_simultaneos(client, db, equipo, auth_admin, motor):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from uuid import UUID

    import pytest
    from fastapi import HTTPException

    from app.core.security import autenticar
    from app.db.session import SessionLocal
    from app.ss.api import atender_solicitud
    from app.ss.permisos import resolver
    from app.ss.seguimiento import Acusar

    if motor.dialect.name != "postgresql":
        pytest.skip("Requiere bloqueo de fila de PostgreSQL")
    e = equipo
    conceder(client, auth_admin, e, "central", "escalar")
    c = abrir(client, e)
    sid = UUID(solicitar(client, e, c).split("/")[-1])
    barrera = Barrier(2, timeout=10)

    def acusar(_):
        with SessionLocal(bind=motor) as sesion:
            ctx = resolver(sesion, autenticar(e["supervisor"]["Authorization"].split()[1], sesion))
            barrera.wait()
            try:
                atender_solicitud(UUID(c["id"]), sid, Acusar(accion="acusar", clave=uuid4()), sesion, ctx)
                return 200
            except HTTPException as exc:
                return exc.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(acusar, range(2))) == [200, 409]
    assert db.query(Historial).filter_by(accion="acusar").count() == 1


def test_sesion_vencida(client, equipo, motor):
    import asyncio

    from app.core.security import create_access_token
    from app.core.tiempo_real import transmitir
    from app.ss.consultas import instantanea

    token = create_access_token({"sub": "central", "rol": "GESTOR_CENTRAL"}, expires_delta=timedelta(minutes=-1))
    assert client.get(C, headers={"Authorization": "Bearer " + token}).status_code == 401

    async def fin():
        flujo = transmitir(motor, token, {}, instantanea=instantanea, sala=True)
        try:
            evento = await asyncio.wait_for(anext(flujo), timeout=5)
            assert "event: fin" in evento and "401" in evento and "panel" not in evento
        finally:
            await flujo.aclose()

    asyncio.run(fin())


def test_seguimiento_durante_turno(client, equipo, auth_admin, auth_operador, auth_sala, apertura_payload):
    from tests.test_movimientos_sala import DATOS, SALA

    e = equipo
    conceder(client, auth_admin, e, "central", "escalar")
    sid = post(client, "/api/sesion/apertura", auth_operador, **(apertura_payload | {"punto_control": "PRINCIPAL"}))[
        "id"
    ]
    post(client, "/api/visitantes/catalogo", auth_operador, cedula="900001", nombres="Visita de prueba")
    ruta = solicitar(client, e, abrir(client, e))
    for tipo, accion in (("ENTRADA", "acusar"), ("SALIDA", "responder")):
        for movimiento, campos in DATOS.items():
            post(client, movimiento + "?sesion_id=" + str(sid), auth_operador, tipo_movimiento=tipo, **campos)
        antes = client.get(SALA + "/movimientos", headers=auth_sala).json()
        nota = {} if accion == "acusar" else {"motivo": "Área revisada"}
        post(client, ruta, e["supervisor"], 200, clave=str(uuid4()), accion=accion, **nota)
        assert client.get(SALA + "/movimientos", headers=auth_sala).json() == antes
    assert len(antes) == 6
    assert client.get(SALA + "/panorama", headers=auth_sala).json()["movimientos_hoy"] == {
        "personal": 2,
        "materiales": 2,
        "visitantes": 2,
    }
    post(client, "/api/sesion/cerrar/" + str(sid), auth_operador, 200)
