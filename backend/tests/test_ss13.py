"""Controles de preparación en bases desechables."""

import asyncio
from datetime import timedelta
from unittest.mock import MagicMock

import pytest
from sqlalchemy import select

from app.models.models import Usuario
from app.models.ss import Aviso
from app.ss import avisos
from app.ss.permisos import ahora
from app.ss.privacidad import PrivacidadSala
from tests.test_ss import ADMIN, CENTRAL, SS, muestra, post
from tests.test_ss import equipo as equipo


@pytest.mark.parametrize("estado", ["temporal", "inactivo"])
def test_cobertura_efectiva(client, db, equipo, auth_admin, estado):
    uid = equipo["central_id"]
    usuario = db.scalar(select(Usuario).where(Usuario.id == uid).execution_options(identificar_usuario=True))
    if estado == "temporal":
        usuario.temporal_hasta = ahora() + timedelta(hours=1)
    else:
        usuario.estatus = "INACTIVO"
    db.commit()
    r = client.get(ADMIN + "/configuracion", headers=auth_admin)
    assert r.headers["cache-control"] == "private, no-store"
    assert set(r.json()["sin_cobertura"]) == {equipo["NORTE"], equipo["SUR"]}
    assert any(p["usuario_id"] == uid for p in r.json()["permisos"])
    post(client, SS + "/hallazgos", equipo["campo"], **muestra(equipo))
    assert set(db.scalars(select(Aviso.destinatario_id))) == {equipo["supervisor_id"]}
    denegada = client.get(CENTRAL + "/mando/panel", headers=equipo["central"])
    assert denegada.status_code in {401, 403}
    assert "no-store" in denegada.headers["cache-control"]


def test_alertas_independientes(monkeypatch):
    sesiones = MagicMock(side_effect=[MagicMock(), MagicMock()])
    casos = MagicMock()
    monkeypatch.setattr(avisos, "SessionLocal", sesiones)
    monkeypatch.setattr(avisos.plazo_guardia, "revisar", MagicMock(side_effect=RuntimeError))
    monkeypatch.setattr(avisos, "procesar", casos)
    avisos.revisar()
    assert sesiones.call_count == 2
    casos.assert_called_once()


def test_consulta_webhook_no_se_registra():
    consulta = b"hub.verify_token=prueba"
    original = dict(type="http", path=SS + "/whatsapp/webhook", query_string=consulta)

    async def receptor(scope, receive, send):
        assert scope["query_string"] == consulta
        assert original["query_string"] == b""

    asyncio.run(PrivacidadSala(receptor)(original, None, None))
