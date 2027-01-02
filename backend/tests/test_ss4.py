from datetime import timedelta
from io import BytesIO
from uuid import uuid4

from openpyxl import load_workbook

from app.models.ss import Ciclo, Hallazgo, Tipo
from app.ss import avisos
from app.ss.analisis import dia
from app.ss.permisos import ahora
from tests.test_ss import ADMIN, CENTRAL, SS, abrir, muestra, post
from tests.test_ss import equipo as equipo


def conceder(client, admin, e, quien, capacidad):
    post(
        client,
        ADMIN + "/permisos",
        admin,
        usuario_id=e[quien + "_id"],
        territorio_id=e["NORTE"],
        capacidad=capacidad,
        razon="Ensayo SS4",
    )


def atender(client, e, c):
    for i, (quien, accion, campos) in enumerate(
        [
            ("operador", "verificar", {}),
            ("supervisor", "asignar", dict(prioridad="alta", responsable_id=e["operador_id"], motivo="Revisión")),
            ("operador", "aceptar", {}),
        ],
        1,
    ):
        post(
            client,
            SS + "/casos/" + c["id"] + "/acciones",
            e[quien],
            200,
            clave=str(uuid4()),
            revision=i,
            accion=accion,
            **campos,
        )


def test_versiones(client, auth_admin, equipo):
    e = equipo
    url = SS + "/formatos/" + e["NORTE"] + "/" + e["FALLA"]
    sup = e["supervisor"]
    anterior = client.get(url, headers=sup).json()
    campos = [
        dict(etiqueta="Voltaje", tipo="numero", requerido=True, minimo=1, maximo=220),
        dict(etiqueta="Zona", tipo="lista", requerido=True, opciones=["A", "B"]),
    ]
    datos = dict(anterior=anterior["id"], motivo="Revisión", campos=campos)
    post(client, url, sup, 403, **datos)
    conceder(client, auth_admin, e, "supervisor", "publicar")
    post(client, url, e["operador"], 403, **datos)
    post(client, url.replace(e["NORTE"], e["SUR"]), sup, 404, **datos)
    nuevo = post(client, url, sup, 200, **datos)
    post(client, url, sup, 409, **datos)
    c = abrir(client, e)
    atender(client, e, c)
    ruta = SS + "/casos/" + c["id"]
    assert client.get(ruta, headers=e["operador"]).json()["formato"]["id"] == nuevo["id"]
    sol = dict(
        accion="resolver",
        actuacion="Revisado",
        resultado="Bien",
        observaciones="Prueba",
        clave=str(uuid4()),
        revision=4,
    )
    post(client, ruta + "/acciones", e["operador"], 409, **sol)
    sol["version_id"] = nuevo["id"]
    for f in [
        {},
        {"0": "nan", "1": "A"},
        {"0": "500", "1": "A"},
        {"0": "90", "1": "Z"},
        {"0": "12", "1": "A", "2": "otro"},
    ]:
        post(client, ruta + "/acciones", e["operador"], 422, adicionales=f, **sol)
    post(client, ruta + "/acciones", e["operador"], 200, adicionales={"0": "110", "1": "B"}, **sol)
    post(client, url, sup, 200, **dict(datos, anterior=nuevo["id"], campos=[]))
    historica = client.get(CENTRAL + "/casos/" + c["id"], headers=e["central"]).json()["respuestas"][0]
    assert historica["version"] == 2 and historica["campos"][0]["etiqueta"] == "Voltaje"
    assert historica["contenido"]["extra_0"] == "110"


def test_informes(client, auth_admin, equipo, db):
    e = equipo
    f = dict(desde=dia(ahora()), hasta=dia(ahora()))
    c = abrir(client, e)
    atender(client, e, c)
    ruta = SS + "/casos/" + c["id"] + "/acciones"
    post(
        client,
        ruta,
        e["operador"],
        200,
        accion="resolver",
        revision=4,
        clave=str(uuid4()),
        actuacion="Prueba",
        resultado="Bien",
        observaciones="Listo",
    )
    post(client, ruta, e["supervisor"], 200, accion="cerrar", revision=5, clave=str(uuid4()), motivo="Prueba")
    abrir(client, e)
    post(client, SS + "/hallazgos", e["otro"], **dict(muestra(e), territorio_id=e["SUR"]))
    db.query(Tipo).update({"nombre": "=SUM(1,1)"})
    db.commit()

    def ver(path, **extra):
        return client.get(CENTRAL + path, headers=e["central"], params=dict(f, **extra))

    assert ver("/analisis", territorio_id=e["SUR"]).status_code == 404
    assert ver("/analisis", desde="2020-01-01").status_code == 422
    assert client.get(SS + "/analisis", headers=e["operador"], params=f).status_code == 403
    datos = ver("/analisis").json()
    assert datos["total"]["casos"] == 2 and datos["total"]["tasa"] == 50 and datos["total"]["reincidentes"] == 1
    assert datos["total"]["hallazgos"] == 2 and not datos["mapa"]
    assert ver("/analisis", responsable_id=e["operador_id"]).json()["total"]["casos"] == 1
    assert ver("/informe/pdf").status_code == 403
    for cap in ("exportar", "gps"):
        conceder(client, auth_admin, e, "central", cap)
    punto = ver("/analisis").json()["mapa"][0]
    assert punto["n"] == 2 and punto["lat"] != 1
    assert ver("/informe/pdf").content.startswith(b"%PDF")
    xlsx = load_workbook(BytesIO(ver("/informe/xlsx").content))
    assert xlsx["Tipos"]["A2"].data_type == "s" and xlsx["Casos"].max_row == 3


def test_vencimiento(client, db, equipo):
    e = equipo
    c = abrir(client, e)
    post(client, SS + "/hallazgos", e["campo"], **muestra(e))
    pasado = ahora() - timedelta(hours=4)
    db.query(Hallazgo).update({"recibido": pasado})
    db.query(Ciclo).update({"limite_atencion": pasado, "limite_resolucion": pasado})
    db.commit()
    assert avisos.procesar(db) == 6
    assert not avisos.procesar(db)
    lista = client.get(CENTRAL + "/avisos", headers=e["central"]).json()
    vencidos = [i for i in lista["items"] if i["accion"].startswith("venc_")]
    assert len(vencidos) == 3
    ruta = "/avisos/" + vencidos[0]["id"] + "/leer"
    post(client, SS + ruta, e["supervisor"], 404)
    post(client, CENTRAL + ruta, e["central"], 200)
    assert client.get(CENTRAL + "/avisos", headers=e["central"]).json()["pendientes"] == lista["pendientes"] - 1
    assert client.get(SS + "/casos/" + c["id"], headers=e["operador"]).json()["revision"] == 1
