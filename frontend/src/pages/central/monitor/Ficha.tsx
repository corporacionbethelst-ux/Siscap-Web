import Coincidencias from '../../sala/gestion/Coincidencias';
import { Valores } from '../../sala/gestion/Formatos';
import { useEffect, useRef, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { AlertTriangle, X } from 'lucide-react';
import { api } from '../../../services/api';
import {
  corto,
  fecha,
  mensaje,
  nombre,
  nombres,
  uuid,
  type Hallazgo,
  type Expediente,
} from '../../../services/gestionSala';
import { Galeria } from '../../sala/gestion/Fotos';
import { Cronologia } from '../../sala/gestion/Comun';
import { SS, type Tablero } from './useMonitor';

export type Seleccion = { tipo: 'casos' | 'hallazgos'; id: string };
type Reporte = Hallazgo & { autor_id: number; nombres: Record<number, string> };
type Detalle = Reporte | Expediente;

function Escalar({ caso, actualizar }: { caso: Expediente; actualizar: () => void }) {
  const [motivo, escribir] = useState('');
  const [error, fallo] = useState('');
  const [ocupado, enviando] = useState(false);
  const [listo, confirmar] = useState(false);
  const envio = useRef({ motivo: '', clave: '' });
  return (
    <form
      className="ms-escalar"
      onSubmit={async (e) => {
        e.preventDefault();
        const texto = motivo.trim();
        if (!texto || ocupado) return;
        if (envio.current.motivo !== texto) envio.current = { motivo: texto, clave: uuid() };
        enviando(true);
        fallo('');
        try {
          await api.post(SS + '/casos/' + caso.id + '/escalar', envio.current, { timeout: 12000 });
          envio.current = { motivo: '', clave: '' };
          escribir('');
          confirmar(true);
          actualizar();
        } catch (err) {
          fallo(mensaje(err));
        } finally {
          enviando(false);
        }
      }}
    >
      <h3>
        <AlertTriangle />
        Escalar a Sala
      </h3>
      <p>
        La solicitud quedará registrada en el historial y avisará a supervisión. El estado y el responsable se
        mantienen.
      </p>
      <label>
        Motivo del escalamiento
        <textarea
          disabled={ocupado}
          value={motivo}
          required
          maxLength={500}
          onChange={(e) => {
            escribir(e.target.value);
            confirmar(false);
            fallo('');
          }}
        />
      </label>
      {error && <p role="alert">{error}</p>}
      {listo && <p role="status">Solicitud registrada en Sala.</p>}
      <button className="btn principal" disabled={ocupado || !motivo.trim()}>
        {ocupado ? 'Enviando…' : 'Enviar solicitud'}
      </button>
    </form>
  );
}

function Relato({ h, personas }: { h: Hallazgo & { autor_id?: number }; personas: Record<number, string> }) {
  return (
    <article>
      <h3>
        {corto(h.id)} · {nombres[h.prioridad]}
      </h3>
      <small>
        {h.autor_id && personas[h.autor_id]} · Recibido {fecha(h.recibido)} · Observado {fecha(h.observado)}
      </small>
      <p>{h.relato}</p>
      <p>
        <b>Lugar</b> · {h.ubicacion}
      </p>
      {h.latitud != null && (
        <p>
          GPS · {h.latitud}, {h.longitud}
          {h.precision_m != null && ' ± ' + Math.ceil(h.precision_m) + ' m'}
        </p>
      )}
      <Galeria central datos={h} />
    </article>
  );
}

export default function Ficha({
  seleccion,
  abrir,
  panel,
}: {
  seleccion: Seleccion;
  abrir: (s?: Seleccion) => void;
  panel: Pick<Tablero, 'alcance'>;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const url = SS + '/' + seleccion.tipo + '/' + seleccion.id;
  const {
    data: x,
    error,
    refetch,
  } = useQuery({
    queryKey: ['monitor-ss', url, panel.alcance.territorios],
    queryFn: async ({ signal }) => (await api.get<Detalle>(url, { signal, timeout: 12000 })).data,
    retry: false,
    gcTime: 0,
    refetchOnWindowFocus: true,
    refetchInterval: 30000,
  });
  const anterior = useRef(panel);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  useEffect(() => {
    if (anterior.current !== panel) {
      anterior.current = panel;
      void refetch({ cancelRefetch: false });
    }
  }, [panel, refetch]);
  const zona = panel.alcance.territorios.find((z) => z.id === x?.territorio_id);
  const caso = x && 'ciclos' in x ? x : null;
  const responsable = caso?.asignaciones.find((a) => !a.fin);
  return (
    <dialog
      className="ms-ficha"
      ref={ref}
      aria-label="Detalle de Sala"
      onClose={(e) => {
        if (e.currentTarget === e.target) abrir();
      }}
    >
      <header>
        <h2>{error ? 'Detalle de Sala' : (caso?.codigo ?? 'Detalle de Sala')}</h2>
        <button className="btn" autoFocus onClick={() => ref.current?.close()}>
          <X />
          Cerrar
        </button>
      </header>
      {error ? (
        <>
          <p role="alert">{mensaje(error)}</p>
          <button className="btn" onClick={() => void refetch()}>
            Reintentar
          </button>
        </>
      ) : !x ? (
        <p>Consultando el registro…</p>
      ) : !zona ? (
        <p>Territorio sin acceso.</p>
      ) : (
        <>
          <div className="ms-datos">
            <h2>{caso?.titulo ?? nombre(panel.alcance.tipos, x.tipo_id)}</h2>
            <p>
              {zona.nombre} · {nombres[x.estado]} · Prioridad {nombres[x.prioridad]}
            </p>
            {caso && (
              <small>
                {nombre(panel.alcance.tipos, x.tipo_id)} ·{' '}
                {caso.estado === 'cerrado'
                  ? 'Finalizado'
                  : responsable
                    ? caso.nombres[responsable.responsable_id]
                    : 'Sin asignar'}
              </small>
            )}
          </div>
          {'ciclos' in x ? (
            <>
              {zona.escalar && x.estado !== 'cerrado' && (
                <Escalar caso={x} actualizar={() => void refetch()} />
              )}
              <h2>Seguimiento</h2>
              {[...x.ciclos].reverse().map((c) => (
                <article key={c.id}>
                  <h3>
                    Ciclo {c.numero} · {fecha(c.inicio)}
                  </h3>
                  <dl>
                    {[
                      ['Primera atención', c.primera_atencion, c.limite_atencion],
                      ['Resolución', c.resolucion, c.limite_resolucion],
                      ['Cierre', c.cierre],
                    ].map(([label, dato, fin]) => (
                      <div key={label}>
                        <dt>{label}</dt>
                        <dd>
                          {dato ? fecha(dato) : 'Pendiente'}
                          {fin && <small>Plazo · {fecha(fin)}</small>}
                        </dd>
                      </div>
                    ))}
                  </dl>
                  {x.asignaciones
                    .filter((a) => a.ciclo_id === c.id)
                    .map((a, i) => (
                      <small key={i}>
                        {x.nombres[a.responsable_id]} ·{' '}
                        {a.aceptada ? 'Aceptó el ' + fecha(a.aceptada) : 'Sin aceptación'}
                        {a.fin && ' · Fin ' + fecha(a.fin)}
                      </small>
                    ))}
                  {x.respuestas
                    .filter((r) => r.ciclo_id === c.id)
                    .map((r) => (
                      <div className="ms-respuesta" key={r.id}>
                        <b>
                          {x.nombres[r.autor_id]} · Formato v{r.version}
                        </b>
                        <small>{fecha(r.fecha)}</small>
                        <p>
                          <b>Actuación</b> · {r.contenido.actuacion}
                        </p>
                        <p>
                          <b>Resultado</b> · {r.contenido.resultado}
                        </p>
                        <p>
                          <b>Observaciones</b> · {r.contenido.observaciones}
                        </p>
                        <Valores respuesta={r} />
                        <Galeria datos={r} central />
                      </div>
                    ))}
                </article>
              ))}
              <h2>Hallazgos vinculados · {x.hallazgos.length}</h2>
              {x.hallazgos.map((h) => (
                <Relato key={h.id} h={h} personas={x.nombres} />
              ))}
            </>
          ) : (
            <>
              <Relato h={x} personas={x.nombres} />
              {x.estado === 'pendiente' && (
                <Coincidencias
                  id={x.id}
                  central
                  abrir={(caso, id) => abrir({ tipo: caso ? 'casos' : 'hallazgos', id })}
                />
              )}
              {x.limite_atencion && <p>Plazo de primera atención · {fecha(x.limite_atencion)}</p>}
              {x.caso_id && (
                <button className="btn" onClick={() => abrir({ tipo: 'casos', id: x.caso_id! })}>
                  Ver expediente
                </button>
              )}
            </>
          )}
          <Cronologia lista={[...(x.historial ?? [])].reverse()} personas={x.nombres} />
        </>
      )}
    </dialog>
  );
}
