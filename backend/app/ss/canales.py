"""Adaptadores de salida SS. Los datos del destinatario sólo existen en configuración y en tránsito."""

import hmac
import json
import os
import re
import smtplib
import ssl
from email.message import EmailMessage
from http.client import HTTPSConnection
from uuid import uuid4

from app.core.config import get_settings


def modo():
    s = get_settings()
    if s.SS5_MODO == "real" and s.ENVIRONMENT != "production":
        return "apagado"
    return s.SS5_MODO


def config(nombre):
    return os.environ.get("SS5_" + nombre, "")


def huella(valor):
    return hmac.digest(get_settings().SECRET_KEY.encode(), valor.encode(), "sha256").hex()


def destino(uid, canal):
    if modo() == "simulado":
        return f"ensayo{uid}@example.invalid" if canal == "correo" else "00000000000"
    if modo() != "real":
        return ""
    try:
        valor = json.loads(config("DESTINOS"))[str(uid)][canal]
        if canal == "correo":
            patron = r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}"
            if (
                all(config(k) for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD"))
                and re.fullmatch(patron, config("SMTP_FROM"), re.ASCII)
                and re.fullmatch(patron, valor, re.ASCII)
            ):
                return valor
        elif (
            all(
                config(k)
                for k in ("META_TOKEN", "META_SECRET", "META_VERIFICACION", "META_AVISO", "META_INFORME", "META_IDIOMA")
            )
            and re.fullmatch(r"v\d+\.\d+", config("META_VERSION"))
            and re.fullmatch(r"[0-9]+", config("META_TELEFONO_ID"))
            and re.fullmatch(r"[1-9][0-9]{7,14}", valor)
        ):
            return valor
    except (TypeError, ValueError, KeyError):
        pass
    return ""


def mascara(valor):
    if not valor:
        return None
    return valor[0] + "***@" + valor.split("@")[1] if "@" in valor else "•••• " + valor[-4:]


def correo(s, direccion, archivo):
    msg = EmailMessage()
    msg["To"] = direccion
    msg["From"] = config("SMTP_FROM") if modo() == "real" else "sala@example.invalid"
    msg["Subject"] = "Sala Situacional · " + ("Informe" if archivo else "Aviso")
    msg["Message-ID"] = f"<{s.id}@{msg['From'].addresses[0].domain}>"
    msg.set_content(s.resumen + "\nConsulte el detalle en SISCAP.")
    if archivo:
        nombre, contenido = archivo
        tipo = "pdf" if nombre.endswith(".pdf") else "vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        msg.add_attachment(contenido, maintype="application", subtype=tipo, filename=nombre)
    if modo() == "simulado":
        msg.as_bytes()
        return "simulado", str(s.id)
    smtp = smtplib.SMTP_SSL(config("SMTP_HOST"), 465, timeout=12, context=ssl.create_default_context())
    try:
        smtp.login(config("SMTP_USER"), config("SMTP_PASSWORD"))
        smtp.send_message(msg)
        return "aceptado", str(msg["Message-ID"])
    except smtplib.SMTPRecipientsRefused as exc:
        return fallo(next(iter(exc.recipients.values()))[0])
    except smtplib.SMTPResponseException as exc:
        return fallo(exc.smtp_code)
    finally:
        smtp.close()


def fallo(codigo):
    return ("reintento" if 400 <= codigo < 500 else "fallido"), None


def graph(ruta, cuerpo, tipo):
    conexion = HTTPSConnection("graph.facebook.com", timeout=12)
    try:
        conexion.request(
            "POST",
            f"/{config('META_VERSION')}/{config('META_TELEFONO_ID')}/{ruta}",
            cuerpo,
            {"Authorization": "Bearer " + config("META_TOKEN"), "Content-Type": tipo},
        )
        r = conexion.getresponse()
        return r.status, r.read(65536)
    finally:
        conexion.close()


def subir(nombre, contenido):
    limite = uuid4().hex
    cuerpo = (
        (
            f'--{limite}\r\nContent-Disposition: form-data; name="messaging_product"\r\n\r\nwhatsapp\r\n'
            f'--{limite}\r\nContent-Disposition: form-data; name="file"; filename="{nombre}"\r\n'
            "Content-Type: application/pdf\r\n\r\n"
        ).encode()
        + contenido
        + f"\r\n--{limite}--\r\n".encode()
    )
    return graph("media", cuerpo, "multipart/form-data; boundary=" + limite)


def whatsapp(s, direccion, archivo):
    ensayo = modo() == "simulado"
    partes = []
    if archivo:
        nombre, contenido = archivo
        media = "simulado"
        if not ensayo:
            # Subir medios no envía mensajes. Se puede repetir con seguridad.
            try:
                codigo, datos = subir(nombre, contenido)
                if codigo != 200:
                    return ("reintento" if codigo == 429 or codigo >= 500 else "fallido"), None
                media = json.loads(datos)["id"]
            except Exception:
                return "reintento", None
        partes.append(
            {"type": "header", "parameters": [{"type": "document", "document": {"id": media, "filename": nombre}}]}
        )
    partes.append({"type": "body", "parameters": [{"type": "text", "text": s.resumen}]})
    nombre_plantilla = "META_INFORME" if archivo else "META_AVISO"
    carga = json.dumps(
        {
            "messaging_product": "whatsapp",
            "to": direccion,
            "type": "template",
            "biz_opaque_callback_data": str(s.id),
            "template": {
                "name": nombre_plantilla.lower() if ensayo else config(nombre_plantilla),
                "language": {"code": "es" if ensayo else config("META_IDIOMA")},
                "components": partes,
            },
        }
    ).encode()
    if ensayo:
        return "simulado", str(s.id)
    codigo, datos = graph("messages", carga, "application/json")
    if codigo == 200:
        return "aceptado", json.loads(datos)["messages"][0]["id"]
    if codigo == 429:
        return "reintento", None
    return ("fallido" if 400 <= codigo < 500 and codigo != 408 else "incierto"), None


def enviar(s, direccion, archivo):
    if modo() == "apagado":
        return "cancelado", None
    try:
        return (correo if s.canal == "correo" else whatsapp)(s, direccion, archivo)
    except Exception:
        # Si el proveedor recibió la solicitud antes del corte, repetirla duplicaría el envío.
        return "incierto", None
