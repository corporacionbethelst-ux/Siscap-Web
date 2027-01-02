"""Solo se ejecuta dentro del contenedor de ensayo, por entrada estándar."""

import json
import os
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener
from uuid import uuid4

from app.db.session import SessionLocal, engine
from app.models.models import (
    Departamento,
    PermisoPersonal,
    Personal,
    PuntoControl,
    Usuario,
    Zona,
)

fase = sys.argv[1]
if (
    not __debug__
    or engine.url.host != "127.0.0.1"
    or engine.url.database not in {"ss14_ensayo", "ss14_retorno"}
):
    raise SystemExit("Destino incorrecto")
cliente = build_opener(ProxyHandler({}))
base = "http://127.0.0.1:8000"
central = "/api/central/ss"
admin = central + "/admin"
razon = "Control de aceptación SS-14"


def http(
    ruta, token=None, datos=None, estado=200, tipo="application/json", stream=False
):
    cabecera = {"Content-Type": tipo}
    if token:
        cabecera["Authorization"] = "Bearer " + token
    if isinstance(datos, dict):
        datos = json.dumps(datos).encode()
    try:
        r = cliente.open(Request(base + ruta, datos, cabecera), timeout=20)
    except HTTPError as error:
        r = error
    assert r.status == estado, (ruta, r.status, estado)
    if stream:
        return r
    with r:
        return json.load(r)


def ingresar(usuario):
    formulario = urlencode(
        {"username": usuario, "password": os.environ["CLAVE_ENSAYO"]}
    ).encode()
    return http(
        "/api/auth/login", datos=formulario, tipo="application/x-www-form-urlencoded"
    )["access_token"]


def evento(flujo):
    for linea in flujo:
        if linea.startswith(b"data: "):
            return json.loads(linea[6:])
    raise RuntimeError("Fin inesperado del flujo")


def preparar():
    with SessionLocal() as db:
        areas = {a.codigo: a.id for a in db.query(Departamento)}
        clave = db.query(Usuario).filter_by(usuario="admin").one().password
        if fase == "origen":
            zona = db.query(Zona).filter_by(nombre="MACAGUA").one()
            db.add(PuntoControl(nombre="PRINCIPAL", estatus="ACTIVO", zona_id=zona.id))
            for n in (1, 2):
                db.add(
                    Personal(
                        cedula=str(n),
                        nombres="Ensayo",
                        tipo="INTERNO",
                        estatus="ACTIVO",
                        permisos=[PermisoPersonal(puede_editar=True)],
                    )
                )
            altas = [
                ("operador14", "OPERADOR", "DPP"),
                ("lector14", "OBSERVADOR_SALA", "SS"),
            ]
        else:
            altas = [
                ("campo14", "REPORTANTE_SS", "SS"),
                ("gestor14", "GESTOR_CENTRAL", "CENTRAL"),
            ]
        usuarios = [
            Usuario(
                usuario=u,
                rol=r,
                departamento_id=areas[a],
                nombre_completo="Ensayo " + u,
                password=clave,
                estatus="ACTIVO",
            )
            for u, r, a in altas
        ]
        db.add_all(usuarios)
        db.flush()
        ids = [u.id for u in usuarios]
        db.commit()
        return ids


def probar_sala(token):
    def alta(ruta, **campos):
        return http(admin + ruta, token, dict(razon=razon, **campos), 201)["id"]

    campo, gestor = preparar()
    zona = alta("/catalogos/territorios", codigo="NORTE", nombre="Sector Norte")
    tipo = alta("/catalogos/tipos", codigo="CONTROL", nombre="Control")
    alta("/permisos", usuario_id=campo, capacidad="gestion", territorio_id=zona)
    permiso = alta(
        "/permisos", usuario_id=gestor, capacidad="monitoreo", territorio_id=zona
    )
    g, c = ingresar("gestor14"), ingresar("campo14")
    panel = central + "/mando/panel"
    http(panel, c, estado=403)
    http(panel, ingresar("operador14"), estado=403)
    with http(central + "/mando/stream", g, stream=True) as flujo:
        assert evento(flujo)["total"]["activos"] == 0
        datos = {
            "clave": str(uuid4()),
            "tipo_id": tipo,
            "territorio_id": zona,
            "prioridad": "critica",
            "ubicacion": "Sector Norte",
            "relato": "Ensayo controlado",
            "latitud": 1,
            "longitud": 2,
        }
        h = http("/api/ss/hallazgos", c, datos, 201)
        assert http("/api/ss/hallazgos", c, datos, 201) == h
        vivo = evento(flujo)
        assert vivo["total"]["activos"] == 1 and vivo["eventos"][0]["id"] == h["id"]
        assert "latitud" not in http(central + "/hallazgos/" + h["id"], g)
        http(admin + "/permisos/" + permiso + "/revocar", token, {"razon": razon})
        # Revocar incrementa version_acceso. Se invalida primero la sesión entera.
        fin = evento(flujo)
        assert fin == {"estado": 401}, fin.keys()
        http(panel, g, estado=401)
        http(panel, ingresar("gestor14"), estado=403)
    print(
        "Aviso en vivo, reintento sin duplicado, GPS restringido y revocación SSE correctos."
    )


for _ in range(90):
    try:
        if http("/health")["status"] == "healthy":
            break
    except URLError:
        time.sleep(0.5)
else:
    raise SystemExit("API sin respuesta")

if fase == "origen":
    preparar()
sesion = ingresar("admin")
if fase == "origen":
    apertura = {
        "zona": "Macagua",
        "punto_control": "PRINCIPAL",
        "grupo_trabajo": "A",
        "turno_codigo": "D",
        "supervisor_cedula": "1",
        "centralista_cedula": "2",
        "forzar_zona": False,
    }
    op = ingresar("operador14")
    sid = http("/api/sesion/apertura", op, apertura, 201)["id"]
    http(
        "/api/movimientos/materiales?sesion_id=" + str(sid),
        op,
        {"descripcion": "Equipo de ensayo", "tipo_movimiento": "ENTRADA"},
        201,
    )
    cuerpo = (
        b'--corte\r\nContent-Disposition: form-data; name="archivo"; filename="prueba.csv"\r\n'
        b"Content-Type: text/csv\r\n\r\ncedula;nombres\n810;Primero\n811;Segundo\n\r\n--corte--\r\n"
    )
    http(
        "/api/importacion/upload",
        sesion,
        cuerpo,
        tipo="multipart/form-data; boundary=corte",
    )

turnos = http("/api/sesion/activas-admin", sesion)
assert len(turnos) == 1 and turnos[0]["punto_control"] == "PRINCIPAL"
lector = ingresar("lector14")
ruta = "/api/sala-situacional/movimientos"
movimientos = http(ruta, lector)
assert "Equipo de ensayo" in json.dumps(movimientos)
archivo = os.environ.get("ARCHIVO")
if archivo:
    assert (
        http("/api/importacion/preview/" + archivo + "?tipo=PERSONAL", sesion)[
            "total_filas"
        ]
        == 2
    )
if fase == "candidata":
    probar_sala(sesion)
    assert http(ruta, lector) == movimientos
    assert http("/api/sesion/activas-admin", sesion) == turnos
else:
    http(central + "/mando/panel", sesion, estado=404)
print(f"{fase}: turno, movimiento y lectura histórica correctos.")
