from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from app.schemas.central import Motivo, Texto

Prioridad = Literal["critica", "alta", "media", "baja"]
Clave = Annotated[str, Field(min_length=1, max_length=500)]


class Catalogo(Motivo):
    codigo: str = Field(pattern="^[A-Z][A-Z0-9_]{1,29}$")
    nombre: Texto


class Permiso(Motivo):
    usuario_id: int = Field(gt=0)
    territorio_id: UUID
    capacidad: Literal["gestion", "monitoreo", "escalar", "gps", "evidencias", "publicar", "exportar", "comunicar"]
    hasta: AwareDatetime | None = None


class Envio(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    clave: UUID


Fotos = Annotated[list[Annotated[str, Field(min_length=1, max_length=2_000_000)]], Field(max_length=3)]


class Reportar(Envio):
    fotos: Fotos = Field(default_factory=list)
    territorio_id: UUID
    tipo_id: UUID
    relato: str = Field(min_length=1, max_length=2500)
    ubicacion: str = Field(min_length=1, max_length=250)
    prioridad: Prioridad
    observado: AwareDatetime | None = None
    latitud: float | None = Field(default=None, ge=-90, le=90)
    longitud: float | None = Field(default=None, ge=-180, le=180)

    precision_m: float | None = Field(default=None, ge=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def coordenadas(self):
        if (self.latitud is None) != (self.longitud is None):
            raise ValueError("Se requieren ambas coordenadas")
        if self.precision_m is not None and self.latitud is None:
            raise ValueError("La precisión requiere coordenadas")
        return self


class Abrir(Envio):
    hallazgo_id: UUID
    titulo: Texto


class MotivoEnvio(Envio):
    motivo: Clave


class Cambio(Envio):
    revision: int = Field(gt=0)


class Vincular(Cambio):
    accion: Literal["vincular", "desvincular"]
    hallazgo_id: UUID
    motivo: Clave


class Verificar(Cambio):
    accion: Literal["verificar", "aceptar"]


class Asignar(Cambio):
    accion: Literal["asignar"]
    responsable_id: int = Field(gt=0)
    prioridad: Prioridad
    motivo: Clave


class Solucion(Cambio):
    version_id: UUID | None = None
    adicionales: dict[str, Annotated[str, Field(max_length=500)]] = Field(default_factory=dict, max_length=25)
    fotos: Fotos = Field(default_factory=list)
    accion: Literal["resolver"]
    actuacion: Clave
    resultado: Clave
    observaciones: Clave


class Decision(Cambio):
    accion: Literal["cerrar", "devolver", "reabrir"]
    motivo: Clave


Accion = Vincular | Verificar | Asignar | Solucion | Decision
