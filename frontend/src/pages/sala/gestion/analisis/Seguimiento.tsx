import { useEffect, useRef, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlarmClock,
  CheckCheck,
  Inbox,
  RefreshCw,
  Bookmark,
  Clock3,
  MessageSquare,
  Archive,
} from 'lucide-react';
import { api } from '../../../../services/api';
import { useAuthStore } from '../../../../store/authStore';
import {
  nombre,
  nombres,
  corto,
  mensaje,
  plazo,
  prioridad,
  uuid,
  type Catalogos,
} from '../../../../services/gestionSala';
import './ss6.css';

const grupos = {
  activas: ['Activas', Inbox],
  sin_acuse: ['Sin acuse', Clock3],
  recibidas: ['Recibidas', CheckCheck],
  respondidas: ['Respondidas', MessageSquare],
  finalizadas: ['Sin respuesta al cierre', Archive],
  proximos: ['Por vencer', AlarmClock],
  vencidos: ['Vencidos', AlarmClock],
} as const;
type Grupo = keyof typeof grupos;
const claves = Object.keys(grupos) as Grupo[];
type Filtro = { territorio_id: string; tipo_id: string; prioridad: string; grupo: Grupo; minutos: string };
const inicial: Filtro = { territorio_id: '', tipo_id: '', prioridad: '', grupo: 'activas', minutos: '15' };
const ventanas = ['5', '15', '30', '60'];
const reloj = new Intl.DateTimeFormat('es-VE', {
  timeZone: 'America/Caracas',
  dateStyle: 'medium',
  timeStyle: 'short',
  hour12: false,
});
type Fila = { id: string; territorio_id: string; tipo_id: string; prioridad: string; codigo: string | null };
type Solicitud = Fila & {
  caso_id: string;
  ciclo: number;
  estado: Grupo;
  pasos: { autor: number; accion: string; nota?: string; fecha: string }[];
};
type Alerta = Fila & { limite: number; hito: string };
type Datos = {
  totales: Record<Grupo, number>;
  ahora: number;
  items: (Solicitud | Alerta)[];
  nombres: Record<number, string>;
};
type Props = {
  base: string;
  cat: Catalogos;
  central: boolean;
  evento?: number;
  abrir: (caso: boolean, id: string) => void;
};

export function recuperar(clave: string, cat: Catalogos): Filtro {
  try {
    const f = JSON.parse(localStorage.getItem(clave) ?? 'null');
    if (
      !f ||
      !claves.includes(f.grupo) ||
      !ventanas.includes(f.minutos) ||
      (f.territorio_id !== '' && !cat.territorios.some((t) => t.id === f.territorio_id)) ||
      (f.tipo_id !== '' && !cat.tipos.some((t) => t.id === f.tipo_id)) ||
      (f.prioridad !== '' && !prioridad.includes(f.prioridad))
    )
      return inicial;
    return {
      territorio_id: f.territorio_id,
      tipo_id: f.tipo_id,
      grupo: f.grupo,
      minutos: f.minutos,
      prioridad: f.prioridad,
    };
  } catch {
    return inicial;
  }
}

function Actuar({ s, actualizar }: { s: Solicitud; actualizar: (texto: string) => Promise<void> }) {
  const [texto, editar] = useState('');
  const [error, fallo] = useState('');
  const [ocupado, esperar] = useState(false);
  const intento = useRef({ clave: '', firma: '' });
  const acusar = s.estado === 'sin_acuse';
  return (
    <form
      onSubmit={async (e) => {
        e.preventDefault();
        if (ocupado || (!acusar && !texto.trim())) return;
        const datos = acusar ? { accion: 'acusar' } : { accion: 'responder', motivo: texto.trim() };
        const firma = JSON.stringify(datos);
        if (firma !== intento.current.firma) intento.current = { firma, clave: uuid() };
        esperar(true);
        fallo('');
        try {
          await api.post(
            '/api/ss/casos/' + s.caso_id + '/solicitudes/' + s.id,
            { ...datos, clave: intento.current.clave },
            { timeout: 12000 },
          );
          await actualizar(
            acusar
              ? 'Recepción confirmada. Puede responder a Central.'
              : 'Respuesta registrada. Consulte la pestaña Respondidas.',
          );
        } catch (err) {
          fallo(mensaje(err));
        } finally {
          esperar(false);
        }
      }}
    >
      {!acusar && (
        <label>
          Respuesta a Central
          <textarea
            value={texto}
            onChange={(e) => editar(e.target.value)}
            rows={2}
            required
            maxLength={500}
            placeholder="Indique qué se hizo y el próximo paso."
          />
        </label>
      )}
      <button className="principal" disabled={ocupado || (!acusar && !texto.trim())}>
        {ocupado ? 'Guardando…' : acusar ? 'Confirmar recepción' : 'Enviar respuesta'}
      </button>
      {error && <p role="alert">{error}</p>}
    </form>
  );
}

