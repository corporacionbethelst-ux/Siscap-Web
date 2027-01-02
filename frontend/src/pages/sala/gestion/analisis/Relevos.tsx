import { useEffect, useRef, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowLeft, ArrowRight, CheckCircle2, ClipboardList, RefreshCw, ShieldAlert } from 'lucide-react';
import { api } from '../../../../services/api';
import { mensaje, nombre, nombres, uuid, type Catalogos, type Base } from '../../../../services/gestionSala';
import BalanceGuardias, { PlazoGuardia, inicial, type Tiempo } from './BalanceGuardias';
import ControlGuardias, { SeguimientoGuardia, type Hito } from './ControlGuardias';
import './relevos.css';

type Totales = {
  casos: number;
  hallazgos: number;
  criticos: number;
  vencidos: number;
  solicitudes: number;
  sin_acuse: number;
};
type Fila = Omit<Base, 'territorio_id'> & {
  caso: boolean;
  codigo: string;
  revision: number | null;
  hito: string;
  limite: string | null;
  vencido: boolean;
  solicitudes: number;
  sin_acuse: number;
};
type Parte = { version: string; totales: Totales; items: Fila[] };
type Registro = {
  tiempo?: Tiempo;
  id: string;
  territorio_id: string;
  saliente: string;
  entrante: string | null;
  entrega: string;
  recepcion: string | null;
  puede_recibir: boolean;
  totales: Totales;
};
type Detalle = Registro & {
  hitos?: Hito[];
  puede_verificar?: boolean;
  nota: string;
  respuesta: string | null;
  parte: Parte;
  comparacion: Parte;
};
type Historial = { items: Registro[]; hay_mas: boolean };
type Props = {
  cat: Catalogos;
  base: string;
  central: boolean;
  version?: number;
  pendientes?: boolean;
  abrir: (caso: boolean, id: string) => void;
};
const reloj = new Intl.DateTimeFormat('es-VE', {
  timeZone: 'America/Caracas',
  dateStyle: 'medium',
  timeStyle: 'short',
  hour12: false,
});
const hora = (f: string) => reloj.format(new Date(f));
const codigo = (id: string) => 'RG-' + id.slice(0, 8).toUpperCase();

function TotalesParte({ t }: { t: Totales }) {
  return (
    <div className="ss9-totales">
      <div>
        <b>{t.hallazgos}</b>Por verificar
      </div>
      <div>
        <b>{t.casos}</b>Casos abiertos
      </div>
      <div className={t.criticos ? 'riesgo' : ''}>
        <b>{t.criticos}</b>Críticos
      </div>
      <div className={t.vencidos ? 'riesgo' : ''}>
        <b>{t.vencidos}</b>Vencidos
      </div>
      <div>
        <b>{t.solicitudes}</b>Solicitudes de Central<small>{t.sin_acuse} sin acuse</small>
      </div>
    </div>
  );
}

