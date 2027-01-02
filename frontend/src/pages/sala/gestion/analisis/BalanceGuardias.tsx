import { useEffect, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ArrowLeft, ArrowRight, FileText, RefreshCw, Sheet } from 'lucide-react';
import { api } from '../../../../services/api';
import { mensaje, type Catalogos } from '../../../../services/gestionSala';
import { fechaVE, porcentaje } from './Analisis';
import './balanceGuardias.css';

const estados = {
  todos: 'Todos',
  espera: 'En espera',
  proximo: 'Por vencer',
  demora: 'En demora',
  a_tiempo: 'Recibido a tiempo',
  tarde: 'Recibido tarde',
};
type Estado = Exclude<keyof typeof estados, 'todos'>;
export type Tiempo = {
  nivel?: string;
  central?: string;
  minutos?: number;
  estado: Estado;
  limite: string;
  segundos: number;
  demora_s: number;
};
type Medidas = Record<Estado, number> & {
  reincidencias?: number;
  total: number;
  pendientes: number;
  recibidos: number;
  media_s: number | null;
  cumplimiento: number | null;
};
type Datos = {
  minutos: number | null;
  fecha: string;
  exportar: boolean;
  total: Medidas;
  territorios: (Medidas & { id: string; nombre: string })[];
  cantidad: number;
  items: (Tiempo & {
    id: string;
    correccion?: string;
    codigo: string;
    territorio: string;
    entrega: string;
    recepcion: string | null;
  })[];
};
const reloj = new Intl.DateTimeFormat('es-VE', {
  timeZone: 'America/Caracas',
  dateStyle: 'short',
  timeStyle: 'medium',
  hour12: false,
});
const hora = (x: string) => reloj.format(new Date(x));
export const inicial = (territorio_id: string) => ({
  desde: fechaVE(29),
  hasta: fechaVE(),
  estado: 'todos',
  territorio_id,
  offset: 0,
});
type Filtro = ReturnType<typeof inicial>;
type Props = {
  base: string;
  cat: Catalogos;
  version?: number;
  f: Filtro;
  set: (v: Filtro) => void;
  volver: () => void;
  abrir: (id: string) => void;
};

export function duracion(s: number | null) {
  if (s === null) return '—';
  const horas = Math.floor(s / 3600);
  const minutos = Math.floor(s / 60) % 60;
  return (
    (horas ? horas + ' h ' : '') + (minutos ? minutos + ' min ' : '') + (s % 60 || !s ? (s % 60) + ' s' : '')
  );
}

export function PlazoGuardia({ tiempo }: { tiempo?: Tiempo }) {
  if (!tiempo) return null;
  const t = tiempo;
  const exceso = t.estado === 'demora' || t.estado === 'tarde';
  return (
    <div className={'ss10-tiempo ss10-' + t.estado}>
      <strong>{estados[t.estado]}</strong>
      <small>
        {exceso
          ? 'Exceso · ' + (t.demora_s ? duracion(t.demora_s) : 'menos de 1 s')
          : 'Tiempo · ' + duracion(t.segundos)}
      </small>
      <small>
        Límite · {hora(t.limite)}
        {t.minutos ? ' · ' + t.minutos + ' min' : ''}
      </small>
      {t.nivel === 'central' ? (
        <strong>Escalado a Central</strong>
      ) : (
        t.nivel === 'supervision' && (
          <strong>
            Supervisión{t.estado === 'demora' && t.central ? ' · Central a las ' + hora(t.central) : ''}
          </strong>
        )
      )}
    </div>
  );
}

