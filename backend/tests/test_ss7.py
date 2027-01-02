from datetime import timedelta
from uuid import uuid4

from sqlalchemy import select

from app.models.ss import Acceso, Hallazgo, Historial
from app.ss.permisos import ahora
from tests.test_ss import CENTRAL, SS, abrir, muestra, post
from tests.test_ss import equipo as equipo


def test_campo(client, db, equipo):
    e = equipo
    actor = e["campo"]
    respuesta = client.get(SS + "/campo", headers=actor)
    assert respuesta.status_code == 200 and "no-store" in respuesta.headers["cache-control"]
    assert respuesta.json()["uid"] == e["campo_id"]
    assert client.get(SS + "/campo", headers=e["operador"]).status_code == 403
    ruta = SS + "/campo/" + str(e["campo_id"]) + "/hallazgos"
    datos = muestra(e)
    datos["observado"] = (ahora() - timedelta(hours=3)).isoformat()
    post(client, ruta, e["operador"], 403, **datos)
    post(client, SS + "/campo/0/hallazgos", actor, 403, **datos)
    x = post(client, ruta, actor, **datos)
    assert post(client, ruta, actor, **datos) == post(client, SS + "/hallazgos", actor, **datos) == x
    post(client, ruta, actor, 409, **(datos | dict(relato="Modificado")))
    db.scalar(select(Acceso).where(Acceso.usuario_id == e["campo_id"])).revocado = ahora()
    db.commit()
    post(client, ruta, actor, 403, **muestra(e))
    assert db.query(Hallazgo).count() == db.query(Historial).count() == 1


def test_coincidencias(client, db, equipo):
    e = equipo

    def registrar(**extras):
        return post(
            client,
            SS + "/hallazgos",
            e["campo"],
            **(muestra(e) | dict(relato="Puerta caída", ubicacion="Portón 2") | extras),
        )

    otro = registrar()
    caso = post(client, SS + "/casos", e["operador"], clave=str(uuid4()), hallazgo_id=otro["id"], titulo="Puerta")
    registrar(ubicacion="Portón 3")
    registrar(observado=(ahora() - timedelta(hours=49)).isoformat())
    registrar(relato="Tanque sin agua")
    h = registrar(relato="PUERTA CAIDA!", ubicacion="En el porton 2")
    ruta = "/hallazgos/" + h["id"] + "/coincidencias"
    assert client.get(SS + ruta, headers=e["campo"]).status_code == 403
    assert client.get(SS + ruta, headers=e["otro"]).status_code == 404
    for base, usuario in [(SS, "operador"), (SS, "supervisor"), (CENTRAL, "central")]:
        r = client.get(base + ruta, headers=e[usuario])
        assert r.json()["total"] == 1 and r.json()["items"][0]["caso_id"] == caso["id"]
        assert "latitud" not in r.text and "Portón" not in r.text
    assert db.query(Hallazgo).count() == 5
    assert client.get(SS + "/hallazgos/" + h["id"], headers=e["operador"]).json()["estado"] == "pendiente"


def test_gerencia(client, equipo, auth_admin):
    e = equipo
    ruta = CENTRAL + "/gerencia"
    for actor in (e["campo"], e["supervisor"], auth_admin):
        assert client.get(ruta, headers=actor).status_code == 403
    actor = e["central"]
    assert client.get(ruta, headers=actor, params={"territorio_id": e["SUR"]}).status_code == 404
    assert client.get(ruta, headers=actor, params={"dias": 91}).status_code == 422
    abrir(client, e)
    r = client.get(ruta, headers=actor, params={"dias": 7})
    d = r.json()
    assert len(d["actual"]["tendencia"]) == 7 and len(d["actual"]["territorios"]) == 1
    assert d["actual"]["total"]["casos"] == d["actual"]["total"]["hallazgos"] == 1
    assert d["anterior"]["total"]["casos"] == 0 and d["anterior"]["total"]["tasa"] is None
    assert not any(k in r.text for k in ("latitud", "mapa", "responsables", "Revisar puerta"))
