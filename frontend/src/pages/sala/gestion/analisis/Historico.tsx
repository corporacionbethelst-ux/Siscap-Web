import { useEffect, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ArrowRight, FolderOpen, RefreshCw, Search } from 'lucide-react';
import { api } from '../../../../services/api';
import {
  corto,
  mensaje,
  nombre,
  nombres,
  prioridad,
  type Base,
  type Catalogos,
} from '../../../../services/gestionSala';
import { fechaVE } from './Analisis';
import './historico.css';

const opciones = {
  hallazgos: ['pendiente', 'vinculado', 'descartado'],
  casos: [
    'reportado',
    'en_verificacion',
    'en_atencion',
    'resuelto',
    'cerrado',
    'resueltos',
    'reincidentes',
    'atendidos',
    'en_plazo',
    'fuera_plazo',
  ],
};
const rotulos: Record<string, string> = {
  ...nombres,
  resueltos: 'Resueltos o cerrados',
  reincidentes: 'Reincidentes',
  atendidos: 'Con atención',
  en_plazo: 'Con atención en plazo',
  fuera_plazo: 'Con atención tardía',
};
const fecha = new Intl.DateTimeFormat('es-VE', {
  timeZone: 'America/Caracas',
  dateStyle: 'short',
  timeStyle: 'short',
  hour12: false,
});
const inicio = () => ({
  desde: fechaVE(29),
  hasta: fechaVE(),
  territorio_id: '',
  tipo_id: '',
  prioridad: '',
  estado: '',
  clase: 'todos',
  responsable_id: '',
  texto: '',
});
export type Filtros = Partial<ReturnType<typeof inicio>>;
type Registro = Base & {
  clase: 'hallazgos' | 'casos';
  fecha: string;
  caso_id: string | null;
  codigo: string | null;
  titulo: string | null;
  responsable?: number | null;
};
type Respuesta = {
  fecha: string;
  casos: number;
  hallazgos: number;
  responsables: Record<string, string>;
  items: Registro[];
};
type Props = {
  base: string;
  cat: Catalogos;
  operador?: boolean;
  evento?: number;
  inicial: Filtros;
  abrir: (caso: boolean, id: string) => void;
};
export default function Historico({ base, cat, operador, evento, inicial, abrir }: Props) {
  const [f, set] = useState(() => ({ ...inicio(), ...inicial }));
  const [texto, escribir] = useState('');
  const [offset, paginar] = useState(0);
  const resultados = useRef<HTMLDivElement>(null);
  function cambiar(v: Filtros) {
    set((prev) => ({ ...prev, ...v }));
    paginar(0);
  }
  useEffect(() => {
    if (texto === f.texto) return;
    const id = setTimeout(() => cambiar({ texto }), 350);
    return () => clearTimeout(id);
  }, [texto, f.texto]);
  const dias = (Date.parse(f.hasta) - Date.parse(f.desde)) / 86400000;
  const valido = dias >= 0 && dias < 366 && f.desde >= '1900-01-01' && f.hasta <= '9998-12-31';
  const filtros = Object.fromEntries(Object.entries(f).filter(([, v]) => v));
  const q = useQuery({
    queryKey: ['ss8', base, cat.territorios.map((t) => t.id), filtros, offset],
    queryFn: async ({ signal }) =>
      (await api.post<Respuesta>(base + '/buscar', { ...filtros, offset }, { signal, timeout: 20000 })).data,
    enabled: valido,
    refetchInterval: 15000,
    gcTime: 0,
    retry: false,
  });
  const refrescar = q.refetch;
  const anterior = useRef(evento);
  useEffect(() => {
    if (!valido || anterior.current === evento) return;
    const timer = setTimeout(() => {
      anterior.current = evento;
      void refrescar({ cancelRefetch: false });
    }, 600);
    return () => clearTimeout(timer);
  }, [evento, refrescar, valido]);
  const d = valido && !q.error && texto === f.texto ? q.data : undefined;
  const estados =
    f.clase === 'casos'
      ? opciones.casos
      : f.clase === 'hallazgos'
        ? opciones.hallazgos
        : [...opciones.hallazgos, ...opciones.casos];
  const total = d ? d.casos + d.hallazgos : 0;
  function pagina(n: number) {
    paginar(n);
    resultados.current?.scrollIntoView?.({ block: 'start' });
  }
  return (
    <div className="ss4-contenido ss8">
      <div className="ss4-linea">
        <div>
          <b>Período de consulta · Venezuela</b>
          <small>Por recepción del hallazgo o creación del caso. Hasta 366 días.</small>
        </div>
        {[1, 7, 30, 90].map((n) => (
          <button key={n} onClick={() => cambiar({ desde: fechaVE(n - 1), hasta: fechaVE() })}>
            {n === 1 ? 'Hoy' : n + ' días'}
          </button>
        ))}
        <button
          onClick={() => {
            escribir('');
            cambiar(inicio());
          }}
        >
          Limpiar filtros
        </button>
      </div>
      <div className="ss4-filtros">
        <label className="ss8-texto">
          <span>
            <Search size={14} /> Buscar en el historial
          </span>
          <input
            type="search"
            placeholder="Código, título, relato o lugar"
            maxLength={80}
            value={texto}
            onChange={(e) => escribir(e.target.value)}
          />
        </label>
        <label>
          Desde
          <input type="date" value={f.desde} onChange={(e) => cambiar({ desde: e.target.value })} />
        </label>
        <label>
          Hasta
          <input type="date" value={f.hasta} onChange={(e) => cambiar({ hasta: e.target.value })} />
        </label>
        <label>
          Registro
          <select value={f.clase} onChange={(e) => cambiar({ clase: e.target.value, estado: '' })}>
            <option value="todos">Hallazgos y casos</option>
            <option value="hallazgos">Hallazgos</option>
            <option value="casos">Casos</option>
          </select>
        </label>
        <label>
          Territorio
          <select
            value={f.territorio_id}
            onChange={(e) => cambiar({ territorio_id: e.target.value, responsable_id: '' })}
          >
            <option value="">Autorizados</option>
            {cat.territorios.map((t) => (
              <option key={t.id} value={t.id}>
                {t.nombre}
              </option>
            ))}
          </select>
        </label>
        <label>
          Tipo
          <select value={f.tipo_id} onChange={(e) => cambiar({ tipo_id: e.target.value })}>
            <option value="">Todos</option>
            {cat.tipos.map((t) => (
              <option key={t.id} value={t.id}>
                {t.nombre}
              </option>
            ))}
          </select>
        </label>
        <label>
          Prioridad
          <select value={f.prioridad} onChange={(e) => cambiar({ prioridad: e.target.value })}>
            <option value="">Todas</option>
            {prioridad.map((p) => (
              <option key={p} value={p}>
                {nombres[p]}
              </option>
            ))}
          </select>
        </label>
        <label>
          Estado o indicador
          <select value={f.estado} onChange={(e) => cambiar({ estado: e.target.value })}>
            <option value="">Todos</option>
            {estados.map((k) => (
              <option key={k} value={k}>
                {rotulos[k]}
              </option>
            ))}
          </select>
        </label>
        {!operador && (
          <label>
            Último responsable
            <select value={f.responsable_id} onChange={(e) => cambiar({ responsable_id: e.target.value })}>
              <option value="">Todos</option>
              {f.responsable_id && !d?.responsables[f.responsable_id] && (
                <option value={f.responsable_id}>Selección anterior</option>
              )}
              {Object.entries(d?.responsables ?? {}).map(([id, n]) => (
                <option key={id} value={id}>
                  {n}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
      {['en_plazo', 'fuera_plazo', 'atendidos'].includes(f.estado) && (
        <small>
          Se muestra cada caso con al menos un ciclo coincidente una sola vez. Los indicadores de atención del
          tablero cuentan ciclos.
        </small>
      )}
      <div className="ss4-linea ss8-resumen" ref={resultados}>
        <div aria-live="polite">
          {d ? (
            <>
              <b>
                {d.casos} {d.casos === 1 ? 'caso' : 'casos'} · {d.hallazgos}{' '}
                {d.hallazgos === 1 ? 'hallazgo' : 'hallazgos'}
              </b>
              <small>Actualizado el {fecha.format(new Date(d.fecha))} · Más recientes primero</small>
            </>
          ) : valido && !q.error ? (
            'Consultando registros…'
          ) : (
            'Sin resultados disponibles'
          )}
        </div>
        <button disabled={!valido || q.isFetching} onClick={() => q.refetch()}>
          <RefreshCw />
          Actualizar
        </button>
      </div>
      {!valido ? (
        <p role="alert">Selecciona un período de 1 a 366 días.</p>
      ) : q.error ? (
        <p role="alert">{mensaje(q.error)}</p>
      ) : (
        d && (
          <>
            {!d.items.length && (
              <div className="ss4-panel">
                {offset
                  ? 'Ya no hay registros en esta página.'
                  : 'No hay registros para esta selección. Prueba con otro período o limpia los filtros.'}
              </div>
            )}
            <div className="ss8-lista">
              {d.items.map((x) => {
                const caso = x.clase === 'casos';
                return (
                  <article key={x.clase + x.id}>
                    <div>
                      <strong>{caso ? x.codigo : corto(x.id)}</strong>
                      <small>{fecha.format(new Date(x.fecha))}</small>
                    </div>
                    <div>
                      <b>{caso ? x.titulo : 'Hallazgo · ' + nombre(cat.tipos, x.tipo_id)}</b>
                      <small>
                        {nombre(cat.territorios, x.territorio_id)}
                        {caso ? ' · ' + nombre(cat.tipos, x.tipo_id) : ''}
                        {x.responsable ? ' · ' + d.responsables[x.responsable] : ''}
                      </small>
                    </div>
                    <div>
                      <span className={'ss8-' + x.prioridad}>{nombres[x.prioridad]}</span>
                      <small>{nombres[x.estado]}</small>
                    </div>
                    <div className="ss4-linea">
                      {!caso && x.caso_id && (
                        <button onClick={() => abrir(true, x.caso_id!)}>
                          <FolderOpen />
                          {x.codigo}
                        </button>
                      )}
                      <button onClick={() => abrir(caso, x.id)}>
                        {caso ? 'Ver caso' : 'Ver hallazgo'}
                        <ArrowRight />
                      </button>
                    </div>
                  </article>
                );
              })}
            </div>
            {(total > 20 || offset > 0) && (
              <div className="ss4-linea">
                <b>
                  Página {1 + offset / 20} · {total} registros
                </b>
                <button disabled={!offset} onClick={() => pagina(offset - 20)}>
                  Anterior
                </button>
                <button disabled={offset + 20 >= total} onClick={() => pagina(offset + 20)}>
                  Siguiente
                </button>
              </div>
            )}
          </>
        )
      )}
    </div>
  );
}
