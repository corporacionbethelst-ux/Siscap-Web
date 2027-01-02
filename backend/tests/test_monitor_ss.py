from datetime import timedelta
from uuid import uuid4

from app.models.ss import Ciclo, Hallazgo
from app.ss.permisos import ahora, utc
from tests.test_ss import CENTRAL, SS, abrir, muestra, post
from tests.test_ss import equipo as equipo


def test_panel_grupos_y_alcance(client, db, equipo, auth_admin):
    e = equipo

    def panel(**f):
        r = client.get(CENTRAL + "/panel", headers=e["central"], params=f)
        assert r.status_code == 200, r.text
        return r.json()

    caso = abrir(client, e)
    h = post(client, SS + "/hallazgos", e["campo"], **muestra(e))
    post(client, SS + "/hallazgos", e["otro"], **dict(muestra(e), territorio_id=e["SUR"]))
    post(client, SS + "/hallazgos", e["campo"], **dict(muestra(e), prioridad="baja"))
    db.query(Hallazgo).filter_by(estado="pendiente", prioridad="critica").update(
        {"recibido": ahora() - timedelta(minutes=12)}
    )
    db.commit()
    datos = panel(limite=1)
    assert datos["hay_mas"] and datos["hallazgos"][0]["id"] == h["id"]
    assert datos["totales"]["pendientes"] == 2 and datos["totales"]["criticos"] == 2
    assert datos["totales"]["criticos_vencidos"] == 1
    assert datos["rendimiento"]["mediana_s"] is None
    assert [x["id"] for x in datos["alcance"]["territorios"]] == [e["NORTE"]]
    assert not datos["alcance"]["territorios"][0]["escalar"]
    assert "Revisar puerta" not in str(datos)
    for grupo in ["sin_asignar", "abiertos", "reportado"]:
        d = panel(grupo=grupo)
        assert not d["hallazgos"] and d["casos"][0]["id"] == caso["id"]
        assert datos["totales"] == d["totales"]
    for grupo in ["vencidos", "criticos_vencidos"]:
        d = panel(grupo=grupo)
        assert not d["casos"] and len(d["hallazgos"]) == 1
    assert panel(grupo="pendientes", prioridad="baja")["totales"]["pendientes"] == 1
    assert not panel(tipo_id=str(uuid4()))["casos"]
    assert not panel(grupo="cerrados")["casos"]
    assert client.get(CENTRAL + "/panel?territorio_id=" + e["SUR"], headers=e["central"]).status_code == 404
    assert client.get(CENTRAL + "/panel?grupo=invalido", headers=e["central"]).status_code == 422
    assert client.get(CENTRAL + "/panel", headers=auth_admin).status_code == 403


def test_indicadores_no_dependen_de_la_pagina(client, db, equipo):
    e = equipo
    abrir(client, e)
    abrir(client, e)
    for ciclo, minutos in zip(db.query(Ciclo).all(), (2, 8), strict=True):
        ciclo.inicio = ahora() - timedelta(minutes=10)
        ciclo.primera_atencion = utc(ciclo.inicio) + timedelta(minutes=minutos)
    db.commit()
    for pagina in [0, 1]:
        panel = client.get(CENTRAL + "/panel", headers=e["central"], params={"offset": pagina, "limite": 1}).json()
        assert panel["rendimiento"] == dict(atenciones=2, mediana_s=300, p90_s=444, reaperturas=0)
