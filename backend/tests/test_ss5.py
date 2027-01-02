import hmac
import json
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.models.ss import Acceso, Salida, Suscripcion
from app.ss import canales, envios
from app.ss.permisos import ahora
from tests.test_ss import CENTRAL, SS, muestra, post
from tests.test_ss import equipo as equipo
from tests.test_ss4 import conceder

C = CENTRAL + "/comunicaciones"
S = SS + "/comunicaciones"
M = {"razon": "Prueba de sala"}


@pytest.fixture
def sim(monkeypatch, equipo, client, auth_admin):
    monkeypatch.setattr(get_settings(), "SS5_MODO", "simulado")
    monkeypatch.setattr(canales, "graph", MagicMock(side_effect=AssertionError))
    monkeypatch.setattr(canales.smtplib, "SMTP_SSL", MagicMock(side_effect=AssertionError))
    for quien in ("central", "supervisor"):
        conceder(client, auth_admin, equipo, quien, "comunicar")
    yield equipo
    canales.graph.assert_not_called()
    canales.smtplib.SMTP_SSL.assert_not_called()


def opcion(e, **ajustes):
    return (
        dict(territorio_id=e["NORTE"], canal="correo", avisos="urgentes", frecuencia="nunca", consentimiento=True, **M)
        | ajustes
    )


def test_limites(client, sim, db):
    e = sim
    c = e["central"]
    post(client, S, e["operador"], 403, **opcion(e))
    post(client, C, c, 404, **opcion(e, territorio_id=e["SUR"]))
    post(client, C, c, 403, **opcion(e, frecuencia="diario"))
    post(client, C, c, 422, **opcion(e, destino="a@example.invalid"))
    post(client, C, c, 422, **opcion(e, consentimiento=False))
    post(client, SS + "/hallazgos", e["campo"], **muestra(e))
    post(client, C, c, **opcion(e))
    post(client, C, c, 409, **opcion(e))
    post(client, S, e["supervisor"], **opcion(e, canal="whatsapp", avisos="todos"))
    post(client, SS + "/hallazgos", e["campo"], **(muestra(e) | {"prioridad": "media"}))
    post(client, SS + "/hallazgos", e["campo"], **muestra(e))
    for _ in range(2):
        envios.preparar(db, ahora())
    for _ in range(3):
        assert envios.despachar(db, ahora())
    assert not envios.despachar(db, ahora())
    central = client.get(C, headers=c)
    assert len(central.json()["envios"]) == 3
    assert "Revisar puerta" not in central.text and "ensayo" not in central.text
    sala = client.get(S, headers=e["supervisor"]).json()
    assert len(sala["envios"]) == 2
    assert all(s["estado"] == "simulado" for s in central.json()["envios"])


@pytest.mark.parametrize("canal,formato", [("whatsapp", "pdf"), ("correo", "xlsx")])
def test_periodos(client, sim, db, auth_admin, canal, formato):
    e = sim
    c = e["central"]
    conceder(client, auth_admin, e, "central", "exportar")
    pid = post(client, C, c, **opcion(e, canal=canal, formato=formato, frecuencia="diario"))["id"]
    p = db.scalar(select(Suscripcion))
    t = datetime(2026, 1, 5, 11, tzinfo=UTC)
    p.frecuencia = "semanal"
    assert envios.agenda(p, t) == (t, "2025-12-29", "2026-01-04")
    assert envios.agenda(p, t - timedelta(seconds=1))[2] == "2025-12-28"
    p.frecuencia = "diario"
    t = (ahora() + timedelta(days=2)).replace(hour=11, minute=0, second=0, microsecond=0)
    p.creada = t - timedelta(minutes=2)
    db.commit()
    envios.preparar(db, t - timedelta(minutes=1))
    assert not db.scalar(select(Salida))
    for _ in range(2):
        envios.preparar(db, t)
    s = db.scalars(select(Salida)).one()
    assert s.desde == s.hasta == str(t.date() - timedelta(days=1))
    assert envios.despachar(db, t)
    assert s.estado == "simulado" and s.registro[-1]["bytes_adjunto"] > 500
    post(client, C + "/" + pid + "/simular", c, 200, **M)
    post(client, C + "/" + pid + "/baja", c, 200, **M)
    assert not envios.despachar(db, ahora())
    assert db.scalar(select(Salida).where(Salida.estado == "cancelado"))


def test_revocar(client, sim, db):
    e = sim
    post(client, C, e["central"], **opcion(e))
    post(client, SS + "/hallazgos", e["campo"], **muestra(e))
    envios.preparar(db, ahora())
    db.scalar(
        select(Acceso).where(Acceso.capacidad == "comunicar", Acceso.usuario_id == e["central_id"])
    ).revocado = ahora()
    db.commit()
    envios.despachar(db, ahora())
    assert db.scalar(select(Salida)).estado == "cancelado"
    assert not client.get(C, headers=e["central"]).json()["envios"]


