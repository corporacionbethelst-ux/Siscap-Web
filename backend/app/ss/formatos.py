"""Versiones inmutables por territorio y tipo. La v1 original es la plantilla común."""

from datetime import date
from math import isfinite
from typing import Annotated, Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from app.crud.auditoria import auditar
from app.models.ss import Formato, Version
from app.ss.permisos import SUPERVISOR, ahora, utc

Etiqueta = Annotated[str, Field(min_length=1, max_length=70)]


class Campo(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    etiqueta: Etiqueta
    tipo: Literal["texto", "numero", "lista", "fecha", "booleano"]
    requerido: bool
    opciones: list[Etiqueta] = Field(default_factory=list, max_length=30)
    minimo: float | None = Field(None, allow_inf_nan=False)
    maximo: float | None = Field(None, allow_inf_nan=False)

    @model_validator(mode="after")
    def validar(self):
        if self.tipo == "lista":
            if len({s.casefold() for s in self.opciones}) != len(self.opciones) or len(self.opciones) < 2:
                raise ValueError("Indique al menos dos opciones diferentes")
        elif self.opciones:
            raise ValueError("Solo se admiten opciones en listas")
        if self.tipo != "numero" and (self.minimo is not None or self.maximo is not None):
            raise ValueError("Solo los números admiten intervalos")
        if self.minimo is not None and self.maximo is not None and self.maximo < self.minimo:
            raise ValueError("Intervalo inválido")
        return self


class Publicar(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    anterior: UUID
    motivo: str = Field(min_length=1, max_length=500)
    campos: list[Campo] = Field(max_length=25)
    foto: bool = False


def actual(db, sid, tid, tipo, bloquear=False):
    q = select(Formato.id).where(Formato.sala_id == sid, Formato.tipo_id == tipo)
    fid = db.scalar(q.with_for_update(read=True) if bloquear else q)
    v = db.scalar(
        select(Version)
        .where(
            Version.sala_id == sid,
            Version.formato_id == fid,
            or_(Version.numero == 1, Version.esquema["territorio_id"].as_string() == str(tid)),
        )
        .order_by(Version.numero.desc())
        .limit(1)
    )
    if not v:
        raise HTTPException(404, "Formato no disponible")
    return v


def ficha(v):
    return dict(
        id=v.id,
        numero=v.numero,
        publicada=utc(v.publicada),
        campos=v.esquema.get("campos", []),
        foto=v.esquema.get("foto", False),
    )


def publicar(db, ctx, tid, tipo, datos):
    ctx.exigir(SUPERVISOR)
    ctx.territorio(tid)
    if tid not in ctx.publicar:
        raise HTTPException(403, "Sin permiso para publicar en este territorio")
    etiquetas = [c.etiqueta.casefold() for c in datos.campos]
    if len(set(etiquetas)) != len(etiquetas) or set(etiquetas) & {"actuación", "resultado", "observaciones"}:
        raise HTTPException(422, "Las etiquetas deben ser únicas")
    fid = db.scalar(select(Formato.id).where(Formato.sala_id == ctx.sala, Formato.tipo_id == tipo).with_for_update())
    previa = actual(db, ctx.sala, tid, tipo)
    if previa.id != datos.anterior:
        raise HTTPException(409, "Otra persona publicó una versión. Recarga el formato.")
    ultimo = db.scalar(select(func.max(Version.numero)).where(Version.formato_id == fid))
    esquema = dict(
        territorio_id=str(tid),
        campos=[c.model_dump() for c in datos.campos],
        foto=datos.foto,
        obligatorios=["actuacion", "resultado", "observaciones"],
    )
    v = Version(
        sala_id=ctx.sala, formato_id=fid, numero=ultimo + 1, esquema=esquema, publicada=ahora(), autor_id=ctx.usuario.id
    )
    db.add(v)
    try:
        db.flush()
        resultado = ficha(v)
        auditar(
            db,
            ctx.usuario,
            "SS_PUBLICAR_FORMATO",
            [ctx.sala],
            datos.motivo,
            datos={"territorio": tid, "tipo": tipo, "version": v.id, "numero": v.numero},
        )
        db.commit()
        return resultado
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Conflicto de publicación. Recarga el formato.") from exc


def validar_respuesta(v, datos):
    if datos.version_id != v.id and (datos.version_id or v.numero != 1):
        raise HTTPException(409, "Cambió el formato de intervención. Recarga el expediente.")
    if v.esquema.get("foto") and not datos.fotos:
        raise HTTPException(422, "Adjunta la fotografía requerida")
    campos = v.esquema.get("campos", [])
    if set(datos.adicionales) - {str(i) for i in range(len(campos))}:
        raise HTTPException(422, "Hay campos ajenos al formato")
    resultado = datos.model_dump(include={"actuacion", "resultado", "observaciones"})
    for i, c in enumerate(campos):
        valor = datos.adicionales.get(str(i), "").strip()
        if not valor and not c["requerido"]:
            continue
        try:
            if not valor:
                raise ValueError
            if c["tipo"] == "numero":
                n = float(valor)
                if (
                    not isfinite(n)
                    or "_" in valor
                    or (c["minimo"] is not None and n < c["minimo"])
                    or (c["maximo"] is not None and n > c["maximo"])
                ):
                    raise ValueError
            elif c["tipo"] == "fecha":
                if date.fromisoformat(valor).isoformat() != valor:
                    raise ValueError
            elif c["tipo"] == "lista" and valor not in c["opciones"]:
                raise ValueError
            elif c["tipo"] == "booleano" and valor not in ("Sí", "No"):
                raise ValueError
        except ValueError as exc:
            raise HTTPException(422, "Revisa el campo " + c["etiqueta"]) from exc
        resultado["extra_" + str(i)] = valor
    return resultado
