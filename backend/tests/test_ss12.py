import asyncio
import json
from datetime import UTC, datetime, timedelta
from io import BytesIO
from unittest.mock import patch

from openpyxl import load_workbook
from sqlalchemy import select

from app.core.tiempo_real import transmitir
from app.models.models import Evento
from app.models.ss import Hallazgo
from app.ss import mando
from app.ss.permisos import ahora
from tests.test_ss import ADMIN, CENTRAL, RAZON, SS, abrir, muestra, post
from tests.test_ss import equipo as equipo
from tests.test_ss4 import conceder
from tests.test_ss9 import limpiar_partes as limpiar_partes
from tests.test_ss10 import crear

BASE = CENTRAL + "/mando"
PANEL = BASE + "/panel"


def test_mando_permisos_y_mapa(client, equipo, auth_admin, auth_operador, auth_sala):
    e = equipo
    for actor in [auth_operador, auth_sala, auth_admin, e["supervisor"], e["operador"], e["campo"]]:
        assert client.get(PANEL, headers=actor).status_code == 403
    c = e["central"]
    assert client.get(PANEL, headers=c).json()["riesgo"] == "verde"
    assert client.get(PANEL, headers=c, params=dict(territorio_id=e["SUR"])).status_code == 404
    post(client, SS + "/hallazgos", e["otro"], **dict(muestra(e), territorio_id=e["SUR"]))
    caso = abrir(client, e)
    r = client.get(PANEL, headers=c)
    assert r.status_code == 200, r.text
    assert "Revisar puerta" not in r.text and e["SUR"] not in r.text and "punto" not in r.text
    assert r.json()["total"]["activos"] == 1 and r.json()["eventos"][0]["id"] == caso["id"]
    conceder(client, auth_admin, e, "central", "gps")
    d = client.get(PANEL, headers=c).json()
    assert d["eventos"][0]["punto"] == [1.025, 2.025]
    assert d["riesgo"] == "rojo" and d["total"]["criticos"] == 1


def test_ranking_y_guardias(client, equipo, db, auth_admin):
    e = equipo
    c = e["central"]
    post(
        client,
        ADMIN + "/permisos",
        auth_admin,
        usuario_id=e["central_id"],
        territorio_id=e["SUR"],
        capacidad="monitoreo",
        razon=RAZON,
    )
    post(client, SS + "/hallazgos", e["otro"], **dict(muestra(e), territorio_id=e["SUR"], prioridad="alta"))
    t = ahora()
    h = db.scalar(select(Hallazgo))
    h.recibido = t - timedelta(hours=1)
    db.commit()
    crear(client, e, t)
    for minutos, riesgo, demoras in [(10, "ambar", 0), (16, "ambar", 1), (25, "rojo", 1)]:
        with patch("app.ss.mando.ahora", return_value=t + timedelta(minutes=minutos)):
            d = client.get(PANEL, headers=c).json()
            assert d["riesgo"] == riesgo
            assert d["total"]["incumplimientos"] == demoras + 1
            assert d["total"]["escaladas"] == int(minutos == 25)
            if not demoras:
                assert d["ranking"][0]["nombre"] == "SUR"
            sur = client.get(PANEL, headers=c, params=dict(territorio_id=e["SUR"])).json()
            assert sur["riesgo"] == "ambar" and not sur["guardias"] and len(sur["ranking"]) == 1


def test_cortes_calendario(client, equipo, db):
    e = equipo
    t = datetime(2028, 3, 31, 14, tzinfo=UTC)
    mes = list(mando.ventanas(t))[-1]
    assert mes[2] == datetime(2028, 2, 1, 4, tzinfo=UTC) and mes[3] == mes[1]
    for marca in [t, t - timedelta(hours=11), t - timedelta(days=1), t - timedelta(days=1) + timedelta(seconds=1)]:
        with patch("app.ss.operacion.ahora", return_value=marca):
            post(client, SS + "/hallazgos", e["campo"], **dict(muestra(e), observado=marca.isoformat()))
    with patch("app.ss.mando.ahora", return_value=t):
        dia, semana, mes = client.get(PANEL, headers=e["central"]).json()["comparacion"]
        assert dia["actual"]["hallazgos"] == dia["previo"]["hallazgos"] == 1
        assert semana["actual"]["hallazgos"] == mes["actual"]["hallazgos"] == 4
        assert datetime.fromisoformat(dia["desde"]) == datetime(2028, 3, 31, 4, tzinfo=UTC)


def test_descarga_mando(client, equipo, db, auth_admin):
    e = equipo
    c = e["central"]
    abrir(client, e)
    conceder(client, auth_admin, e, "central", "gps")
    url = BASE + "/informe/"
    assert client.get(url + "pdf", headers=c).status_code == 403
    conceder(client, auth_admin, e, "central", "exportar")
    post(
        client,
        ADMIN + "/permisos",
        auth_admin,
        usuario_id=e["central_id"],
        territorio_id=e["SUR"],
        capacidad="monitoreo",
        razon=RAZON,
    )
    assert client.get(url + "xlsx", headers=c).status_code == 403

    def descargar(ext):
        r = client.get(url + ext, params={"territorio_id": e["NORTE"]}, headers=c)
        assert r.status_code == 200 and "no-store" in r.headers["cache-control"]
        return r.content

    assert descargar("pdf").startswith(b"%PDF")
    libro = load_workbook(BytesIO(descargar("xlsx")))
    assert len(libro.sheetnames) == 5 and libro["Críticos activos"].max_row == 2
    texto = str([list(h.values) for h in libro])
    assert all(k not in texto for k in ("Revisar puerta", "1.025", "SUR", "operador"))
    assert db.query(Evento).filter_by(accion="SS_MANDO_EXPORTAR").count() == 2


def test_stream_mando_y_revocacion(client, equipo, motor, auth_admin):
    e = equipo

    async def escenario():
        flujo = transmitir(
            motor, e["central"]["Authorization"].split()[1], {}, instantanea=mando.instantanea, sala=True
        )

        async def leer():
            x = await asyncio.wait_for(anext(flujo), timeout=6)
            return json.loads(x.split("data: ")[1])

        try:
            assert (await leer())["riesgo"] == "verde"
            post(client, SS + "/hallazgos", e["campo"], **muestra(e))
            assert (await leer())["riesgo"] == "rojo"
            post(client, ADMIN + "/permisos/" + e["central_permiso"] + "/revocar", auth_admin, 200, razon=RAZON)
            assert (await leer())["estado"] in (401, 403)
        finally:
            await flujo.aclose()

    asyncio.run(escenario())
