"""Contratos de SS-1 con cuentas ficticias y bases efímeras."""

import asyncio
import json
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.core.security import create_access_token
from app.core.tiempo_real import transmitir
from app.models.models import Departamento, Usuario
from app.models.ss import Aviso, Historial, Solicitud
from app.ss.consultas import instantanea

ADMIN = "/api/central/ss/admin"
CENTRAL = "/api/central/ss"
SS = "/api/ss"
RAZON = "Ensayo de Sala"


def post(client, url, cabecera, esperado=201, **campos):
    r = client.post(url, headers=cabecera, json=campos)
    assert r.status_code == esperado, r.text
    return r.json()


@pytest.fixture()
def equipo(client, db, claves, auth_admin):
    areas = {a.codigo: a.id for a in db.scalars(select(Departamento))}
    datos = {}
    for nombre, rol in (
        ("campo", "REPORTANTE_SS"),
        ("operador", "OPERADOR_SS"),
        ("supervisor", "SUPERVISOR_SS"),
        ("central", "GESTOR_CENTRAL"),
        ("otro", "OPERADOR_SS"),
    ):
        u = Usuario(
            usuario=nombre,
            password=claves["OPERADOR"],
            rol=rol,
            estatus="ACTIVO",
            nombre_completo=nombre,
            departamento_id=areas["CENTRAL" if nombre == "central" else "SS"],
        )
        db.add(u)
        db.flush()
        token = create_access_token(
            {"sub": nombre, "rol": rol, "version_acceso": 0, "departamento_id": u.departamento_id}
        )
        datos[nombre] = {"Authorization": "Bearer " + token}
        datos[nombre + "_id"] = u.id
    db.commit()
    for nombre, codigo in (("territorios", "NORTE"), ("territorios", "SUR"), ("tipos", "FALLA")):
        datos[codigo] = post(
            client, ADMIN + "/catalogos/" + nombre, auth_admin, codigo=codigo, nombre=codigo, razon=RAZON
        )["id"]
    for nombre in ("campo", "operador", "supervisor", "central", "otro"):
        datos[nombre + "_permiso"] = post(
            client,
            ADMIN + "/permisos",
            auth_admin,
            usuario_id=datos[nombre + "_id"],
            territorio_id=datos["SUR" if nombre == "otro" else "NORTE"],
            capacidad="monitoreo" if nombre == "central" else "gestion",
            razon=RAZON,
        )["id"]
    return datos


def muestra(e):
    return dict(
        clave=str(uuid4()),
        tipo_id=e["FALLA"],
        territorio_id=e["NORTE"],
        prioridad="critica",
        ubicacion="Norte",
        relato="Revisar puerta",
        latitud=1,
        longitud=2,
    )


def abrir(client, e):
    h = post(client, SS + "/hallazgos", e["campo"], **muestra(e))
    return post(client, SS + "/casos", e["operador"], hallazgo_id=h["id"], titulo="Puerta", clave=str(uuid4()))


def test_aislamiento(client, db, equipo, auth_sala, auth_admin, auth_operador, apertura_payload):
    e = equipo
    for actor in (auth_admin, auth_operador, auth_sala, e["central"]):
        assert client.get(SS + "/bandeja", headers=actor).status_code == 403
        post(client, SS + "/hallazgos", actor, 403, **muestra(e))
    for actor in (e["campo"], e["operador"], e["supervisor"]):
        for url in ("/api/personal/", "/api/sala-situacional/panorama", CENTRAL + "/panel", "/api/cuentas"):
            assert client.get(url, headers=actor).status_code == 403
        post(client, "/api/sesion/apertura", actor, 403, **apertura_payload)
    assert client.get(CENTRAL + "/panel", headers=auth_admin).status_code == 403
    assert client.get(ADMIN + "/configuracion", headers=e["central"]).status_code == 403
    config = client.get(ADMIN + "/configuracion", headers=auth_admin).json()
    assert config["sin_cobertura"] == [e["SUR"]]
    assert client.get(SS + "/catalogos", headers=e["operador"]).json()["territorios"] == [
        {"id": e["NORTE"], "codigo": "NORTE", "nombre": "NORTE"}
    ]
    antes = client.get("/api/consolidacion/resumen", headers=e["central"]).json()["totales"]
    datos = muestra(e)
    h = post(client, SS + "/hallazgos", e["campo"], **datos)
    assert post(client, SS + "/hallazgos", e["campo"], **datos) == h
    post(client, SS + "/hallazgos", e["campo"], 409, **dict(datos, relato="otro"))
    post(client, SS + "/hallazgos", e["campo"], 404, **dict(muestra(e), territorio_id=e["SUR"]))
    assert db.query(Historial).count() == db.query(Solicitud).count() == 1
    assert db.query(Aviso).count() == 2
    assert client.get(CENTRAL + "/panel", headers=e["central"]).json()["totales"]["pendientes"] == 1
    assert client.get(CENTRAL + "/panel", headers=e["central"], params={"territorio_id": e["SUR"]}).status_code == 404
    ruta = "/hallazgos/" + h["id"]
    assert client.get(SS + ruta, headers=e["otro"]).status_code == 404
    assert client.get(SS + ruta, headers=e["campo"]).json()["latitud"] == 1
    assert "latitud" not in client.get(CENTRAL + ruta, headers=e["central"]).json()
    post(
        client,
        ADMIN + "/permisos",
        auth_admin,
        usuario_id=e["central_id"],
        territorio_id=e["NORTE"],
        capacidad="gps",
        razon=RAZON,
    )
    assert client.get(CENTRAL + ruta, headers=e["central"]).json()["longitud"] == 2
    assert antes == client.get("/api/consolidacion/resumen", headers=e["central"]).json()["totales"]
    assert client.get("/api/sala-situacional/panorama", headers=auth_sala).status_code == 200


