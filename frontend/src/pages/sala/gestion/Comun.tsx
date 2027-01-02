import { useEffect, useState } from 'react';
import { Clock3, RotateCw } from 'lucide-react';
import {
  mensaje,
  nombres,
  plazo,
  fecha,
  type Cambio,
  type Catalogos,
  type Ir,
  type useEnviar,
} from '../../../services/gestionSala';
import type { User } from '../../../store/authStore';

export type Props = { cat: Catalogos; ir: Ir; user: User };
export function Estado({ valor }: { valor: string }) {
  return <span className={'etiqueta ' + valor}>{nombres[valor] ?? valor}</span>;
}
export function Limite({ hora }: { hora?: string }) {
  const [ahora, setAhora] = useState(Date.now);
  useEffect(() => {
    if (!hora) return;
    const timer = setInterval(() => setAhora(Date.now()), 15000);
    return () => clearInterval(timer);
  }, [hora]);
  const valor = plazo(hora, ahora);
  return (
    valor && (
      <span className={'plazo ' + (valor.vencido ? 'tarde' : '')} title={fecha(hora!)}>
        <Clock3 />
        {valor.texto}
      </span>
    )
  );
}
export function Carga({ error, reintentar }: { error: unknown; reintentar: () => void }) {
  return (
    <section className="caja">
      {error ? (
        <>
          <p role="alert">{mensaje(error)}</p>
          <button onClick={reintentar}>
            <RotateCw />
            Reintentar
          </button>
        </>
      ) : (
        <p role="status">Consultando Sala…</p>
      )}
    </section>
  );
}
export function Guardar({
  envio,
  titulo,
  bloqueado = false,
}: {
  envio: ReturnType<typeof useEnviar>;
  titulo: string;
  bloqueado?: boolean;
}) {
  return (
    <>
      {envio.error && (
        <p className="error" role="alert">
          {envio.error}
        </p>
      )}
      {envio.conflicto ? (
        <button className="principal amplio" type="button" onClick={() => window.location.reload()}>
          Recargar datos
        </button>
      ) : (
        <button type="submit" className="principal amplio" disabled={envio.ocupado || bloqueado}>
          {envio.ocupado ? 'Guardando…' : titulo}
        </button>
      )}
    </>
  );
}
export function Cronologia({
  lista,
  personas = {},
  abrir,
}: {
  lista: Cambio[];
  personas?: Record<number, string>;
  abrir?: Ir;
}) {
  return (
    <section className="caja">
      <h2>{abrir ? 'Últimos cambios' : 'Historial de actuaciones'}</h2>
      {!lista.length && <p>Sin actividad en esta selección.</p>}
      <ol className="historia">
        {lista.map((x, i) => {
          const responsable = x.cambio?.responsable_id;
          return (
            <li key={i}>
              {abrir ? (
                <button
                  className="link"
                  onClick={() => (x.caso_id ? abrir('caso', x.caso_id) : abrir('hallazgo', x.hallazgo_id))}
                >
                  {nombres[x.accion] ?? x.accion}
                </button>
              ) : (
                <b>{nombres[x.accion] ?? x.accion}</b>
              )}
              <small>
                {fecha(x.instante)} {x.actor_id && ' · ' + (personas[x.actor_id] ?? 'Cuenta ' + x.actor_id)}
              </small>
              {responsable && (
                <p>
                  {personas[responsable] ?? 'Cuenta ' + responsable} · {nombres[x.cambio!.prioridad!]}
                </p>
              )}
              {x.motivo && <p>{x.motivo}</p>}
            </li>
          );
        })}
      </ol>
    </section>
  );
}