function Contenido({
  parte,
  cat,
  abrir,
  original,
}: { parte: Parte; original?: Parte } & Pick<Props, 'cat' | 'abrir'>) {
  const anteriores = new Map(original?.items.map((x) => [x.id, x]));
  const presentes = new Set(parte.items.map((x) => x.id));
  const retirados = original?.items.filter((x) => !presentes.has(x.id)) ?? [];
  return (
    <>
      <TotalesParte t={parte.totales} />
      {!parte.items.length && (
        <div className="ss4-panel">Sin hallazgos pendientes ni casos abiertos en este corte.</div>
      )}
      <div className="ss9-filas">
        {parte.items.map((x) => {
          const antes = anteriores.get(x.id);
          const cambio = !original
            ? ''
            : !antes
              ? 'Nuevo'
              : antes.revision !== x.revision || antes.vencido !== x.vencido
                ? 'Actualizado'
                : '';
          return (
            <article key={x.id} className={x.prioridad === 'critica' || x.vencido ? 'alerta' : ''}>
              <div>
                <strong>{x.codigo}</strong>
                {cambio && <em>{cambio}</em>}
                <small>{nombre(cat.tipos, x.tipo_id)}</small>
              </div>
              <div>
                <b>{nombres[x.prioridad]}</b>
                <small>{nombres[x.estado]}</small>
              </div>
              <div>
                <b>{x.hito}</b>
                <small>
                  {x.vencido && <strong>Vencido · </strong>}
                  {x.limite ? hora(x.limite) : 'Sin plazo activo'}
                </small>
                {x.solicitudes > 0 && (
                  <small>
                    Central · {x.solicitudes} por responder · {x.sin_acuse} sin acuse
                  </small>
                )}
              </div>
              <button onClick={() => abrir(x.caso, x.id)}>
                {x.caso ? 'Ver caso' : 'Ver hallazgo'}
                <ArrowRight />
              </button>
            </article>
          );
        })}
        {retirados.length > 0 && (
          <div className="ss4-panel">
            <b>Salieron de la lista de pendientes</b>
            <div className="ss4-linea">
              {retirados.map((x) => (
                <button key={x.id} onClick={() => abrir(x.caso, x.id)}>
                  {x.codigo}
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    </>
  );
}

function Confirmar({
  parte,
  tid,
  rid,
  tarde,
  hecho,
  recargar,
}: {
  parte: Parte;
  tid: string;
  rid?: string;
  tarde?: boolean;
  hecho: (id: string) => void;
  recargar: () => void;
}) {
  const [nota, escribir] = useState('');
  const [revisado, marcar] = useState('');
  const [error, fallo] = useState('');
  const [ocupado, guardar] = useState(false);
  const previo = useRef({ firma: '', clave: '' });
  const revision = parte.version + (tarde ? '-demora' : '');
  const valido = revisado === revision && (tarde ? nota.trim().length >= 8 : !!rid || !!nota.trim());
  async function confirmar() {
    if (ocupado || !valido) return;
    guardar(true);
    fallo('');
    const ruta = '/api/ss/relevos' + (rid ? '/' + rid + '/recibir' : '');
    const payload = { version: parte.version, nota: nota.trim(), ...(!rid ? { territorio_id: tid } : {}) };
    const firma = JSON.stringify([ruta, payload]);
    if (firma !== previo.current.firma) previo.current = { firma, clave: uuid() };
    try {
      const res = await api.post<{ id: string }>(
        ruta,
        { ...payload, clave: previo.current.clave },
        { timeout: 20000 },
      );
      hecho(res.data.id);
    } catch (e) {
      fallo(mensaje(e));
      marcar('');
      recargar();
    } finally {
      guardar(false);
    }
  }
  return (
    <section className="ss4-panel ss9-accion">
      <label>
        {tarde
          ? 'Justificación de la demora (mínimo 8 caracteres)'
          : rid
            ? 'Observaciones de recepción (opcional)'
            : 'Novedades para la próxima guardia'}
        <textarea
          maxLength={500}
          rows={2}
          value={nota}
          disabled={ocupado}
          placeholder="Evita incluir datos personales o información reservada."
          onChange={(e) => escribir(e.target.value)}
        />
      </label>
      {error && <p role="alert">{error}</p>}
      <div className="ss4-linea">
        <label className="ss9-check">
          <input
            type="checkbox"
            disabled={ocupado}
            checked={revisado === revision}
            onChange={(e) => marcar(e.target.checked ? revision : '')}
          />
          Revisé el parte y las alertas
        </label>
        <button className="principal" disabled={ocupado || !valido} onClick={confirmar}>
          <CheckCircle2 />
          {ocupado ? 'Guardando…' : rid ? 'Confirmar recepción' : 'Entregar guardia'}
        </button>
      </div>
    </section>
  );
}

export default function Relevos({ cat, base, central, version, pendientes, abrir }: Props) {
  const [zona, elegir] = useState('');
  const [estado, filtrar] = useState(pendientes ? 'pendientes' : 'todos');
  const [control, mostrarControl] = useState(false);
  const [balance, mostrarBalance] = useState(false);
  const [filtro, seleccionar] = useState(() => inicial(''));
  const [offset, paginar] = useState(0);
  const [vista, ver] = useState('');
  const [listo, avisar] = useState('');
  const cache = useQueryClient();
  const raiz = useRef<HTMLDivElement>(null);
  const previa = vista === 'previa';
  const ruta =
    base +
    '/relevos' +
    (previa
      ? '/previa?territorio_id=' + zona
      : vista
        ? '/' + vista
        : '?estado=' + estado + '&offset=' + offset + (zona ? '&territorio_id=' + zona : ''));
  const q = useQuery({
    enabled: !control && (!balance || !!vista),
    queryKey: ['ss9', ruta, cat.territorios.map((t) => t.id)],
    queryFn: async ({ signal }) => {
      const opciones = { signal, timeout: 15000 };
      if (previa) return { parte: (await api.get<Parte>(ruta, opciones)).data };
      if (vista) return { detalle: (await api.get<Detalle>(ruta, opciones)).data };
      return { lista: (await api.get<Historial>(ruta, opciones)).data };
    },
    retry: false,
    gcTime: 0,
    refetchInterval: 5000,
  });
  const refrescar = q.refetch;
  const anterior = useRef(version);
  useEffect(() => {
    if ((!balance || vista) && version !== anterior.current) {
      anterior.current = version;
      void refrescar();
    }
  }, [version, refrescar, balance, vista]);
  function navegar(id: string, aviso = '') {
    ver(id);
    avisar(aviso);
    raiz.current?.closest('dialog')?.scrollTo?.(0, 0);
  }
  function hecho(id: string) {
    navegar(
      id,
      previa
        ? 'Guardia entregada. El parte original quedó registrado.'
        : 'Recepción confirmada. El relevo quedó registrado.',
    );
    void cache.invalidateQueries({ queryKey: ['ss9'] });
    void cache.invalidateQueries({ queryKey: ['ss4'] });
  }
  if (control)
    return (
      <ControlGuardias
        base={base}
        central={central}
        cat={cat}
        zona={zona}
        volver={() => mostrarControl(false)}
      />
    );
  if (balance && !vista)
    return (
      <div className="ss9" ref={raiz}>
        <BalanceGuardias
          base={base}
          cat={cat}
          version={version}
          f={filtro}
          set={seleccionar}
          volver={() => {
            mostrarBalance(false);
            navegar('');
          }}
          abrir={(id) => navegar(id)}
        />
      </div>
    );
  const datos = q.error ? undefined : q.data;
  const { lista, detalle: d, parte } = datos ?? {};
  const cambios = d && d.parte.version !== d.comparacion.version;
  return (
    <div className="ss4-contenido ss9" ref={raiz}>
      <div className="ss4-linea">
        {vista ? (
          <button onClick={() => navegar('')}>
            <ArrowLeft />
            {balance ? 'Volver a tiempos' : 'Historial'}
          </button>
        ) : (
          <>
            <label>
              Territorio
              <select
                value={zona}
                onChange={(e) => {
                  elegir(e.target.value);
                  paginar(0);
                }}
              >
                <option value="">Todos los autorizados</option>
                {cat.territorios.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.nombre}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Estado del relevo
              <select
                value={estado}
                onChange={(e) => {
                  filtrar(e.target.value);
                  paginar(0);
                }}
              >
                <option value="todos">Todos</option>
                <option value="pendientes">Por recibir</option>
                <option value="recibidos">Recibidos</option>
              </select>
            </label>
            <button
              onClick={() => {
                seleccionar(inicial(zona));
                mostrarBalance(true);
              }}
            >
              Tiempos e informes
            </button>
            <button onClick={() => mostrarControl(true)}>
              {central ? 'Informe mensual y plazos' : 'Informe mensual'}
            </button>
            {!central && (
              <button className="principal" disabled={!zona || !lista} onClick={() => navegar('previa')}>
                <ClipboardList />
                Preparar parte
              </button>
            )}
          </>
        )}
        <button disabled={q.isFetching} onClick={() => q.refetch()}>
          <RefreshCw />
          Actualizar
        </button>
        <small>Hora de Venezuela · {central ? 'Monitoreo de Central' : 'Supervisión de Sala'}</small>
      </div>
      {listo && <b role="status">{listo}</b>}
      {q.error ? <p role="alert">{mensaje(q.error)}</p> : !datos ? <p>Consultando guardias…</p> : null}
      {lista && (
        <>
          {!central && !zona && (
            <small>
              Selecciona un territorio para preparar la entrega. Debe recibirla otro supervisor autorizado.
            </small>
          )}
          {!lista.items.length && <div className="ss4-panel">No hay relevos para esta selección.</div>}
          {lista.items.map((r) => (
            <article className="ss9-registro" key={r.id}>
              <div>
                <strong>{nombre(cat.territorios, r.territorio_id)}</strong>
                <small>{codigo(r.id)}</small>
                <em className={r.recepcion ? '' : 'pendiente'}>{r.recepcion ? 'Recibido' : 'Por recibir'}</em>
              </div>
              <div>
                Entregó · {r.saliente}
                <small>{hora(r.entrega)}</small>
                {r.recepcion && (
                  <>
                    Recibió · {r.entrante}
                    <small>{hora(r.recepcion)}</small>
                  </>
                )}
              </div>
              <div>
                Casos · {r.totales.casos} / Hallazgos · {r.totales.hallazgos}
                <small>
                  Al entregar · {r.totales.criticos} {r.totales.criticos === 1 ? 'crítico' : 'críticos'} /{' '}
                  {r.totales.vencidos} {r.totales.vencidos === 1 ? 'vencido' : 'vencidos'}
                </small>
                <PlazoGuardia tiempo={r.tiempo} />
              </div>
              <button onClick={() => navegar(r.id)}>
                {r.puede_recibir ? 'Revisar y recibir' : 'Ver parte'}
                <ArrowRight />
              </button>
            </article>
          ))}
          {(lista.hay_mas || offset > 0) && (
            <div className="ss4-linea">
              <button disabled={!offset} onClick={() => paginar(offset - 10)}>
                Anterior
              </button>
              Página {offset / 10 + 1}
              <button disabled={!lista.hay_mas} onClick={() => paginar(offset + 10)}>
                Siguiente
              </button>
            </div>
          )}
        </>
      )}
      {parte && !central && (
        <>
          <div>
            <h3>Entrega · {nombre(cat.territorios, zona)}</h3>
            <small>
              Se conservarán estas novedades. Los plazos y responsables de los casos siguen vigentes.
            </small>
          </div>
          <Contenido parte={parte} cat={cat} abrir={abrir} />
          <Confirmar parte={parte} tid={zona} hecho={hecho} recargar={refrescar} />
        </>
      )}
      {d && (
        <>
          <section className="ss9-cabecera">
            <div>
              <h3>
                {nombre(cat.territorios, d.territorio_id)} · {codigo(d.id)}
              </h3>
              <b>Entrega · {d.saliente}</b>
              <small>{hora(d.entrega)}</small>
              <p>{d.nota}</p>
            </div>
            <div>
              {d.recepcion ? (
                <>
                  <b>Recepción · {d.entrante}</b>
                  <small>{hora(d.recepcion)}</small>
                  {d.tiempo?.estado === 'tarde' && <small>Justificación de la demora</small>}
                  <p>{d.respuesta || (d.tiempo?.estado === 'tarde' ? 'Sin nota histórica' : '')}</p>
                </>
              ) : (
                <>
                  <b>Por recibir</b>
                  <small>
                    {central
                      ? 'A la espera de Sala.'
                      : d.puede_recibir
                        ? 'Comprueba las novedades antes de recibir.'
                        : 'Debe confirmar un supervisor distinto.'}
                  </small>
                </>
              )}
            </div>
          </section>
          <PlazoGuardia tiempo={d.tiempo} />
          <SeguimientoGuardia
            key={d.id}
            id={d.id}
            base={base}
            hitos={d.hitos ?? []}
            tarde={d.tiempo?.estado === 'tarde'}
            central={central}
            verificar={!!d.puede_verificar}
            actualizar={() => void refrescar()}
          />
          {cambios && (
            <>
              <div className="ss4-linea">
                <ShieldAlert size={19} />
                <b>Hubo cambios desde la entrega</b>
              </div>
              <details>
                <summary>Consultar parte original</summary>
                <Contenido parte={d.parte} cat={cat} abrir={abrir} />
              </details>
            </>
          )}
          <b>
            {d.recepcion ? 'Situación al recibir' : 'Situación actual'}
            {!cambios && ' · Sin cambios desde la entrega'}
          </b>
          <Contenido parte={d.comparacion} original={d.parte} cat={cat} abrir={abrir} />
          {!central && d.puede_recibir && !d.recepcion && (
            <Confirmar
              parte={d.comparacion}
              tid={d.territorio_id}
              rid={d.id}
              tarde={d.tiempo?.estado === 'demora'}
              hecho={hecho}
              recargar={refrescar}
            />
          )}
        </>
      )}
    </div>
  );
}