def test_ciclo(client, db, equipo, auth_admin):
    e = equipo
    c = abrir(client, e)
    ruta = "/casos/" + c["id"]
    op = e["operador"]
    sup = e["supervisor"]

    lista = client.get(SS + "/responsables", headers=sup, params={"territorio_id": e["NORTE"]})
    assert lista.json() == [{"id": e["operador_id"], "nombre_completo": "operador"}]

    def accion(actor, revision, a, status=200, **campos):
        return post(
            client, SS + ruta + "/acciones", actor, status, clave=str(uuid4()), revision=revision, accion=a, **campos
        )

    h = post(client, SS + "/hallazgos", op, **muestra(e))
    assert client.get(SS + "/hallazgos/" + h["id"], headers=e["campo"]).status_code == 404
    assert client.get(SS + ruta, headers=e["campo"]).status_code == 403
    assert client.get(SS + ruta, headers=e["otro"]).status_code == 404
    accion(op, 1, "vincular", hallazgo_id=h["id"], motivo="Coincide")
    accion(op, 1, "verificar", 409)
    accion(op, 2, "verificar")
    asignar = dict(responsable_id=e["operador_id"], prioridad="alta", motivo=RAZON)
    accion(op, 3, "asignar", 403, **asignar)
    accion(sup, 3, "asignar", 409, **dict(asignar, responsable_id=e["otro_id"]))
    accion(sup, 3, "asignar", **asignar)
    accion(op, 4, "aceptar")
    sol = dict(actuacion="Comprobar", resultado="Corregido", observaciones="Revisión")
    accion(op, 5, "resolver", **sol)
    accion(sup, 6, "devolver", motivo="Falta constancia")
    accion(op, 7, "resolver", **sol)
    accion(op, 8, "cerrar", 403, motivo=RAZON)
    accion(sup, 8, "cerrar", motivo="Verificado")
    accion(sup, 9, "reabrir", motivo="Reincidencia")
    accion(sup, 10, "asignar", **asignar)
    accion(op, 11, "aceptar")
    post(client, CENTRAL + ruta + "/escalar", e["central"], 403, clave=str(uuid4()), motivo=RAZON)
    post(
        client,
        ADMIN + "/permisos",
        auth_admin,
        usuario_id=e["central_id"],
        territorio_id=e["NORTE"],
        capacidad="escalar",
        razon=RAZON,
    )
    post(client, CENTRAL + ruta + "/escalar", e["central"], 200, clave=str(uuid4()), motivo=RAZON)
    expediente = client.get(CENTRAL + ruta, headers=e["central"]).json()
    assert expediente["estado"] == "en_atencion"
    assert len(expediente["respuestas"]) == len(expediente["ciclos"]) == len(expediente["hallazgos"]) == 2
    assert expediente["ciclos"][0]["cierre"] and expediente["ciclos"][1]["cierre"] is None
    assert expediente["historial"][-1]["accion"] == "escalar"
    assert expediente["historial"][-1]["actor_id"] == e["central_id"]
    assert db.query(Historial).count() == 15
    panel = client.get(CENTRAL + "/panel", headers=e["central"]).json()
    assert panel["totales"]["abiertos"] == 1 and panel["totales"]["pendientes"] == 0
    assert panel["casos"][0]["revision"] == 13


