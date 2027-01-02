from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.core.security import autenticar, create_access_token
from app.db.session import SessionLocal
from app.models.models import Evento, Usuario
from app.models.ss import Hallazgo, Relevo
from app.ss.api import recibir_guardia
from app.ss.permisos import resolver
from app.ss.relevos import Recepcion
from tests.test_ss import ADMIN, CENTRAL, RAZON, SS, abrir, muestra, post
from tests.test_ss import equipo as equipo
from tests.test_ss4 import conceder
from tests.test_ss6 import solicitar

S = SS + "/relevos"
C = CENTRAL + "/relevos"


@pytest.fixture(autouse=True)
def limpiar_partes(motor, db):
    yield
    # La protección contra DELETE solo requiere esta limpieza en PostgreSQL efímero.
    if motor.dialect.name == "postgresql":
        db.rollback()
        db.connection().exec_driver_sql("TRUNCATE TABLE ss_relevos, ss_hitos_guardia, ss_reglas_guardia")
        db.commit()


def supervisor(client, db, e, admin, nombre, zona="NORTE"):
    original = db.get(Usuario, e["supervisor_id"])
    u = Usuario(
        usuario=nombre,
        rol=original.rol,
        nombre_completo=nombre,
        password=original.password,
        departamento_id=original.departamento_id,
        estatus="ACTIVO",
    )
    db.add(u)
    db.commit()
    token = create_access_token(
        {"sub": nombre, "rol": u.rol, "version_acceso": 0, "departamento_id": u.departamento_id}
    )
    post(client, ADMIN + "/permisos", admin, usuario_id=u.id, territorio_id=e[zona], capacidad="gestion", razon=RAZON)
    return {"Authorization": "Bearer " + token}


def previa(client, e):
    r = client.get(S + "/previa", params={"territorio_id": e["NORTE"]}, headers=e["supervisor"])
    assert r.status_code == 200, r.text
    return r.json()


def envio(e, d):
    return dict(territorio_id=e["NORTE"], version=d["version"], nota="Revisar el portón", clave=str(uuid4()))


def test_relevo_completo(client, db, equipo, auth_admin):
    e = equipo
    otro = supervisor(client, db, e, auth_admin, "entrante")
    conceder(client, auth_admin, e, "central", "escalar")
    c = abrir(client, e)
    solicitar(client, e, c)
    post(client, SS + "/hallazgos", e["campo"], **muestra(e))
    for h in db.scalars(select(Hallazgo)):
        h.recibido -= timedelta(minutes=6)
    db.commit()
    parte = previa(client, e)
    assert parte["totales"] == dict(casos=1, hallazgos=1, criticos=2, vencidos=1, solicitudes=1, sin_acuse=1)
    assert not any(x in str(parte) for x in ("latitud", "longitud", "relato", "Revisar puerta"))
    datos = envio(e, parte)
    d = post(client, S, e["supervisor"], **datos)
    assert post(client, S, e["supervisor"], **datos) == d
    post(client, S, e["supervisor"], 409, **envio(e, parte))
    ruta = "/" + d["id"]
    central = client.get(C + ruta, headers=e["central"]).json()
    assert central["parte"] == parte and not central["puede_recibir"]
    assert client.get(CENTRAL + "/panel", headers=e["central"]).json()["relevos"] == {"pendientes": 1, "version": 1}
    recibir = S + ruta + "/recibir"
    cuerpo = dict(clave=str(uuid4()), version=parte["version"])
    post(client, recibir, e["supervisor"], 403, **cuerpo)
    post(client, SS + "/hallazgos", e["campo"], **muestra(e))
    post(client, recibir, otro, 409, **cuerpo)
    actual = client.get(S + ruta, headers=otro).json()
    assert actual["puede_recibir"] and actual["parte"] == parte
    cuerpo.update(version=actual["comparacion"]["version"], nota="Recibido con una novedad")
    r = post(client, recibir, otro, 200, **cuerpo)
    assert post(client, recibir, otro, 200, **cuerpo) == r
    post(client, recibir, otro, 409, **dict(cuerpo, clave=str(uuid4())))
    post(client, SS + "/hallazgos", e["campo"], **muestra(e))
    final = client.get(C + ruta, headers=e["central"]).json()
    assert final["entrante"] == "entrante" and final["saliente"] == "supervisor"
    assert final["comparacion"] == actual["comparacion"] and final["parte"] == parte
    assert client.get(CENTRAL + "/panel", headers=e["central"]).json()["relevos"] == {"pendientes": 0, "version": 2}
    assert not client.get(C + "?estado=pendientes", headers=e["central"]).json()["items"]
    assert len(client.get(C + "?estado=recibidos", headers=e["central"]).json()["items"]) == 1
    assert db.query(Evento).filter(Evento.accion.in_(["SS_ENTREGAR_GUARDIA", "SS_RECIBIR_GUARDIA"])).count() == 2
    post(client, S, otro, **envio(e, previa(client, e)))


