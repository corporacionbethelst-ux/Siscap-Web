"""Altas y bajas desde Central y compatibilidad de los accesos existentes."""

from datetime import UTC, datetime, timedelta

import pytest

from app.models.models import Departamento, Evento, Usuario

URL = "/api/cuentas"
LOGIN = "/api/auth/login"
MOTIVO = {"razon": "Control de acceso QA"}
CLAVE = "Temporal-ejemplo-123"
NUEVA = "Personal-ejemplo-456"


def alta(db, codigo="CENTRAL"):
    return dict(
        usuario="qa_cuenta",
        nombre_completo="Ensayo",
        departamento_id=db.query(Departamento).filter_by(codigo=codigo).one().id,
        password=CLAVE,
        **MOTIVO,
    )


def entrar(c, clave=CLAVE, **extra):
    return c.post(LOGIN, data=dict(username="qa_cuenta", password=clave, **extra))


def eventos(db):
    return db.query(Evento).execution_options(identificar_usuario=True).all()


@pytest.mark.parametrize(
    ("codigo", "rol", "ruta"),
    [
        ("CENTRAL", "GESTOR_CENTRAL", "/api/consolidacion/resumen"),
        ("SS", "OBSERVADOR_SALA", "/api/sala-situacional/panorama"),
        ("DPP", "OPERADOR", "/api/personal/"),
    ],
)
def test_alta_directa_y_primera_clave(client, db, auth_admin, codigo, rol, ruta):
    payload = alta(db, codigo)
    r = client.post(URL, headers=auth_admin, json=payload)
    assert r.status_code == 201 and r.json()["rol"] == rol
    assert "password" not in r.text and CLAVE not in r.text
    uid = r.json()["id"]
    assert entrar(client).status_code == 428
    assert entrar(client, nueva_clave=CLAVE).status_code == 422
    assert entrar(client, nueva_clave="corta").status_code == 422
    r = entrar(client, nueva_clave=NUEVA)
    assert r.status_code == 200, r.text
    token = {"Authorization": "Bearer " + r.json()["access_token"]}
    assert client.get(ruta, headers=token).status_code == 200
    assert client.get(URL, headers=token).status_code == 403
    assert client.post(URL, headers=token, json=payload).status_code == 403
    assert entrar(client).status_code == 401
    assert entrar(client, NUEVA).status_code == 200
    listado = client.get(URL, params=dict(buscar="QA_", departamento_id=payload["departamento_id"]), headers=auth_admin)
    assert listado.json()["total"] == 1
    detalle = client.get(f"{URL}/{uid}", headers=auth_admin).json()
    assert detalle["areas"] == ["DPP"] and detalle["permisos"] and not detalle["temporal"]
    assert "password" not in detalle
    assert {"CREAR_USUARIO", "CAMBIAR_CLAVE"} <= {e.accion for e in eventos(db)}
    assert all(CLAVE not in e.detalle and NUEVA not in e.detalle for e in eventos(db))


def test_revocacion_estado_y_clave(client, db, auth_admin, auth_operador):
    uid = client.get("/api/auth/me", headers=auth_operador).json()["id"]
    url = f"{URL}/{uid}"

    def actualizar(campo, **datos):
        return client.put(url + "/" + campo, json={**MOTIVO, **datos}, headers=auth_admin)

    assert actualizar("nombre", nombre_completo="Nuevo").json()["nombre_completo"] == "Nuevo"
    assert actualizar("estado", estatus="INACTIVO").status_code == 200
    assert client.get(url, headers=auth_admin).json()["permisos"] == []
    assert actualizar("estado", estatus="ACTIVO").status_code == 200
    assert client.get("/api/auth/me", headers=auth_operador).status_code == 401
    from tests.conftest import token_for

    previo = token_for(client, "OPERADOR")
    assert actualizar("clave", password=CLAVE).status_code == 200
    assert client.get("/api/auth/me", headers=previo).status_code == 401
    assert client.post(LOGIN, data=dict(username="operador_test", password="oper123")).status_code == 401
    assert client.post(LOGIN, data=dict(username="operador_test", password=CLAVE)).status_code == 428
    assert {"ACTIVAR_USUARIO", "DESACTIVAR_USUARIO", "RESTABLECER_CLAVE", "EDITAR_USUARIO"} <= {
        e.accion for e in eventos(db)
    }


