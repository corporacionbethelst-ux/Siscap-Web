import { lazy, Suspense, useEffect, useRef, useState } from 'react';
import { Users, Search, Gauge, ListChecks, Send, Bell, BarChart2, ClipboardList, X } from 'lucide-react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../../../services/api';
import { fecha, nombres, nombre, mensaje, type Catalogos } from '../../../../services/gestionSala';
import { Formatos } from '../Formatos';
import Seguimiento from './Seguimiento';
import Comunicaciones from './Comunicaciones';
import type { Filtros } from './Historico';
import './ss4.css';

const Relevos = lazy(() => import('./Relevos'));
const Historico = lazy(() => import('./Historico'));
const Gerencia = lazy(() => import('./Gerencia'));
const Analisis = lazy(() => import('./Analisis'));
type Aviso = {
  id: string;
  accion: string;
  fecha: string;
  territorio_id: string;
  codigo: string;
  caso_id?: string;
  hallazgo_id?: string;
  urgente: boolean;
  leido: boolean;
};
type Buzon = {
  guardias_central?: number;
  alertas_relevos?: { demora: number; proximo: number };
  relevos?: { pendientes: number; version: number };
  seguimiento?: { activas: number; proximos: number };
  pendientes: number;
  items: Aviso[];
  hay_mas: boolean;
};
const hitos: Record<string, string> = {
  venc_reporte: 'Hallazgo sin verificar a tiempo',
  venc_atencion: 'Primera atención vencida',
  venc_resolucion: 'Resolución vencida',
};
const titulos = {
  relevos: 'Relevo de guardia',
  historico: 'Búsqueda avanzada',
  gerencia: 'Tablero ejecutivo',
  seguimiento: 'Seguimiento operativo',
  comunicaciones: 'Comunicaciones',
  avisos: 'Avisos de Sala',
  analisis: 'Análisis e informes',
  formatos: 'Formatos de intervención',
};
type Vista = keyof typeof titulos;
type Props = {
  cat: Catalogos;
  central?: boolean;
  operador?: boolean;
  evento?: number;
  relevos?: Buzon['relevos'];
  escaladas?: number;
  alertas?: Buzon['alertas_relevos'];
  abrir: (caso: boolean, id: string) => void;
};
export default function Herramientas({
  cat,
  central,
  operador,
  evento,
  relevos,
  alertas,
  escaladas,
  abrir,
}: Props) {
  const base = central ? '/api/central/ss' : '/api/ss';
  const [vista, mostrar] = useState<Vista>();
  const [inicial, seleccionar] = useState<Filtros>({});
  function buscar(f: Filtros) {
    seleccionar(f);
    mostrar('historico');
    ref.current?.scrollTo?.(0, 0);
  }
  const [todos, ver] = useState(false);
  const [pag, pagina] = useState(0);
  const [error, fallo] = useState('');
  const [ocupado, marcar] = useState(false);
  const ref = useRef<HTMLDialogElement>(null);
  const ruta = base + '/avisos?leidos=' + todos + '&offset=' + pag * 20;
  const q = useQuery({
    queryKey: ['ss4', ruta],
    queryFn: async ({ signal }) => (await api.get<Buzon>(ruta, { signal, timeout: 10000 })).data,
    refetchInterval: 10000,
    retry: false,
    gcTime: 0,
  });
  const datos = q.error ? undefined : q.data;
  const guardias = relevos ?? datos?.relevos;
  const tiempos = alertas ?? datos?.alertas_relevos;
  const [pendientes, soloPendientes] = useState(false);
  useEffect(() => {
    if (vista) ref.current?.showModal();
  }, [vista]);
  async function leer(a: Aviso) {
    marcar(true);
    fallo('');
    try {
      await api.post(base + '/avisos/' + a.id + '/leer');
      await q.refetch();
    } catch (e) {
      fallo(mensaje(e));
    } finally {
      marcar(false);
    }
  }
  return (
    <div className="ss4">
      <div className="ss4-linea ss4-menu">
        {!operador && (
          <button
            onClick={() => {
              soloPendientes(false);
              mostrar('relevos');
            }}
          >
            <Users />
            Relevo de guardia
            {!!guardias?.pendientes && <span aria-live="polite">{guardias.pendientes} por recibir</span>}
          </button>
        )}
        {!operador && tiempos && tiempos.demora + tiempos.proximo > 0 && (
          <button
            className="ss10-aviso"
            aria-live="polite"
            onClick={() => {
              soloPendientes(true);
              mostrar('relevos');
            }}
          >
            Guardias · {tiempos.demora} en demora · {tiempos.proximo} por vencer
            {(escaladas ?? datos?.guardias_central)
              ? ' · ' + (escaladas ?? datos?.guardias_central) + ' a Central'
              : ''}
          </button>
        )}
        <button onClick={() => buscar({})}>
          <Search />
          Búsqueda avanzada
        </button>
        {central && (
          <button onClick={() => mostrar('gerencia')}>
            <Gauge />
            Tablero ejecutivo
          </button>
        )}
        {!operador && (
          <button onClick={() => mostrar('seguimiento')}>
            <ListChecks />
            Seguimiento
            {datos?.seguimiento && <span>{datos.seguimiento.activas} activas</span>}
          </button>
        )}
        {!operador && !!datos?.seguimiento?.proximos && (
          <small>{datos.seguimiento.proximos} por vencer en 15 min</small>
        )}
        {!operador && (
          <button onClick={() => mostrar('analisis')}>
            <BarChart2 />
            Análisis e informes
          </button>
        )}
        {!operador && (
          <button onClick={() => mostrar('comunicaciones')}>
            <Send />
            Comunicaciones
          </button>
        )}
        {!!cat.publicar?.length && (
          <button onClick={() => mostrar('formatos')}>
            <ClipboardList />
            Formatos
          </button>
        )}
        <button
          onClick={() => {
            ver(false);
            pagina(0);
            mostrar('avisos');
          }}
        >
          <Bell />
          Avisos <span aria-live="polite">{datos?.pendientes ?? '—'}</span>
        </button>
        {datos?.items.some((a) => a.urgente && !a.leido) && <small>Hay avisos urgentes pendientes</small>}
      </div>
      {vista && (
        <dialog
          ref={ref}
          aria-label={titulos[vista]}
          onClose={() => mostrar(undefined)}
          className={'ss4-' + vista}
        >
          <header>
            <h2>{titulos[vista]}</h2>
            <button autoFocus onClick={() => ref.current?.close()}>
              <X />
              Cerrar
            </button>
          </header>
          {vista === 'relevos' ? (
            <Suspense fallback={<p>Cargando guardias…</p>}>
              <Relevos
                cat={cat}
                base={base}
                central={!!central}
                version={guardias?.version}
                pendientes={pendientes}
                abrir={(caso, id) => {
                  mostrar(undefined);
                  abrir(caso, id);
                }}
              />
            </Suspense>
          ) : vista === 'historico' ? (
            <Suspense fallback={<p>Cargando historial…</p>}>
              <Historico
                cat={cat}
                base={base}
                evento={evento}
                inicial={inicial}
                operador={operador}
                abrir={(caso, id) => {
                  mostrar(undefined);
                  abrir(caso, id);
                }}
              />
            </Suspense>
          ) : vista === 'gerencia' ? (
            <Suspense fallback={<p>Cargando indicadores…</p>}>
              <Gerencia buscar={buscar} cat={cat} evento={evento} />
            </Suspense>
          ) : vista === 'seguimiento' ? (
            <Seguimiento
              base={base}
              cat={cat}
              central={!!central}
              evento={evento}
              abrir={(caso, id) => {
                mostrar(undefined);
                abrir(caso, id);
              }}
            />
          ) : vista === 'comunicaciones' ? (
            <Comunicaciones base={base} cat={cat} central={!!central} />
          ) : vista === 'formatos' ? (
            <Formatos cat={cat} />
          ) : vista === 'analisis' ? (
            <Suspense fallback={<p>Cargando análisis…</p>}>
              <Analisis buscar={buscar} base={base} cat={cat} />
            </Suspense>
          ) : (
            <>
              <div className="ss4-linea">
                <b>{datos?.pendientes ?? '—'} sin leer</b>
                <button
                  onClick={() => {
                    ver(!todos);
                    pagina(0);
                  }}
                >
                  {todos ? 'Solo pendientes' : 'Ver todos'}
                </button>
              </div>
              {error && <p role="alert">{error}</p>}
              {q.error ? (
                <p role="alert">{mensaje(q.error)}</p>
              ) : !datos ? (
                <p>Consultando avisos…</p>
              ) : !datos.items.length ? (
                <p>No hay avisos en esta página.</p>
              ) : (
                datos.items.map((a) => (
                  <article key={a.id} className={'ss4-linea ' + (a.urgente ? 'ss4-urgente' : '')}>
                    <div>
                      <b>{hitos[a.accion] ?? nombres[a.accion] ?? a.accion}</b>
                      <small>
                        {a.codigo} · {nombre(cat.territorios, a.territorio_id)} · {fecha(a.fecha)}
                      </small>
                      {hitos[a.accion] && <small>Escalamiento automático a supervisión y Central</small>}
                    </div>
                    <button
                      onClick={() => {
                        mostrar(undefined);
                        abrir(!!a.caso_id, a.caso_id ?? a.hallazgo_id!);
                      }}
                    >
                      Consultar
                    </button>
                    {!a.leido && (
                      <button disabled={ocupado} onClick={() => leer(a)}>
                        Marcar leído
                      </button>
                    )}
                  </article>
                ))
              )}
              {(pag > 0 || datos?.hay_mas) && (
                <div className="ss4-linea">
                  <button disabled={!pag} onClick={() => pagina(pag - 1)}>
                    Anterior
                  </button>
                  {pag + 1}
                  <button disabled={!datos?.hay_mas} onClick={() => pagina(pag + 1)}>
                    Siguiente
                  </button>
                </div>
              )}
            </>
          )}
        </dialog>
      )}
    </div>
  );
}