def test_directorio(client, auth_admin, db):
    areas = {a.codigo: a.id for a in db.scalars(select(Departamento))}
    datos = dict(
        usuario="piloto", nombre_completo="Ensayo", perfil_ss="OPERADOR_SS", password="Test-Temporal-45", razon=RAZON
    )
    post(client, "/api/cuentas", auth_admin, 409, departamento_id=areas["DPP"], **datos)
    u = post(client, "/api/cuentas", auth_admin, departamento_id=areas["SS"], **datos)
    assert u["rol"] == "OPERADOR_SS"
    login = client.post(
        "/api/auth/login", data={"username": "piloto", "password": datos["password"], "nueva_clave": "Otra-Test-5021"}
    )
    assert login.status_code == 200, login.text
    cab = {"Authorization": "Bearer " + login.json()["access_token"]}
    assert client.get(SS + "/bandeja", headers=cab).status_code == 403
    assert client.get("/api/auth/me", headers=cab).json()["rol"] == "OPERADOR_SS"
    assert u["id"] not in {r["id"] for r in client.get("/api/admin/usuarios", headers=auth_admin).json()}


def test_stream_y_revocacion(client, auth_admin, equipo, motor):
    e = equipo
    token = e["central"]["Authorization"].split()[1]

    async def comprobar():
        flujo = transmitir(motor, token, {}, instantanea=instantanea, sala=True)

        async def siguiente():
            return await asyncio.wait_for(anext(flujo), timeout=5)

        try:
            assert json.loads((await siguiente()).split("data: ")[1])["totales"]["pendientes"] == 0
            post(client, SS + "/hallazgos", e["campo"], **muestra(e))
            cambio = await siguiente()
            assert "latitud" not in cambio
            assert json.loads(cambio.split("data: ")[1])["totales"]["pendientes"] == 1
            post(client, ADMIN + "/permisos/" + e["central_permiso"] + "/revocar", auth_admin, 200, razon=RAZON)
            assert "event: fin" in await siguiente()
        finally:
            await flujo.aclose()

    asyncio.run(comprobar())
    assert client.get(CENTRAL + "/panel", headers=e["central"]).status_code == 401


def test_desvinculacion_y_descartes(client, equipo):
    e = equipo
    c = abrir(client, e)
    ruta = "/casos/" + c["id"]
    sup = e["supervisor"]
    h = client.get(SS + ruta, headers=sup).json()["hallazgos"][0]["id"]
    quitar = dict(accion="desvincular", hallazgo_id=h, motivo=RAZON)
    post(client, SS + ruta + "/acciones", sup, 409, clave=str(uuid4()), revision=1, **quitar)
    nuevo = post(client, SS + "/hallazgos", e["campo"], **muestra(e))
    post(
        client,
        SS + ruta + "/acciones",
        sup,
        200,
        clave=str(uuid4()),
        revision=1,
        accion="vincular",
        hallazgo_id=nuevo["id"],
        motivo=RAZON,
    )
    post(client, SS + ruta + "/acciones", sup, 200, clave=str(uuid4()), revision=2, **quitar)
    url = SS + "/hallazgos/" + h + "/descartar"
    post(client, url, e["operador"], 403, clave=str(uuid4()), motivo=RAZON)
    post(client, url, sup, 200, clave=str(uuid4()), motivo=RAZON)
    panel = client.get(CENTRAL + "/panel", headers=e["central"]).json()
    assert panel["ultimos_cambios"][0]["accion"] == "descartar"
    assert panel["totales"]["pendientes"] == 0


def test_revocar_al_trasladar(client, auth_admin, equipo, db):
    e = equipo
    datos = dict(usuario_id=e["operador_id"], capacidad="gestion", territorio_id=e["NORTE"], razon=RAZON)
    post(client, ADMIN + "/permisos", auth_admin, 409, **datos)
    post(client, ADMIN + "/permisos", auth_admin, 409, **dict(datos, capacidad="monitoreo"))
    sid = db.scalar(select(Departamento.id).where(Departamento.codigo == "SS"))
    for perfil in ("OBSERVADOR_SALA", "OPERADOR_SS"):
        r = client.put(
            f"/api/departamentos/{sid}/usuarios/{e['operador_id']}",
            headers=auth_admin,
            json=dict(rol=perfil, razon=RAZON),
        )
        assert r.status_code == 200, r.text
    assert client.get(SS + "/catalogos", headers=e["operador"]).status_code == 401
    config = client.get(ADMIN + "/configuracion", headers=auth_admin).json()
    assert all(p["usuario_id"] != e["operador_id"] for p in config["permisos"])


