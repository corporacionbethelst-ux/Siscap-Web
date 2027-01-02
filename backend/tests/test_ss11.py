from datetime import UTC, datetime, timedelta
from io import BytesIO
from unittest.mock import patch
from uuid import uuid4

from openpyxl import load_workbook
from sqlalchemy import select

from app.models.ss import HitoGuardia, Salida, Suscripcion
from app.ss import envios, plazo_guardia
from app.ss.permisos import ahora
from tests.test_ss import CENTRAL, post
from tests.test_ss import equipo as equipo
from tests.test_ss4 import conceder
from tests.test_ss5 import C as COM
from tests.test_ss5 import S as SALA
from tests.test_ss5 import opcion
from tests.test_ss5 import sim as sim
from tests.test_ss9 import C, S, previa, supervisor
from tests.test_ss9 import limpiar_partes as limpiar_partes
from tests.test_ss10 import T, crear


def clave():
    return str(uuid4())


def test_reglas_y_niveles(client, db, equipo, auth_admin):
    e = equipo
    datos = dict(territorio_id=e["NORTE"], minutos=7, adicional=2, revision=0, clave=clave(), razon="Prueba sector")
    ruta = C + "/regla"
    c = e["central"]
    post(client, ruta, c, 403, **datos)
    conceder(client, auth_admin, e, "central", "escalar")
    post(client, ruta, c, 422, **dict(datos, minutos=5))
    post(client, ruta, c, 404, **dict(datos, territorio_id=e["SUR"]))
    a = post(client, ruta, c, 200, **datos)
    assert post(client, ruta, c, 200, **datos) == a
    post(client, ruta, c, 409, **dict(datos, clave=clave()))
    rid = crear(client, e, T)
    post(client, ruta, c, 200, **dict(datos, minutos=100, revision=a["revision"], clave=clave()))
    assert client.get(ruta, headers=c, params=dict(territorio_id=e["NORTE"])).json()["minutos"] == 100
    for minuto, niveles in ((7, 0), (8, 1), (9, 2), (18, 2)):
        t = T + timedelta(minutes=minuto)
        plazo_guardia.revisar(db, t)
        assert db.query(HitoGuardia).count() == niveles
        with patch("app.ss.plazo_guardia.ahora", return_value=t):
            panel = client.get(CENTRAL + "/panel", headers=c).json()
            assert panel["guardias_central"] == int(niveles == 2)
            assert panel["alertas_relevos"]["demora"] == int(niveles > 0)
    d = client.get(C + "/" + rid, headers=c).json()
    assert d["tiempo"]["minutos"] == 7
    assert [h["etapa"] for h in d["hitos"]] == ["supervision", "central"]


def test_correccion_y_separacion(client, db, equipo, auth_admin):
    e = equipo
    otro = supervisor(client, db, e, auth_admin, "entrante")
    rid = crear(client, e, T)
    ruta = S + "/" + rid
    c = e["central"]
    v = C + "/" + rid + "/verificar"
    datos = dict(clave=clave(), version=previa(client, e)["version"])
    texto = dict(texto="Verifiqué el procedimiento de guardia", clave=clave())
    post(client, ruta + "/accion", otro, 409, **texto)
    with patch("app.ss.relevos.ahora", return_value=T + timedelta(minutes=16)):
        post(client, ruta + "/recibir", otro, 422, **datos, nota="        ")
        assert not db.scalar(select(HitoGuardia))
        post(client, ruta + "/recibir", otro, 200, **datos, nota="Falla del transporte")
    post(client, v, c, 403, **texto)
    conceder(client, auth_admin, e, "central", "escalar")
    post(client, v, c, 409, **texto)
    post(client, ruta + "/accion", e["operador"], 403, **texto)
    post(client, ruta + "/accion", otro, 200, **texto)
    post(client, ruta + "/accion", otro, 409, **dict(texto, clave=clave()))
    post(client, v, c, 200, **texto)
    post(client, v, c, 200, **texto)
    assert [h["etapa"] for h in client.get(ruta, headers=otro).json()["hitos"]] == [
        "supervision",
        "accion",
        "verificacion",
    ]


