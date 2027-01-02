"""Protección HTTP de Sala y Central, sin consumir el cuerpo ni acumular eventos SSE."""

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class PrivacidadSala:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http" or not scope["path"].startswith(("/api/ss/", "/api/central/ss/")):
            return await self.app(scope, receive, send)

        async def enviar(message: Message):
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)["Cache-Control"] = "private, no-store"
            await send(message)

        if scope["path"].rstrip("/") == "/api/ss/whatsapp/webhook":
            # Uvicorn registra la URL del scope original al enviar la respuesta.
            interno = scope.copy()
            scope["query_string"] = b""
            scope = interno
        await self.app(scope, receive, enviar)
