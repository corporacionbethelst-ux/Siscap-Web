from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import select

from app.models.ss import Hallazgo
from app.ss.analisis import dia
from app.ss.permisos import ahora
from tests.test_ss import CENTRAL, RAZON, SS, abrir, muestra, post
from tests.test_ss import equipo as equipo


def periodo():
    hoy = dia(ahora())
    return dict(desde=str(hoy - timedelta(days=6)), hasta=str(hoy))


def test_historial_territorial(client, equipo, auth_operador, auth_admin, auth_sala):
    e = equipo
    h = post(client, SS + "/hallazgos", e["campo"], **muestra(e))
    for actor in [auth_admin, auth_operador, auth_sala, e["campo"], e["central"]]:
        post(client, SS + "/buscar", actor, 403, **periodo())
    post(client, CENTRAL + "/buscar", e["supervisor"], 403, **periodo())
    post(client, CENTRAL + "/buscar", e["central"], 404, **periodo(), territorio_id=e["SUR"])
    post(client, SS + "/buscar", e["operador"], 403, **periodo(), responsable_id=e["otro_id"])
    assert not post(client, SS + "/buscar", e["otro"], 200, **periodo())["items"]
    for base, perfil in [(SS, "operador"), (SS, "supervisor"), (CENTRAL, "central")]:
        for texto in ["H-" + h["id"][:8].upper(), "puerta", "Norte"]:
            d = post(client, base + "/buscar", e[perfil], 200, **periodo(), texto=texto)
            assert d["hallazgos"] == 1 and d["items"][0]["id"] == h["id"]
            assert not set(d["items"][0]) & {"relato", "ubicacion", "autor_id", "longitud", "latitud", "evidencias"}
    for term in ["%", "_", "inexistente"]:
        assert not post(client, SS + "/buscar", e["operador"], 200, **periodo(), texto=term)["items"]


def test_fechas_y_paginacion(client, db, equipo):
    e = equipo
    for _ in range(22):
        post(client, SS + "/hallazgos", e["campo"], **muestra(e))
    inicio = datetime(2025, 2, 10, 4, tzinfo=UTC)
    for i, fila in enumerate(db.scalars(select(Hallazgo))):
        fila.recibido = inicio + (timedelta(days=1) if i == 21 else timedelta(0))
    db.commit()

    def pagina(offset):
        return post(client, SS + "/buscar", e["supervisor"], 200, desde="2025-02-10", hasta="2025-02-10", offset=offset)

    a, b = pagina(0), pagina(20)
    assert a["hallazgos"] == b["hallazgos"] == 21 and len(a["items"]) == 20
    assert len({x["id"] for x in a["items"] + b["items"]}) == 21
    for invalido in [
        dict(desde="2020-01-01"),
        dict(offset=-1),
        dict(texto="x" * 81),
        dict(estado="otro"),
        dict(sala_id=2),
    ]:
        post(client, SS + "/buscar", e["supervisor"], 422, **{**periodo(), **invalido})


def test_desglose_indicadores_y_vinculos(client, equipo):
    e = equipo
    c = abrir(client, e)
    for revision, (rol, datos) in enumerate(
        [
            ("operador", dict(accion="verificar")),
            ("supervisor", dict(accion="asignar", prioridad="alta", motivo=RAZON, responsable_id=e["operador_id"])),
            ("operador", dict(accion="aceptar")),
            ("operador", dict(accion="resolver", actuacion="Inspección", resultado="OK", observaciones="OK")),
            ("supervisor", dict(accion="cerrar", motivo=RAZON)),
        ],
        1,
    ):
        post(
            client, SS + "/casos/" + c["id"] + "/acciones", e[rol], 200, clave=str(uuid4()), revision=revision, **datos
        )
    segundo = abrir(client, e)

    def buscar(**f):
        return post(client, CENTRAL + "/buscar", e["central"], 200, **periodo(), **f)

    d = buscar(responsable_id=e["operador_id"])
    assert d["casos"] == d["hallazgos"] == 1 and list(d["responsables"].values()) == ["operador"]
    assert all(x["caso_id"] == c["id"] for x in d["items"])
    assert buscar(texto=d["items"][0]["codigo"])["hallazgos"] == 1
    assert buscar(estado="reincidentes")["items"][0]["id"] == segundo["id"]
    assert buscar(clase="hallazgos", estado="vinculado")["hallazgos"] == 2
    assert buscar(estado="cerrado")["items"][0]["id"] == c["id"]
    assert buscar(estado="fuera_plazo")["casos"] == 0
    total = client.get(CENTRAL + "/gerencia", headers=e["central"]).json()["actual"]["total"]
    for k, f in [
        ("casos", {}),
        ("criticos", dict(prioridad="critica")),
        ("resueltos", dict(estado="resueltos")),
        ("reincidentes", dict(estado="reincidentes")),
        ("atenciones", dict(estado="atendidos")),
        ("en_plazo", dict(estado="en_plazo")),
    ]:
        d = buscar(clase="casos", **f)
        assert d["casos"] == total[k] and d["hallazgos"] == 0
