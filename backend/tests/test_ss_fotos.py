import base64
from io import BytesIO
from uuid import uuid4

from PIL import Image

from app.models.ss import Archivo, Evidencia, Hallazgo
from tests.test_ss import ADMIN, CENTRAL, RAZON, SS, abrir, muestra, post  # noqa: F401
from tests.test_ss import equipo as equipo


def imagen():
    archivo = BytesIO()
    exif = Image.Exif()
    exif[270] = "Ubicación privada"
    Image.new("RGB", (100, 60), "red").save(archivo, "JPEG", exif=exif)
    return base64.b64encode(archivo.getvalue()).decode()


def test_foto_privada(client, db, auth_admin, equipo):
    e = equipo
    datos = muestra(e)
    datos["precision_m"] = 15.5
    datos["fotos"] = [imagen(), "bm8="]
    post(client, SS + "/hallazgos", e["campo"], 422, **datos)
    assert db.query(Hallazgo).count() == db.query(Archivo).count() == 0
    datos["fotos"] = [imagen()]
    h = post(client, SS + "/hallazgos", e["campo"], **datos)
    assert post(client, SS + "/hallazgos", e["campo"], **datos) == h
    assert db.query(Evidencia).count() == 1
    url = "/hallazgos/" + h["id"]
    assert "evidencias" not in client.get(SS + url, headers=e["operador"]).json()
    assert "precision_m" not in client.get(SS + url, headers=e["operador"]).json()
    propio = client.get(SS + url, headers=e["campo"]).json()
    assert propio["precision_m"] == 15.5
    foto = propio["evidencias"][0]["id"]
    codigo = "H-" + h["id"][:8].upper()
    resultado = client.get(SS + "/bandeja", params={"buscar": codigo}, headers=e["campo"])
    assert resultado.json()["hallazgos"][0]["id"] == h["id"]
    ruta = "/evidencias/" + foto
    r = client.get(SS + ruta, headers=e["campo"])
    assert r.status_code == 200 and "no-store" in r.headers["cache-control"]
    assert not Image.open(BytesIO(r.content)).getexif()
    for perfil in ("operador", "otro", "supervisor"):
        assert client.get(SS + ruta, headers=e[perfil]).status_code == 404
    assert client.get(CENTRAL + ruta, headers=e["central"]).status_code == 404
    post(
        client,
        ADMIN + "/permisos",
        auth_admin,
        usuario_id=e["central_id"],
        territorio_id=e["NORTE"],
        capacidad="evidencias",
        razon=RAZON,
    )
    assert client.get(CENTRAL + ruta, headers=e["central"]).content == r.content
    assert client.get(SS + "/bandeja?buscar=puerta", headers=e["operador"]).json()["hallazgos"][0]["id"] == h["id"]
    assert not client.get(SS + "/bandeja?buscar=otro", headers=e["operador"]).json()["hallazgos"]


def test_foto_respuesta(client, equipo):
    e = equipo
    c = abrir(client, e)
    ruta = SS + "/casos/" + c["id"]
    for rev, (actor, datos) in enumerate(
        [
            ("operador", dict(accion="verificar")),
            ("supervisor", dict(accion="asignar", prioridad="alta", motivo=RAZON, responsable_id=e["operador_id"])),
            ("operador", dict(accion="aceptar")),
            (
                "operador",
                dict(accion="resolver", actuacion="Inspección", resultado="OK", observaciones="OK", fotos=[imagen()]),
            ),
        ],
        1,
    ):
        post(client, ruta + "/acciones", e[actor], 200, clave=str(uuid4()), revision=rev, **datos)
    detalle = client.get(ruta, headers=e["operador"]).json()
    assert detalle["respuestas"][0]["version"] == 1
    foto = detalle["respuestas"][0]["evidencias"][0]["id"]
    assert client.get(SS + "/evidencias/" + foto, headers=e["operador"]).status_code == 200
    assert client.get(SS + "/evidencias/" + foto, headers=e["campo"]).status_code == 404
    assert (
        client.get(SS + "/bandeja?asignados=true&estado=resuelto", headers=e["operador"]).json()["casos"][0]["id"]
        == c["id"]
    )
    filtro = SS + "/bandeja?responsable_id=" + str(e["operador_id"])
    assert client.get(filtro, headers=e["supervisor"]).json()["casos"][0]["id"] == c["id"]
    assert client.get(filtro + "&horas=1", headers=e["supervisor"]).json()["casos"] == []
    assert client.get(filtro, headers=e["operador"]).status_code == 403
