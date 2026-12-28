"""Prueba de CI para dos instancias desechables con una instalación vacía."""
import json
import os
import re
import ssl
from concurrent.futures import ThreadPoolExecutor

import httpx


def comprobar(proxy, segunda):
    pagina = proxy.get("/dept/central").raise_for_status().text
    assert "<title>SISCAP" in pagina
    script = re.search(r'src="(/assets/[^"]+\.js)"', pagina)
    assert script and "javascript" in proxy.get(script[1]).raise_for_status().headers["content-type"]

    datos = {"username": "admin", "password": os.environ["SISCAP_ADMIN_PASSWORD"]}
    token = proxy.post("/api/auth/login", data=datos).raise_for_status().json()["access_token"]
    for cliente in (proxy, segunda):
        cliente.headers["Authorization"] = "Bearer " + token
    areas = proxy.get("/api/departamentos").raise_for_status().json()
    assert {area["codigo"] for area in areas} == {"DPP", "SS", "CENTRAL"}

    with proxy.stream("GET", "/api/consolidacion/stream") as respuesta:
        respuesta.raise_for_status()
        assert "text/event-stream" in respuesta.headers["content-type"]
        lineas = respuesta.iter_lines()
        assert next(lineas) == "event: panel"
        inicial = json.loads(next(lineas).removeprefix("data: "))
        assert {area["codigo"] for area in inicial["departamentos"]} == {"DPP"}

        # La conexión sigue abierta. Una escritura en otro servidor debe actualizarla.
        alta = {"codigo": "TESTLIVE", "nombre": "Área temporal", "estado": "activo", "razon": "Ensayo SSE"}
        segunda.post("/api/departamentos", json=alta).raise_for_status()
        actualizado = next(json.loads(linea[6:]) for linea in lineas if linea.startswith("data: "))
        assert {area["codigo"] for area in actualizado["departamentos"]} == {"DPP", "TESTLIVE"}

    csv = b"cedula;nombres\n810;Primero\n811;\n812;Segundo\n"
    subida = proxy.post("/api/importacion/upload", files={"archivo": ("datos.csv", csv)})
    archivo = subida.raise_for_status().json()["archivo_id"]
    vista = segunda.get(f"/api/importacion/preview/{archivo}?tipo=PERSONAL").raise_for_status()
    assert vista.json()["total_filas"] == 3
    ruta = f"/api/importacion/procesar/{archivo}?tipo=PERSONAL"
    with ThreadPoolExecutor(2) as grupo:
        respuestas = list(grupo.map(lambda cliente: cliente.post(ruta), [segunda, proxy]))
    assert sorted(r.status_code for r in respuestas) == [200, 404]
    resultado = next(r for r in respuestas if r.status_code == 200).json()
    assert resultado["estado"] == "PARCIAL" and resultado["insertados"] == 2
    assert resultado["errores"] == 1 and resultado["detalles_error"][0]["fila"] == 3
    assert len(proxy.get("/api/importacion/historial").raise_for_status().json()) == 1


if __name__ == "__main__":
    # Mantener los destinos fijos en loopback. Nunca usar una instalación de usuarios.
    tls = ssl.create_default_context(cafile=os.environ["CURL_CA_BUNDLE"])
    with (
        httpx.Client(base_url="https://127.0.0.1:18443", verify=tls, trust_env=False, timeout=10) as proxy,
        httpx.Client(base_url="http://127.0.0.1:18049", trust_env=False, timeout=10) as segunda,
    ):
        comprobar(proxy, segunda)
