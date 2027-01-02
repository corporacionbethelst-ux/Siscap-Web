"""Controles del lector de archivos. Solo se crean datos ficticios."""

import io
import json
import tarfile
import tempfile
import unittest
from pathlib import Path

from adjuntos import verificar


def juego(nombres, esperados=None, enlace=False):
    datos = io.BytesIO()
    datos.write(json.dumps(esperados or {}).encode() + b"\n")
    with tarfile.open(mode="w:gz", fileobj=datos) as tar:
        for nombre in [
            "uploads",
            "uploads/pending",
            "uploads/processed",
            "uploads/failed",
        ]:
            carpeta = tarfile.TarInfo(nombre)
            carpeta.type = tarfile.DIRTYPE
            tar.addfile(carpeta)
        for nombre in nombres:
            archivo = tarfile.TarInfo(nombre)
            if enlace:
                archivo.type = tarfile.SYMTYPE
                archivo.linkname = "otro"
            else:
                archivo.size = 3
            tar.addfile(archivo, io.BytesIO(b"uno"))
    datos.seek(0)
    return datos


class Control(unittest.TestCase):
    def revisar(self, *args, **kwargs):
        with tempfile.TemporaryDirectory() as carpeta:
            resultado = verificar(juego(*args, **kwargs), Path(carpeta))
            self.assertFalse(list(Path(carpeta).iterdir()))
            return resultado

    def test_archivo_recuperado(self):
        self.assertEqual(
            self.revisar(["uploads/processed/1.csv"], {"processed/1.csv": 0}), (1, 0)
        )

    def test_informa_pendientes(self):
        self.assertEqual(
            self.revisar(["uploads/pending/2.csv"], {"pending/2.csv": 0}), (1, 1)
        )

    def test_sin_registro(self):
        with self.assertRaises(ValueError):
            self.revisar(["uploads/pending/2.csv"])

    def test_incompleto(self):
        with self.assertRaises(ValueError):
            self.revisar([], {"processed/1.csv": 0})

    def test_tamano(self):
        with self.assertRaises(ValueError):
            self.revisar(["uploads/failed/3.csv"], {"failed/3.csv": 8})

    def test_duplicado(self):
        with self.assertRaises(ValueError):
            self.revisar(["uploads/failed/3.csv"] * 2)

    def test_enlace(self):
        with self.assertRaises(ValueError):
            self.revisar(["uploads/processed/1.csv"], enlace=True)

    def test_ubicacion(self):
        for ruta in [
            "uploads/../fuera",
            "/uploads/processed/1",
            "uploads/processed/../1",
            "uploads/otra/1",
        ]:
            with self.subTest(ruta=ruta), self.assertRaises(ValueError):
                self.revisar([ruta])