def test_mensual(client, db, equipo, auth_admin):
    e = equipo
    otro = supervisor(client, db, e, auth_admin, "entrante")
    for i, m in enumerate([16, 25, 12, 18]):
        crear(client, e, T + timedelta(days=i), otro, m)
    crear(client, e, T + timedelta(days=31), otro, 20)
    mes = dict(mes="2026-05-01")
    ruta = C + "/mensual"
    c = e["central"]
    assert client.get(ruta, headers=c, params=mes | dict(formato="pdf")).status_code == 403
    assert client.get(ruta, headers=c, params=dict(mes="2026-05-02")).status_code == 422
    assert client.get(ruta, headers=c, params=mes | dict(territorio_id=e["SUR"])).status_code == 404
    d = client.get(ruta, headers=c, params=mes).json()
    assert d["total"]["cumplimiento"] == 25 and d["total"]["escalados"] == 1
    assert d["reincidencias"] == 2 and d["items"] == []
    conceder(client, auth_admin, e, "central", "exportar")
    for ext in ("pdf", "xlsx"):
        res = client.get(ruta, headers=c, params=mes | dict(formato=ext))
        assert res.status_code == 200 and "no-store" in res.headers["cache-control"]
        if ext == "pdf":
            assert res.content.startswith(b"%PDF")
        else:
            libro = load_workbook(BytesIO(res.content))
            assert "Detalle de relevos" not in libro.sheetnames
            assert list(libro["Seguimiento de demoras"].values)[1] == ("Total", 1, 3, 2, 3, 0, 0)


def test_cola_y_cancelacion(client, db, sim, auth_admin):
    e = sim
    otro = supervisor(client, db, e, auth_admin, "entrante")
    for ruta, u, medio in ((COM, "central", "whatsapp"), (SALA, "supervisor", "correo")):
        post(client, ruta, e[u], **opcion(e, canal=medio, guardias=True, avisos="ninguno"))
    post(client, COM, e["central"], **opcion(e))
    t = ahora()
    rid = crear(client, e, t)
    for mins, n in ((14, 0), (16, 1), (25, 2), (28, 2)):
        fecha = t + timedelta(minutes=mins)
        plazo_guardia.revisar(db, fecha)
        envios.preparar(db, fecha)
        assert db.query(Salida).count() == n
        if mins == 16:
            assert envios.despachar(db, fecha)
    with patch("app.ss.relevos.ahora", return_value=t + timedelta(minutes=30)):
        post(
            client,
            S + "/" + rid + "/recibir",
            otro,
            200,
            clave=clave(),
            version=previa(client, e)["version"],
            nota="Prueba de la demora",
        )
    assert envios.despachar(db, t + timedelta(minutes=32))
    assert {s.canal: s.estado for s in db.scalars(select(Salida))} == {"correo": "simulado", "whatsapp": "cancelado"}


def test_agenda_mensual(client, db, sim, auth_admin):
    e = sim
    pref = opcion(e, frecuencia="mensual", avisos="ninguno", canal="whatsapp")
    post(client, COM, e["central"], 403, **pref)
    conceder(client, auth_admin, e, "central", "exportar")
    post(client, COM, e["central"], **pref)
    p = db.scalar(select(Suscripcion))
    t = datetime(2028, 3, 1, 11, tzinfo=UTC)
    assert envios.agenda(p, t) == (t, "2028-02-01", "2028-02-29")
    assert envios.agenda(p, t - timedelta(seconds=1))[1:] == ("2028-01-01", "2028-01-31")
    assert envios.agenda(p, datetime(2028, 1, 4, 11, tzinfo=UTC))[1:] == ("2027-12-01", "2027-12-31")
    envios.preparar(db, t)
    envios.preparar(db, t)
    assert envios.despachar(db, t)
    s = db.scalars(select(Salida)).one()
    assert s.estado == "simulado" and s.registro[-1]["bytes_adjunto"] > 500