def test_cierre_concurrente(client, db, equipo, motor):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from uuid import UUID

    from fastapi import HTTPException

    from app.core.security import autenticar
    from app.db.session import SessionLocal
    from app.ss.api import cambiar
    from app.ss.esquemas import Decision
    from app.ss.permisos import resolver

    if motor.dialect.name != "postgresql":
        pytest.skip("Requiere bloqueos de fila en PostgreSQL")
    e = equipo
    c = abrir(client, e)
    ruta = SS + "/casos/" + c["id"] + "/acciones"
    for rev, (actor, datos) in enumerate(
        [
            ("operador", dict(accion="verificar")),
            ("supervisor", dict(accion="asignar", prioridad="alta", motivo=RAZON, responsable_id=e["operador_id"])),
            ("operador", dict(accion="aceptar")),
            ("operador", dict(accion="resolver", actuacion="Inspección", resultado="OK", observaciones="OK")),
        ],
        1,
    ):
        post(client, ruta, e[actor], 200, clave=str(uuid4()), revision=rev, **datos)
    barrera = Barrier(2, timeout=5)

    def cerrar(_):
        with SessionLocal(bind=motor) as sesion:
            ctx = resolver(sesion, autenticar(e["supervisor"]["Authorization"].split()[1], sesion))
            barrera.wait()
            try:
                cambiar(UUID(c["id"]), Decision(clave=uuid4(), revision=5, accion="cerrar", motivo=RAZON), sesion, ctx)
                return 200
            except HTTPException as exc:
                return exc.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(cerrar, range(2))) == [200, 409]
    assert db.query(Historial).filter_by(accion="cerrar").count() == 1


def test_fallo_no_publica(client, equipo, db, motor, monkeypatch):
    """Fallar después de escribir el historial debe revertir incluso el aviso de PostgreSQL."""
    from select import select as esperar

    from app.core.tiempo_real import _escuchar
    from app.ss import operacion

    original = operacion.registrar

    def fallar(*args, **kwargs):
        original(*args, **kwargs)
        raise RuntimeError("Fallo de ensayo")

    datos = muestra(equipo)
    listener = _escuchar(motor, sala=True) if motor.dialect.name == "postgresql" else None
    try:
        with monkeypatch.context() as parche:
            parche.setattr(operacion, "registrar", fallar)
            with pytest.raises(RuntimeError, match="Fallo de ensayo"):
                post(client, SS + "/hallazgos", equipo["campo"], **datos)
        if listener:
            assert not esperar([listener], [], [], 0.1)[0]
        assert db.query(Historial).count() == db.query(Solicitud).count() == db.query(Aviso).count() == 0
        post(client, SS + "/hallazgos", equipo["campo"], **datos)
        if listener:
            assert esperar([listener], [], [], 2)[0]
            listener.poll()
            assert [(n.channel, n.payload) for n in listener.notifies] == [("siscap_ss", "")]
    finally:
        if listener:
            listener.close()


def test_migrar_desde_cuentas_con_datos(motor):
    from subprocess import CalledProcessError

    from tests.postgres import alembic, postgres_temporal

    if motor.dialect.name != "postgresql":
        pytest.skip("Requiere Alembic sobre PostgreSQL temporal")
    with postgres_temporal() as engine:
        alembic(engine, "upgrade", "0005_cuentas")
        with engine.begin() as con:
            con.exec_driver_sql("""INSERT INTO zonas (nombre,estatus,departamento_id)
                SELECT 'Zona histórica','ACTIVO',id FROM departamentos WHERE codigo='DPP'""")

            def fotografia(cx):
                return [
                    cx.exec_driver_sql(f"SELECT * FROM {tabla} ORDER BY 1,2").all()
                    for tabla in ("zonas", "departamentos", "alcances_sala")
                ]

            anterior = fotografia(con)
            assert anterior[0]
        alembic(engine, "upgrade", "head")
        alembic(engine, "check")
        with engine.begin() as con:
            assert fotografia(con) == anterior
            con.exec_driver_sql("""INSERT INTO ss_territorios (id,sala_id,codigo,nombre,activo)
                SELECT gen_random_uuid(),id,'NORTE','Norte',true FROM departamentos WHERE codigo='SS'""")
        with pytest.raises(CalledProcessError):
            alembic(engine, "downgrade", "0005_cuentas")
        with engine.connect() as con:
            assert con.exec_driver_sql("SELECT codigo FROM ss_territorios").scalar_one() == "NORTE"
            assert fotografia(con) == anterior