def test_limites_de_cuentas(client, db, auth_admin, auth_operador, apertura_payload):
    datos = alta(db)

    def crear(**extra):
        return client.post(URL, headers=auth_admin, json={**datos, **extra})

    incompleto = client.post(URL, headers=auth_admin, json={"password": CLAVE})
    assert incompleto.status_code == 422 and CLAVE not in incompleto.text
    for extra in [
        dict(rol="ADMIN"),
        dict(razon="  "),
        dict(razon=CLAVE),
        dict(password="á" * 37),
        dict(password="corta"),
    ]:
        assert crear(**extra).status_code == 422
    assert crear(departamento_id=9876).status_code == 409
    assert crear().status_code == 201
    assert crear().status_code == 409
    db.query(Usuario).execution_options(identificar_usuario=True).filter_by(usuario="qa_cuenta").update(
        dict(temporal_hasta=datetime.now(UTC) - timedelta(hours=1))
    )
    db.commit()
    assert entrar(client, nueva_clave=NUEVA).status_code == 403
    assert client.post("/api/sesion/apertura", headers=auth_operador, json=apertura_payload).status_code == 201
    for actor, codigo in [(auth_admin, 403), (auth_operador, 409)]:
        uid = client.get("/api/auth/me", headers=actor).json()["id"]
        for ruta, datos in [("estado", dict(estatus="INACTIVO")), ("clave", dict(password=CLAVE))]:
            assert client.put(f"{URL}/{uid}/{ruta}", headers=auth_admin, json={**MOTIVO, **datos}).status_code == codigo
    assert client.get("/api/auth/me", headers=auth_operador).status_code == 200
    assert client.get("/api/auth/entorno").json() == {"entorno": "test"}


def test_audita_altas_y_cambios_dpp(client, db, auth_admin):
    datos = dict(usuario="v6", password=CLAVE, nombre_completo="Ejemplo", rol="OPERADOR")
    uid = client.post("/api/admin/usuarios", headers=auth_admin, json=datos).json()["id"]
    assert client.put(f"/api/admin/usuarios/{uid}", headers=auth_admin, json={"password": NUEVA}).status_code == 200
    assert {"CREAR_USUARIO", "EDITAR_USUARIO"} <= {e.accion for e in eventos(db)}
    assert all(CLAVE not in e.detalle and NUEVA not in e.detalle for e in eventos(db))


def test_sala_sin_ambito_y_acceso_heredado(client, db, auth_admin, auth_sala):
    cuenta = client.get("/api/auth/me", headers=auth_sala).json()
    dpp = alta(db, "DPP")["departamento_id"]
    ss = cuenta["departamento_id"]
    ruta = f"/api/departamentos/{dpp}/sala/{ss}"
    assert client.put(ruta, headers=auth_admin, json=dict(autorizado=False, **MOTIVO)).status_code == 200
    detalle = client.get(f"{URL}/{cuenta['id']}", headers=auth_admin).json()
    assert detalle["permisos"] == detalle["areas"] == []
    assert client.get("/api/sala-situacional/panorama", headers=auth_sala).status_code == 403
    assert client.put(ruta, headers=auth_admin, json=dict(autorizado=True, **MOTIVO)).status_code == 200
    assert client.get("/api/sala-situacional/panorama", headers=auth_sala).status_code == 200
    uid = client.post(URL, headers=auth_admin, json=alta(db, "DPP")).json()["id"]
    assert client.put(f"/api/admin/usuarios/{uid}", headers=auth_admin, json={"password": "abc"}).status_code == 400