def test_aislado_y_desactualizado(client, db, equipo, auth_admin, auth_sala, auth_operador):
    e = equipo
    actor = e["supervisor"]
    sur = supervisor(client, db, e, auth_admin, "jefesur", "SUR")
    datos = envio(e, previa(client, e))
    for a in [auth_admin, auth_operador, auth_sala, e["central"], e["operador"], e["campo"]]:
        assert client.get(S, headers=a).status_code == 403
        post(client, S, a, 403, **datos)
    post(client, S, sur, 404, **datos)
    post(client, S, actor, 422, **dict(datos, nota="   "))
    post(client, S, actor, 422, **dict(datos, parte=[]))
    post(client, SS + "/hallazgos", e["campo"], **muestra(e))
    post(client, S, actor, 409, **datos)
    rid = post(client, S, actor, **envio(e, previa(client, e)))["id"]
    assert client.get(S + "/" + rid, headers=sur).status_code == 404
    assert not client.get(S, headers=sur).json()["items"]
    post(client, S + "/" + rid + "/recibir", sur, 404, clave=str(uuid4()), version=datos["version"])
    assert client.get(C + "?territorio_id=" + e["SUR"], headers=e["central"]).status_code == 404
    assert client.post(C + "/" + rid + "/recibir", headers=e["central"]).status_code in (404, 405)


def test_dos_recepciones(client, db, equipo, auth_admin, motor):
    if motor.dialect.name != "postgresql":
        pytest.skip("Bloqueo de fila de PostgreSQL")
    e = equipo
    actores = [supervisor(client, db, e, auth_admin, n) for n in ("entrante1", "entrante2")]
    p = previa(client, e)
    rid = UUID(post(client, S, e["supervisor"], **envio(e, p))["id"])
    barrera = Barrier(2, timeout=10)

    def confirmar(a):
        with SessionLocal(bind=motor) as sesion:
            ctx = resolver(sesion, autenticar(a["Authorization"].split()[1], sesion))
            barrera.wait()
            try:
                recibir_guardia(rid, Recepcion(clave=uuid4(), version=p["version"]), sesion, ctx)
                return 200
            except HTTPException as exc:
                return exc.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(confirmar, actores)) == [200, 409]
    assert db.query(Relevo).filter(Relevo.recepcion.is_not(None)).count() == 1


def test_turno_dpp_independiente(client, db, equipo, auth_admin, auth_sala, auth_operador, apertura_payload):
    from tests.test_movimientos_sala import DATOS, SALA

    e = equipo
    otro = supervisor(client, db, e, auth_admin, "entrante")
    sid = post(client, "/api/sesion/apertura", auth_operador, **(apertura_payload | {"punto_control": "PRINCIPAL"}))[
        "id"
    ]
    post(client, "/api/visitantes/catalogo", auth_operador, cedula="900001", nombres="Visita de prueba")
    p = previa(client, e)
    for tipo in ("ENTRADA", "SALIDA"):
        for movimiento, campos in DATOS.items():
            post(client, movimiento + "?sesion_id=" + str(sid), auth_operador, tipo_movimiento=tipo, **campos)
        antes = client.get(SALA + "/movimientos", headers=auth_sala).json()
        if tipo == "ENTRADA":
            rid = post(client, S, e["supervisor"], **envio(e, p))["id"]
        else:
            post(client, S + "/" + rid + "/recibir", otro, 200, clave=str(uuid4()), version=p["version"])
        assert client.get(SALA + "/movimientos", headers=auth_sala).json() == antes
    assert len(antes) == 6
    post(client, "/api/sesion/cerrar/" + str(sid), auth_operador, 200)


def test_central_en_vivo_y_revocacion(client, equipo, auth_admin, db, motor):
    import asyncio
    import json

    from app.core.tiempo_real import transmitir
    from app.ss.consultas import instantanea

    e = equipo
    otro = supervisor(client, db, e, auth_admin, "entrante")
    p = previa(client, e)

    async def verificar():
        flujo = transmitir(motor, e["central"]["Authorization"].split()[1], {}, instantanea=instantanea, sala=True)

        async def estado():
            cambio = await asyncio.wait_for(anext(flujo), timeout=5)
            assert "Revisar el portón" not in cambio
            return json.loads(cambio.split("data: ")[1])["relevos"]

        try:
            assert (await estado())["pendientes"] == 0
            rid = post(client, S, e["supervisor"], **envio(e, p))["id"]
            assert (await estado())["pendientes"] == 1
            post(client, S + "/" + rid + "/recibir", otro, 200, clave=str(uuid4()), version=p["version"])
            assert (await estado()) == dict(pendientes=0, version=2)
            post(client, ADMIN + "/permisos/" + e["central_permiso"] + "/revocar", auth_admin, 200, razon=RAZON)
            assert "event: fin" in await asyncio.wait_for(anext(flujo), timeout=5)
            assert client.get(C + "/" + rid, headers=e["central"]).status_code in (401, 403)
        finally:
            await flujo.aclose()

    asyncio.run(verificar())


def test_inmutabilidad(client, db, equipo, auth_admin, motor):
    from sqlalchemy.exc import DBAPIError

    if motor.dialect.name != "postgresql":
        pytest.skip("Protección de los registros en PostgreSQL")
    e = equipo
    otro = supervisor(client, db, e, auth_admin, "entrante")
    p = previa(client, e)
    rid = post(client, S, e["supervisor"], **envio(e, p))["id"]
    for paso in ("entrega", "recepcion"):
        if paso == "recepcion":
            post(client, S + "/" + rid + "/recibir", otro, 200, clave=str(uuid4()), version=p["version"])
        for sql in ("UPDATE ss_relevos SET nota='Modificada'", "DELETE FROM ss_relevos"):
            with pytest.raises(DBAPIError, match="Relevo protegido"), motor.begin() as conn:
                conn.exec_driver_sql(sql)
        assert client.get(C + "/" + rid, headers=e["central"]).json()["nota"] == "Revisar el portón"
