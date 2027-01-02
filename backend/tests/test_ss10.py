from datetime import UTC, datetime, timedelta
from io import BytesIO
from unittest.mock import patch
from uuid import uuid4

from openpyxl import load_workbook

from app.models.models import Evento
from app.ss.plazo_guardia import medir
from tests.test_ss import ADMIN, CENTRAL, SS, post
from tests.test_ss import equipo as equipo
from tests.test_ss4 import conceder
from tests.test_ss9 import C, S, envio, previa, supervisor
from tests.test_ss9 import limpiar_partes as limpiar_partes

T = datetime(2026, 5, 4, 4, tzinfo=UTC)
PERIODO = dict(desde="2026-05-04", hasta="2026-05-04")


def crear(client, e, t, entrante=None, minutos=0):
    with patch("app.ss.relevos.ahora", return_value=t):
        p = previa(client, e)
        rid = post(client, S, e["supervisor"], **envio(e, p))["id"]
    if entrante:
        with patch("app.ss.relevos.ahora", return_value=t + timedelta(minutes=minutos)):
            post(
                client,
                S + "/" + rid + "/recibir",
                entrante,
                200,
                version=p["version"],
                clave=str(uuid4()),
                nota="Mensaje privado",
            )
    return rid


def test_limites():
    for s, valor in [(599, "espera"), (600, "proximo"), (900, "proximo"), (901, "demora")]:
        assert medir(T, None, T + timedelta(seconds=s))["estado"] == valor
    limite = T + timedelta(minutes=15)
    assert medir(T, limite, T)["estado"] == "a_tiempo"
    assert medir(T, limite + timedelta(microseconds=1), T)["estado"] == "tarde"


def test_alerta_compartida(client, equipo):
    e = equipo
    rid = crear(client, e, T)
    for minutos, alertas in [(9, (0, 0)), (10, (1, 0)), (15, (1, 0)), (16, (0, 1))]:
        with patch("app.ss.plazo_guardia.ahora", return_value=T + timedelta(minutes=minutos)):
            for ruta, perfil in [(SS + "/avisos", "supervisor"), (CENTRAL + "/panel", "central")]:
                d = client.get(ruta, headers=e[perfil]).json()
                assert d["alertas_relevos"] == dict(proximo=alertas[0], demora=alertas[1])
    with patch("app.ss.relevos.ahora", return_value=T + timedelta(minutes=45)):
        assert client.get(C + "/" + rid, headers=e["central"]).json()["tiempo"]["demora_s"] == 1800


def test_periodo_y_balance(client, db, equipo, auth_admin):
    e = equipo
    otro = supervisor(client, db, e, auth_admin, "entrante")
    crear(client, e, T - timedelta(seconds=1), otro, 0)
    crear(client, e, T, otro, 15)
    crear(client, e, T + timedelta(hours=1), otro, 25)
    rid = crear(client, e, T + timedelta(hours=23))
    with patch("app.ss.balance_guardias.ahora", return_value=T + timedelta(days=1)):
        for base, rol in [(C, "central"), (S, "supervisor")]:
            r = client.get(base + "/balance", headers=e[rol], params={**PERIODO, "estado": "demora"})
            assert r.status_code == 200, r.text
            d = r.json()
            assert d["total"].items() <= d["territorios"][0].items()
            m = d["total"]
            assert m["total"] == 3 and m["recibidos"] == 2 and m["pendientes"] == 1 and m["demora"] == 1
            assert m["media_s"] == 1200 and m["cumplimiento"] == 50
            assert d["cantidad"] == 1 and d["items"][0]["id"] == rid
            assert not any(k in r.text for k in ("portón", "entrante", "Mensaje privado", "nota", "latitud"))
            assert not d["exportar"]
    vacio = client.get(
        C + "/balance", headers=e["central"], params={"desde": "2026-05-05", "hasta": "2026-05-05"}
    ).json()
    assert vacio["total"]["total"] == 0 and vacio["total"]["cumplimiento"] is None


def test_permisos_y_archivos(client, db, equipo, auth_admin, auth_sala, auth_operador):
    e = equipo
    for actor in (auth_operador, auth_sala, auth_admin, e["operador"], e["campo"], e["central"]):
        assert client.get(S + "/balance", headers=actor, params=PERIODO).status_code == 403
    for ext in ("pdf", "xlsx"):
        assert client.get(C + "/informe/" + ext, headers=e["central"], params=PERIODO).status_code == 403
    for invalido in (dict(desde="2020-01-01"), dict(estado="xx"), dict(offset=-1), dict(hasta="2026-05-02")):
        assert client.get(C + "/balance", headers=e["central"], params=PERIODO | invalido).status_code == 422
    conceder(client, auth_admin, e, "central", "exportar")
    conceder(client, auth_admin, e, "supervisor", "exportar")
    assert (
        client.get(C + "/balance", headers=e["central"], params=PERIODO | dict(territorio_id=e["SUR"])).status_code
        == 404
    )
    post(
        client,
        ADMIN + "/permisos",
        auth_admin,
        usuario_id=e["central_id"],
        territorio_id=e["SUR"],
        capacidad="monitoreo",
        razon="Control de acceso",
    )
    assert client.get(C + "/informe/pdf", headers=e["central"], params=PERIODO).status_code == 403
    otro = supervisor(client, db, e, auth_admin, "entrante")
    for n in range(11):
        crear(client, e, T + timedelta(hours=n), otro, 5)
    params = PERIODO | dict(territorio_id=e["NORTE"])
    consulta = client.get(C + "/balance", headers=e["central"], params=params | dict(offset=10)).json()
    assert consulta["cantidad"] == 11 and len(consulta["items"]) == 1
    for ruta, actor in [(S, e["supervisor"]), (C, e["central"])]:
        pdf = client.get(ruta + "/informe/pdf", headers=actor, params=params)
        assert pdf.content.startswith(b"%PDF") and "no-store" in pdf.headers["cache-control"]
        excel = client.get(ruta + "/informe/xlsx", headers=actor, params=params)
        libro = load_workbook(BytesIO(excel.content))
        assert libro["Detalle de relevos"].max_row == 12
        texto = str([list(h.values) for h in libro])
        assert "NORTE" in texto and "SUR" not in texto and "entrante" not in texto
        assert "portón" not in texto and "Mensaje privado" not in texto
    auditorias = db.query(Evento).filter_by(accion="SS_EXPORTAR_RELEVOS").all()
    assert len(auditorias) == 4 and all(e["NORTE"] in x.detalle and e["SUR"] not in x.detalle for x in auditorias)