export default function Seguimiento({ base, cat, central, evento, abrir }: Props) {
  const uid = useAuthStore((s) => s.user?.id);
  const clave = 'ss6:' + base + ':' + uid;
  const [f, filtrar] = useState(() => recuperar(clave, cat));
  const [pagina, paginar] = useState(0);
  const [aviso, avisar] = useState('');
  const cache = useQueryClient();
  const ruta = base + '/seguimiento';
  const q = useQuery({
    queryKey: ['ss6', uid, ruta, f, pagina],
    queryFn: async ({ signal }) =>
      (
        await api.get<Datos>(ruta, {
          signal,
          params: {
            ...f,
            territorio_id: f.territorio_id || undefined,
            tipo_id: f.tipo_id || undefined,
            prioridad: f.prioridad || undefined,
            offset: pagina * 20,
          },
          timeout: 12000,
        })
      ).data,
    retry: false,
    gcTime: 0,
    refetchInterval: 5000,
  });
  const anterior = useRef(evento);
  useEffect(() => {
    if (anterior.current !== evento) {
      anterior.current = evento;
      void cache.invalidateQueries({ queryKey: ['ss6', uid, ruta] });
    }
  }, [evento, cache, ruta, uid]);
  function cambiar(x: Partial<Filtro>) {
    avisar('');
    paginar(0);
    filtrar({ ...f, ...x });
  }
  async function actualizar(texto: string) {
    avisar(texto);
    await Promise.all(['ss', 'ss4', 'ss6'].map((k) => cache.invalidateQueries({ queryKey: [k] })));
  }
  const d = q.error ? undefined : q.data;
  const total = d?.totales[f.grupo] ?? 0;
  useEffect(() => {
    if (d && pagina > 0 && !d.items.length) paginar(Math.max(0, Math.ceil(total / 20) - 1));
  }, [d, pagina, total]);
  return (
    <div className="ss6 ss4-contenido">
      <div className="ss4-linea">
        <div>
          <b>{central ? 'Supervisión de Central' : 'Coordinación con Central'}</b>
          <small>
            {d
              ? 'Actualizado el ' + reloj.format(d.ahora) + ' · Hora de Venezuela'
              : 'Actualizando seguimiento…'}
          </small>
        </div>
        <button
          onClick={() => {
            try {
              localStorage.setItem(clave, JSON.stringify(f));
              avisar('Vista guardada para esta cuenta en este navegador.');
            } catch {
              avisar('El navegador impidió guardar la vista.');
            }
          }}
        >
          <Bookmark />
          Guardar vista
        </button>
        <button
          onClick={() => {
            try {
              localStorage.removeItem(clave);
            } catch {}
            cambiar(inicial);
          }}
        >
          Restablecer
        </button>
        <button onClick={() => q.refetch()} disabled={q.isFetching}>
          <RefreshCw />
          Actualizar
        </button>
      </div>
      <div className="ss4-filtros">
        <label>
          Territorio
          <select value={f.territorio_id} onChange={(e) => cambiar({ territorio_id: e.target.value })}>
            <option value="">Todos</option>
            {cat.territorios.map((t) => (
              <option value={t.id} key={t.id}>
                {t.nombre}
              </option>
            ))}
          </select>
        </label>
        <label>
          Tipo de hallazgo
          <select value={f.tipo_id} onChange={(e) => cambiar({ tipo_id: e.target.value })}>
            <option value="">Todos los tipos</option>
            {cat.tipos.map((t) => (
              <option value={t.id} key={t.id}>
                {t.nombre}
              </option>
            ))}
          </select>
        </label>
        <label>
          Prioridad
          <select value={f.prioridad} onChange={(e) => cambiar({ prioridad: e.target.value })}>
            <option value="">Todas</option>
            {prioridad.map((k) => (
              <option value={k} key={k}>
                {nombres[k]}
              </option>
            ))}
          </select>
        </label>
        <label>
          Anticipación
          <select value={f.minutos} onChange={(e) => cambiar({ minutos: e.target.value })}>
            {ventanas.map((k) => (
              <option key={k} value={k}>
                {k} minutos
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="ss6-grupos">
        {claves.map((k) => {
          const [titulo, Icono] = grupos[k];
          return (
            <button key={k} aria-pressed={f.grupo === k} onClick={() => cambiar({ grupo: k })} data-grupo={k}>
              <Icono />
              <strong>{d?.totales[k] ?? '—'}</strong>
              <span>{titulo}</span>
            </button>
          );
        })}
      </div>
      <div className="ss4-linea">
        <div>
          <h3>
            {f.grupo === 'proximos'
              ? 'Vencen en los próximos ' + f.minutos + ' minutos'
              : f.grupo === 'vencidos'
                ? 'Plazos vencidos'
                : 'Solicitudes de Central'}
          </h3>
          <small>
            {['proximos', 'vencidos'].includes(f.grupo)
              ? 'Se muestra el siguiente plazo de cada hallazgo pendiente o caso sin resolver.'
              : 'Las solicitudes activas incluyen las pendientes de acuse y las recibidas. Responder conserva el estado y la asignación del caso.'}
          </small>
        </div>
        {d && d.items.length > 0 && (
          <b>
            {pagina * 20 + 1}–{pagina * 20 + d.items.length} de {total}
          </b>
        )}
      </div>
      {aviso && <b role="status">{aviso}</b>}
      {q.error ? (
        <p role="alert">{mensaje(q.error)}</p>
      ) : !d ? (
        <p>Consultando datos…</p>
      ) : !d.items.length ? (
        <article>Sin registros en esta selección.</article>
      ) : (
        d.items.map((x) => (
          <article key={x.id}>
            <div className="ss4-linea">
              <div>
                <b>
                  {x.codigo ?? corto(x.id)} · {nombre(cat.territorios, x.territorio_id)}
                </b>
                <small>
                  {nombre(cat.tipos, x.tipo_id)} · Prioridad {nombres[x.prioridad]}
                  {'ciclo' in x ? ' · Ciclo ' + x.ciclo : ''}
                </small>
              </div>
              {'limite' in x ? (
                <div>
                  <b>{x.hito}</b>
                  <small>{reloj.format(x.limite)}</small>
                </div>
              ) : null}
              <strong className="ss6-estado" data-grupo={'estado' in x ? x.estado : f.grupo}>
                {'estado' in x
                  ? grupos[x.estado][0]
                  : plazo(new Date(x.limite).toISOString(), d.ahora)?.texto}
              </strong>
              <button onClick={() => abrir(!!x.codigo, 'caso_id' in x ? x.caso_id : x.id)}>
                {x.codigo ? 'Ver caso' : 'Ver hallazgo'}
              </button>
            </div>
            {'pasos' in x && (
              <>
                <ol>
                  {x.pasos.map((p) => (
                    <li key={p.accion}>
                      <b>{nombres[p.accion]}</b> · {d.nombres[p.autor] ?? 'Usuario'} ·{' '}
                      {reloj.format(new Date(p.fecha))}
                      {p.nota && <p>{p.nota}</p>}
                    </li>
                  ))}
                </ol>
                {!central && ['sin_acuse', 'recibidas'].includes(x.estado) && (
                  <Actuar key={x.estado} s={x} actualizar={actualizar} />
                )}
              </>
            )}
          </article>
        ))
      )}
      {(pagina > 0 || total > 20) && (
        <div className="ss4-linea">
          <button disabled={!pagina} onClick={() => paginar(pagina - 1)}>
            Anterior
          </button>
          {pagina + 1}
          <button disabled={(pagina + 1) * 20 >= total} onClick={() => paginar(pagina + 1)}>
            Siguiente
          </button>
        </div>
      )}
    </div>
  );
}