export default function BalanceGuardias({ base, cat, version, f, set, volver, abrir }: Props) {
  const [ocupado, descargando] = useState(false);
  const [error, fallo] = useState('');
  const detalle = useRef<HTMLDivElement>(null);
  const dias = (Date.parse(f.hasta) - Date.parse(f.desde)) / 86400000;
  const valido = dias >= 0 && dias < 366 && f.desde >= '1900-01-01' && f.hasta <= '9998-12-31';
  const params = {
    desde: f.desde,
    hasta: f.hasta,
    estado: f.estado,
    territorio_id: f.territorio_id || undefined,
  };
  const q = useQuery({
    queryKey: ['ss10', base, f, cat.territorios.map((z) => z.id)],
    queryFn: async ({ signal }) =>
      (
        await api.get<Datos>(base + '/relevos/balance', {
          params: { ...params, offset: f.offset },
          signal,
          timeout: 18000,
        })
      ).data,
    enabled: valido,
    retry: false,
    gcTime: 0,
    refetchInterval: 10000,
  });
  const previo = useRef(version);
  const refrescar = q.refetch;
  useEffect(() => {
    if (valido && previo.current !== version) {
      previo.current = version;
      void refrescar();
    }
  }, [version, refrescar, valido]);
  const d = valido && !q.error ? q.data : undefined;
  function cambiar(v: Partial<Filtro>) {
    fallo('');
    set({ ...f, offset: 0, ...v });
  }
  function pagina(offset: number) {
    cambiar({ offset });
    detalle.current?.scrollIntoView?.({ block: 'start' });
  }
  async function descargar(ext: 'pdf' | 'xlsx') {
    if (!d?.exportar || ocupado) return;
    descargando(true);
    fallo('');
    try {
      const res = await api.get<Blob>(base + '/relevos/informe/' + ext, {
        params,
        responseType: 'blob',
        timeout: 60000,
      });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'Relevos-' + f.desde + '-' + f.hasta + '.' + ext;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 30000);
    } catch {
      fallo('Descarga fallida. Comprueba la conexión y los permisos del territorio.');
    } finally {
      descargando(false);
    }
  }
  return (
    <div className="ss4-contenido ss10">
      <div className="ss4-linea">
        <button onClick={volver}>
          <ArrowLeft />
          Historial
        </button>
        <div>
          <b>Tiempos de recepción</b>
          <small>Fecha de entrega · Venezuela</small>
        </div>
        {[1, 7, 30, 90].map((n) => (
          <button key={n} onClick={() => cambiar({ desde: fechaVE(n - 1), hasta: fechaVE() })}>
            {n === 1 ? 'Hoy' : n + ' días'}
          </button>
        ))}
        <button disabled={!valido || q.isFetching} onClick={() => q.refetch()}>
          <RefreshCw />
          Actualizar
        </button>
      </div>
      <div className="ss4-filtros">
        <label>
          Desde
          <input type="date" value={f.desde} onChange={(e) => cambiar({ desde: e.target.value })} />
        </label>
        <label>
          Hasta
          <input type="date" value={f.hasta} onChange={(e) => cambiar({ hasta: e.target.value })} />
        </label>
        <label>
          Territorio
          <select value={f.territorio_id} onChange={(e) => cambiar({ territorio_id: e.target.value })}>
            <option value="">Autorizados</option>
            {cat.territorios.map((t) => (
              <option key={t.id} value={t.id}>
                {t.nombre}
              </option>
            ))}
          </select>
        </label>
        <label>
          Estado del detalle
          <select value={f.estado} onChange={(e) => cambiar({ estado: e.target.value })}>
            {Object.entries(estados).map(([k, v]) => (
              <option value={k} key={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
      </div>
      {!valido ? (
        <p role="alert">Selecciona entre 1 y 366 días.</p>
      ) : q.error ? (
        <p role="alert">{mensaje(q.error)}</p>
      ) : !d ? (
        <p>Consultando tiempos de guardia…</p>
      ) : (
        <>
          <div className="ss10-cifras">
            <div>
              Entregas<b>{d.total.total}</b>
              <small>
                {d.total.recibidos} {d.total.recibidos === 1 ? 'recibida' : 'recibidas'}
              </small>
            </div>
            <div>
              Por recibir<b>{d.total.pendientes}</b>
              <small>{d.total.proximo} por vencer</small>
            </div>
            <div className={d.total.demora ? 'ss10-riesgo' : ''}>
              En demora<b>{d.total.demora}</b>
              <small>Siguen pendientes</small>
            </div>
            <div>
              Recibidas a tiempo<b>{porcentaje(d.total.cumplimiento)}</b>
              <small>
                {d.total.a_tiempo} de {d.total.recibidos}
              </small>
            </div>
            <div>
              Tiempo medio<b>{duracion(d.total.media_s)}</b>
              <small>Solo recepciones</small>
            </div>
          </div>
          <section className="ss4-panel">
            <div className="ss4-linea">
              <div>
                <h3>Cumplimiento por territorio</h3>
                <small>
                  {d.minutos ? 'Objetivo · ' + d.minutos + ' min.' : 'Plazos distintos según la entrega.'}{' '}
                  Aviso en los últimos 5 min.
                </small>
              </div>
              {d.exportar && (
                <>
                  <button disabled={ocupado} onClick={() => descargar('pdf')}>
                    <FileText />
                    PDF
                  </button>
                  <button disabled={ocupado} onClick={() => descargar('xlsx')}>
                    <Sheet />
                    Excel
                  </button>
                </>
              )}
            </div>
            {error && <p role="alert">{error}</p>}
            <div className="ss10-zonas">
              {d.territorios.map((z) => (
                <button
                  key={z.id}
                  aria-pressed={f.territorio_id === z.id}
                  onClick={() => cambiar({ territorio_id: f.territorio_id === z.id ? '' : z.id })}
                >
                  <strong>{z.nombre}</strong>
                  <b>{porcentaje(z.cumplimiento)}</b>
                  <span className="ss10-barra">
                    <i style={{ width: (z.cumplimiento ?? 0) + '%' }} />
                  </span>
                  <small>
                    Recibidas · {z.recibidos} / Tardías · {z.tarde}
                    <br />
                    Pendientes · {z.pendientes} / En demora · {z.demora}
                    <br />
                    Reincidencias · {z.reincidencias ?? 0}
                  </small>
                </button>
              ))}
            </div>
            <small>
              El estado filtra las filas del detalle en pantalla y en el informe. El resumen abarca todo el
              período y los territorios elegidos.
            </small>
            {!d.exportar && (
              <small>La descarga requiere permiso de exportación en cada territorio seleccionado.</small>
            )}
          </section>
          <div className="ss4-linea ss10-detalle" ref={detalle}>
            <b>
              Detalle · {d.cantidad} {d.cantidad === 1 ? 'registro' : 'registros'}
            </b>
            <small>Actualizado el {hora(d.fecha)}</small>
          </div>
          {!d.items.length && <div className="ss4-panel">Sin relevos para esta selección.</div>}
          {d.items.map((x) => (
            <article key={x.id}>
              <div>
                <strong>{x.territorio}</strong>
                <small>{x.codigo}</small>
                {x.correccion && <small>{x.correccion}</small>}
              </div>
              <div>
                Entrega · {hora(x.entrega)}
                <small>{x.recepcion ? 'Recepción · ' + hora(x.recepcion) : 'Por recibir'}</small>
              </div>
              <PlazoGuardia tiempo={x} />
              <button onClick={() => abrir(x.id)}>
                Ver parte
                <ArrowRight />
              </button>
            </article>
          ))}
          {(f.offset > 0 || d.cantidad > 10) && (
            <div className="ss4-linea">
              <button disabled={!f.offset} onClick={() => pagina(f.offset - 10)}>
                Anterior
              </button>
              Página {f.offset / 10 + 1}
              <button disabled={f.offset + 10 >= d.cantidad} onClick={() => pagina(f.offset + 10)}>
                Siguiente
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
