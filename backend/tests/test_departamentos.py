"""Compatibilidad de DPP y Sala con la estructura departamental."""

from datetime import datetime

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.seed import seed_departamentos
from app.models.models import (
    AlcanceSala,
    Departamento,
    Evento,
    MovimientoPersonal,
    PermisoPersonal,
    Personal,
    PuntoControl,
    Sesion,
    Usuario,
    Zona,
)


def test_catalogo_inicial_idempotente(db):
    seed_departamentos(db)
    assert {d.codigo: d.estado for d in db.query(Departamento)} == {
        "DPP": "activo",
        "SS": "activo",
        "CENTRAL": "proximamente",
    }
    ids = {d.codigo: d.id for d in db.query(Departamento)}
    alcance = db.query(AlcanceSala).one()
    assert (alcance.sala_id, alcance.departamento_visible_id) == (ids["SS"], ids["DPP"])
    assert db.query(Usuario).filter_by(rol="OBSERVADOR_SALA").one().departamento_id == ids["SS"]
    assert db.query(Usuario).filter_by(rol="OPERADOR").one().departamento_id == ids["DPP"]
    db.delete(alcance)
    db.flush()
    seed_departamentos(db)
    assert db.query(AlcanceSala).count() == 0


def test_turno_conserva_identidad_y_auditoria_al_renombrar_punto(
    db, client, auth_operador, auth_admin, apertura_payload
):
    punto = db.query(PuntoControl).filter_by(nombre="PRINCIPAL").one()
    inicio = client.post("/api/sesion/apertura", headers=auth_operador, json=apertura_payload)
    assert inicio.status_code == 201
    sid = inicio.json()["id"]
    sesion = db.get(Sesion, sid)
    assert (sesion.punto_control_id, sesion.departamento_id) == (punto.id, punto.departamento_id)
    punto.nombre = "RENOMBRADO"
    db.commit()
    otro = client.post(
        "/api/sesion/apertura", headers=auth_operador, json={**apertura_payload, "punto_control": "RENOMBRADO"}
    )
    assert otro.status_code == 400
    assert "ya está en uso" in otro.json()["detail"]
    liberar = client.post("/api/sesion/liberar-punto", headers=auth_admin, json={"sesion_id": sid, "razon": "prueba"})
    assert liberar.status_code == 200
    evento = db.query(Evento).filter_by(sesion_id=sid).one()
    assert evento.actor_id == db.query(Usuario).filter_by(rol="ADMIN").one().id
    assert evento.razon == "prueba" and evento.instante is not None
    assert [e.departamento_id for e in evento.departamentos] == [punto.departamento_id]
    assert sesion.punto_control == "PRINCIPAL"


def test_areas_homonimas_no_interfieren_en_dpp_ni_sala(db, client, auth_sala, auth_operador, apertura_payload):
    otra = Departamento(codigo="TEST", nombre="Solo pruebas", tipo="operativo", estado="activo")
    db.add(otra)
    db.flush()
    punto = PuntoControl(departamento_id=otra.id, nombre="PRINCIPAL")
    db.add(punto)
    db.flush()
    db.add(
        Sesion(
            punto_control_id=punto.id,
            departamento_id=otra.id,
            punto_control=punto.nombre,
            hora_inicio=datetime.now(),
            estado="ACTIVA",
        )
    )
    db.commit()
    r = client.post("/api/sesion/apertura", headers=auth_operador, json=apertura_payload)
    assert r.status_code == 201, r.text
    sala = client.get("/api/sala-situacional/panorama", headers=auth_sala).json()
    assert sala["total_puntos"] == 2
    assert [s["id"] for s in sala["sesiones_activas"]] == [r.json()["id"]]
    assert len(db.execute(select(Sesion.__table__.c.id)).all()) == 2


def test_identidad_global_solo_visible_con_permiso(db, client, auth_sala, auth_operador):
    persona = Personal(cedula="79000", nombres="Ejemplo")
    db.add(persona)
    db.commit()
    buscar = "/api/personal/buscar/79000"
    assert client.get(buscar, headers=auth_operador).status_code == 404
    sala = "/api/sala-situacional/personal?busqueda=79000"
    assert client.get(sala, headers=auth_sala).json() == []
    db.add(PermisoPersonal(identidad_id=persona.id, puede_editar=False))
    db.commit()
    assert client.get(buscar, headers=auth_operador).json()["id"] == persona.id
    assert [p["cedula"] for p in client.get(sala, headers=auth_sala).json()] == ["79000"]


def test_claves_compuestas_rechazan_mezclas(db, client, auth_operador, apertura_payload):
    dpp = db.query(Departamento).filter_by(codigo="DPP").one()
    otro = db.query(Departamento).filter_by(codigo="CENTRAL").one()
    punto = db.query(PuntoControl).filter_by(nombre="PRINCIPAL").one()
    zona = db.query(Zona).one()
    sid = client.post("/api/sesion/apertura", headers=auth_operador, json=apertura_payload).json()["id"]
    assert dpp.id != otro.id
    for registro in (
        PuntoControl(nombre="MEZCLA", zona_id=zona.id, departamento_id=otro.id),
        Sesion(punto_control_id=punto.id, departamento_id=otro.id, hora_inicio=datetime.now(), estado="CERRADA"),
        MovimientoPersonal(
            sesion_id=sid,
            departamento_id=otro.id,
            fecha=datetime.now().date(),
            hora="12:00:00",
            cedula="100",
            tipo_movimiento="ENTRADA",
        ),
    ):
        with pytest.raises(IntegrityError), db.begin_nested():
            db.add(registro)
            db.flush()


def test_retirar_alcance_sala_bloquea_proyeccion(db, client, auth_sala, auth_admin):
    db.delete(db.query(AlcanceSala).one())
    db.commit()
    assert client.get("/api/sala-situacional/panorama", headers=auth_sala).status_code == 403
    assert client.get("/api/consulta/personal", headers=auth_sala).status_code == 403
    assert client.get("/api/sala-situacional/panorama", headers=auth_admin).status_code == 200