def test_reintentos(client, sim, db, monkeypatch):
    e = sim
    post(client, C, e["central"], **opcion(e))
    post(client, SS + "/hallazgos", e["campo"], **muestra(e))
    t = ahora()
    envios.preparar(db, t)
    monkeypatch.setattr(canales, "enviar", lambda *_: ("reintento", None))
    for minutos in (0, 1, 6):
        turno = t + timedelta(minutes=minutos)
        assert envios.despachar(db, turno)
        assert not envios.despachar(db, turno)
    s = db.scalar(select(Salida))
    assert s.estado == "fallido" and len(s.registro) == 6
    s.estado = "procesando"
    db.commit()
    envios.preparar(db, t + timedelta(days=1))
    assert s.estado == "incierto"
    post(client, C + "/" + str(s.id) + "/conciliar", e["central"], 200, resultado="aceptado", **M)
    assert s.estado == "aceptado" and s.registro[-1]["manual"]


def test_adaptadores_y_acuse(client, equipo, auth_admin, db, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "SS5_MODO", "real")
    assert canales.modo() == "apagado"
    monkeypatch.setattr(s, "ENVIRONMENT", "production")
    e = equipo
    for k, v in dict(
        META_VERSION="v23.0",
        META_TELEFONO_ID="123",
        META_TOKEN="ficticio",
        META_AVISO="ss_aviso",
        META_INFORME="ss_pdf",
        META_IDIOMA="es",
        META_SECRET="prueba",
        META_VERIFICACION="clave",
        SMTP_FROM="ss@example.invalid",
        SMTP_USER="test",
        SMTP_PASSWORD="test",
        SMTP_HOST="example.invalid",
        DESTINOS=json.dumps({str(e["central_id"]): {"whatsapp": "12025550123", "correo": "test@example.invalid"}}),
    ).items():
        monkeypatch.setenv("SS5_" + k, v)
    graph = MagicMock(return_value=(200, b'{"messages":[{"id":"wamid.1"}]}'))
    smtp = MagicMock()
    monkeypatch.setattr(canales, "graph", graph)
    monkeypatch.setattr(canales.smtplib, "SMTP_SSL", smtp)
    conceder(client, auth_admin, e, "central", "comunicar")
    for canal in ("correo", "whatsapp"):
        post(client, C, e["central"], **opcion(e, canal=canal))
    post(client, SS + "/hallazgos", e["campo"], **muestra(e))
    envios.preparar(db, ahora())
    for _ in range(2):
        assert envios.despachar(db, ahora())
    smtp.return_value.send_message.assert_called_once()
    assert json.loads(graph.call_args.args[1])["template"]["name"] == "ss_aviso"
    ruta = SS + "/whatsapp/webhook"
    assert client.post(ruta, content=b"{}").status_code == 403
    for estado in ("delivered", "read", "sent", "failed"):
        valor = dict(metadata={"phone_number_id": "123"}, statuses=[dict(id="wamid.1", status=estado)])
        cuerpo = json.dumps(dict(entry=[dict(changes=[dict(value=valor, field="messages")])])).encode()
        firma = "sha256=" + hmac.digest(b"prueba", cuerpo, "sha256").hex()
        assert client.post(ruta, content=cuerpo, headers={"X-Hub-Signature-256": firma}).status_code == 200
    fila = db.scalar(select(Salida).where(Salida.canal == "whatsapp"))
    assert fila.estado == "leido"
    graph.side_effect = [(200, b'{"id":"media"}'), TimeoutError()]
    assert canales.enviar(fila, "12025550123", ("ss.pdf", b"test")) == ("incierto", None)


def test_cambio_de_contacto(client, sim, db, monkeypatch):
    post(client, C, sim["central"], **opcion(sim))
    post(client, SS + "/hallazgos", sim["campo"], **muestra(sim))
    envios.preparar(db, ahora())
    monkeypatch.setattr(canales, "destino", lambda *_: "otro@example.invalid")
    envios.preparar(db, ahora())
    assert db.scalar(select(Suscripcion)).baja
    assert db.scalar(select(Salida)).estado == "cancelado"
    assert not envios.despachar(db, ahora())


def test_dos_trabajadores(client, sim, db, motor):
    if motor.dialect.name != "postgresql":
        pytest.skip("Requiere SKIP LOCKED")
    from app.db.session import SessionLocal

    post(client, C, sim["central"], **opcion(sim))
    post(client, SS + "/hallazgos", sim["campo"], **muestra(sim))
    envios.preparar(db, ahora())
    with SessionLocal(bind=motor) as otro:
        assert db.scalar(select(Salida).with_for_update())
        assert not envios.despachar(otro, ahora())
        db.rollback()
        assert envios.despachar(otro, ahora())
    assert not envios.despachar(db, ahora())
