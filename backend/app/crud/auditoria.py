"""Las escrituras administrativas y su auditoría se confirman en la misma transacción."""

import json
from datetime import datetime

from app.models.models import Evento, EventoDepartamento


def auditar(db, actor, accion, areas, razon, *, datos=None, lectura=False, sesion_id=None):
    ahora = datetime.now()
    evento = Evento(
        actor_id=actor.id,
        usuario=actor.usuario,
        accion=accion,
        razon=razon,
        tipo_evento="LECTURA" if lectura else "CENTRAL",
        sesion_id=sesion_id,
        instante=ahora,
        fecha=ahora.date(),
        hora=ahora.strftime("%H:%M:%S"),
        detalle=json.dumps(datos or {}, ensure_ascii=False, default=str),
        departamentos=[EventoDepartamento(departamento_id=i) for i in sorted(set(areas))],
    )
    db.add(evento)
    return evento
