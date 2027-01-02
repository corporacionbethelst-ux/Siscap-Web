import { useState, useEffect, useRef } from 'react';
import { useQuery } from '@tanstack/react-query';
import { RefreshCw } from 'lucide-react';
import { api } from '../../../../services/api';
import { mensaje, type Catalogos } from '../../../../services/gestionSala';
import { porcentaje, Tendencia, type Medidas, type Serie } from './Analisis';
import type { Filtros } from './Historico';
import './gerencia.css';

type Periodo = { desde: string; hasta: string; total: Medidas };
type Datos = {
  fecha: string;
  actual: Periodo & { territorios: (Medidas & { nombre: string })[]; tendencia: Serie[] };
  anterior: Periodo;
  seguimiento: Record<string, number>;
};
const formato = new Intl.DateTimeFormat('es-VE', {
  timeZone: 'America/Caracas',
  dateStyle: 'medium',
  timeStyle: 'short',
  hour12: false,
});
const lectura = (n: number | null, unidad: string) =>
  n == null
    ? '—'
    : unidad === '%'
      ? porcentaje(n)
      : unidad === 's'
        ? Math.round(n / 60) + ' min'
        : n.toLocaleString('es-VE');
export function diferencia(a: number | null, b: number | null, unidad: string) {
  if (a == null || b == null) return 'Sin comparación';
  const delta = unidad === 's' ? Math.round((a - b) / 60) : Math.round((a - b) * 10) / 10;
  if (!delta) return 'Sin cambio';
  return (
    (delta > 0 ? '+' : '') +
    delta.toLocaleString('es-VE') +
    (unidad === '%' ? ' puntos' : unidad === 's' ? ' min' : '')
  );
}
const tarjetas = [
  ['Casos', 'casos', ''],
  ['Críticos', 'criticos', ''],
  ['Resolución', 'tasa', '%'],
  ['Atención en plazo', 'cumplimiento', '%'],
  ['Primera atención', 'media_s', 's'],
  ['Reincidencia', 'tasa_reincidencia', '%'],
] as const;
const desglose: Record<string, [string, Filtros]> = {
  casos: ['Ver casos', {}],
  criticos: ['Ver críticos', { prioridad: 'critica' }],
  tasa: ['Ver resueltos', { estado: 'resueltos' }],
  cumplimiento: ['Ver en plazo', { estado: 'en_plazo' }],
  media_s: ['Ver atendidos', { estado: 'atendidos' }],
  tasa_reincidencia: ['Ver reincidentes', { estado: 'reincidentes' }],
};
export default function Gerencia({
  cat,
  evento,
  buscar,
}: {
  cat: Catalogos;
  evento?: number;
  buscar?: (f: Filtros) => void;
}) {
  const [dias, periodo] = useState(7);
  const [zona, elegir] = useState('');
  const q = useQuery({
    queryKey: ['ss7-gerencia', zona, dias, cat.territorios.map((t) => t.id)],
    queryFn: async ({ signal }) =>
      (
        await api.get<Datos>('/api/central/ss/gerencia', {
          signal,
          timeout: 15000,
          params: { dias, territorio_id: zona || undefined },
        })
      ).data,
    gcTime: 0,
    retry: false,
    refetchInterval: 30000,
  });
  const ultimo = useRef(evento);
  const refrescar = q.refetch;
  useEffect(() => {
    if (evento === ultimo.current) return;
    const timer = setTimeout(() => {
      ultimo.current = evento;
      void refrescar({ cancelRefetch: false });
    }, 700);
    return () => clearTimeout(timer);
  }, [evento, refrescar]);
  const datos = q.error ? undefined : q.data;
  const actual = datos?.actual;
  return (
    <div className="ss4-contenido ss7-gerencia">
      <div className="ss4-linea">
        <div>
          <b>Gerencia de Seguridad Integral</b>
          <small>
            {datos
              ? 'Actualizado el ' + formato.format(new Date(datos.fecha)) + ' · Hora de Venezuela'
              : 'Consultando resultados…'}
          </small>
        </div>
        <label>
          Territorio
          <select value={zona} onChange={(e) => elegir(e.target.value)}>
            <option value="">Todos los autorizados</option>
            {cat.territorios.map((t) => (
              <option key={t.id} value={t.id}>
                {t.nombre}
              </option>
            ))}
          </select>
        </label>
        <label>
          Período
          <select value={dias} onChange={(e) => periodo(Number(e.target.value))}>
            {[7, 30, 90].map((n) => (
              <option key={n} value={n}>
                Últimos {n} días
              </option>
            ))}
          </select>
        </label>
        <button disabled={q.isFetching} onClick={() => q.refetch()}>
          <RefreshCw />
          Actualizar
        </button>
      </div>
      {q.error ? (
        <p role="alert">{mensaje(q.error)}</p>
      ) : (
        datos &&
        actual && (
          <>
            <section className="ss7-pulso">
              <div>
                <strong>Situación actual</strong>
                <small>Todos los períodos</small>
              </div>
              <div>
                <b>{datos.seguimiento.sin_acuse}</b> Sin acuse
              </div>
              <div>
                <b>{datos.seguimiento.recibidas}</b> Por responder
              </div>
              <div>
                <b>{datos.seguimiento.proximos}</b> Vencen en 15 min
              </div>
              <div>
                <b>{datos.seguimiento.vencidos}</b> Plazos vencidos
              </div>
            </section>
            <div>
              <h3>
                Desempeño del {actual.desde} al {actual.hasta}
              </h3>
              <small>
                Variación frente al {datos.anterior.desde} al {datos.anterior.hasta}. El día de hoy está en
                curso.
              </small>
            </div>
            <div className="ss4-totales">
              {tarjetas.map(([titulo, k, unidad]) => (
                <div key={k}>
                  {titulo}
                  <b>{lectura(actual.total[k], unidad)}</b>
                  <small>{diferencia(actual.total[k], datos.anterior.total[k], unidad)}</small>
                  {buscar && (
                    <button
                      onClick={() =>
                        buscar({
                          desde: actual.desde,
                          hasta: actual.hasta,
                          territorio_id: zona,
                          clase: 'casos',
                          ...desglose[k][1],
                        })
                      }
                    >
                      {desglose[k][0]}
                    </button>
                  )}
                </div>
              ))}
            </div>
            <div className="ss4-graficos">
              <Tendencia dias={actual.tendencia} />
              <section className="ss4-panel">
                <h3>Resolución por territorio</h3>
                {actual.territorios.map((t) => (
                  <div className="ss7-territorio" key={t.nombre}>
                    <div className="ss4-linea">
                      <b>{t.nombre}</b>
                      <span>{porcentaje(t.tasa)}</span>
                    </div>
                    <div className="ss7-barra">
                      <div style={{ width: (t.tasa ?? 0) + '%' }} />
                    </div>
                    <small>
                      {t.resueltos} de {t.casos} casos resueltos o cerrados · {t.criticos} críticos
                    </small>
                  </div>
                ))}
              </section>
            </div>
            <p>
              Los indicadores se calculan sobre los casos creados en el período. La primera atención se
              promedia por ciclo atendido. La reincidencia cuenta casos con cierre previo del mismo tipo y
              territorio en 30 días. El guion indica que faltan datos para calcular una tasa o un promedio.
            </p>
          </>
        )
      )}
    </div>
  );
}
