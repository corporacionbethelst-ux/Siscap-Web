from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Texto = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
Estado = Literal["activo", "proximamente", "inactivo"]


class Motivo(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    razon: str = Field(min_length=1, max_length=500)


class AltaDepartamento(Motivo):
    codigo: str = Field(pattern=r"^[A-Z][A-Z0-9_]{1,29}$")
    nombre: Texto
    descripcion: str = Field(default="", max_length=1000)
    color: str = Field(default="#2563EB", pattern=r"^#[0-9A-Fa-f]{6}$")
    estado: Estado = "proximamente"
    orden: int = Field(default=10, ge=0, le=10000)


class CambioDepartamento(Motivo):
    nombre: Texto | None = None
    descripcion: str | None = Field(default=None, max_length=1000)
    color: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    estado: Estado | None = None
    orden: int | None = Field(default=None, ge=0, le=10000)


class DepartamentoVista(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    codigo: str
    nombre: str
    descripcion: str | None
    color: str | None
    estado: Estado
    orden: int
    tipo: str


class Alcance(Motivo):
    autorizado: bool


class Permiso(Motivo):
    acceso: Literal["lectura", "edicion", "revocar"]


PerfilSS = Literal["REPORTANTE_SS", "OPERADOR_SS", "SUPERVISOR_SS"]


class Adscripcion(Motivo):
    rol: Literal["OPERADOR", "GESTOR_CENTRAL", "OBSERVADOR_SALA"] | PerfilSS


class AltaPunto(Motivo):
    nombre: str = Field(min_length=1, max_length=100)
    zona: str | None = Field(default=None, min_length=1, max_length=100)


class Liberacion(Motivo):
    sesiones: list[Annotated[int, Field(gt=0)]] = Field(min_length=1, max_length=100)
