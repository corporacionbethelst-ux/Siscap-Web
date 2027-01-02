import { useState, type FormEvent } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ArrowLeft, FileText, Sheet, CheckCircle2 } from 'lucide-react';
import { api } from '../../../../services/api';
import { mensaje, uuid, type Catalogos } from '../../../../services/gestionSala';
import { fechaVE, porcentaje } from './Analisis';
import './controlGuardias.css';

type Regla = { minutos: number; adicional: number; revision: number; editable: boolean };
const etiquetas = {
  supervision: 'Aviso a supervisión',
  central: 'Escalamiento a Central',
  accion: 'Acción correctiva',
  verificacion: 'Verificación de Central',
};
export type Hito = { etapa: keyof typeof etiquetas; fecha: string; actor?: string; texto?: string };
type Indicadores = {
  total: number;
  recibidos: number;
  escalados: number;
  tarde: number;
  acciones: number;
  verificadas: number;
  cumplimiento: number | null;
};
type Informe = {
  total: Indicadores;
  reincidencias: number;
  exportar: boolean;
  territorios: (Indicadores & { id: string; nombre: string; reincidencias: number })[];
};

function useGuardar() {
  const [ocupado, esperar] = useState(false);
  const [error, fallo] = useState('');
  async function enviar(ruta: string, datos: object, actualizar: () => void) {
    if (ocupado) return;
    esperar(true);
    fallo('');
    try {
      await api.post(ruta, { ...datos, clave: uuid() });
      actualizar();
    } catch (e) {
      fallo(mensaje(e));
    } finally {
      esperar(false);
    }
  }
  return { ocupado, error, enviar };
}

export function SeguimientoGuardia({
  hitos,
  base,
  id,
  central,
  verificar,
  tarde,
  actualizar,
}: {
  hitos: Hito[];
  base: string;
  id: string;
  central: boolean;
  verificar: boolean;
  tarde: boolean;
  actualizar: () => void;
}) {
  const { ocupado, error, enviar } = useGuardar();
  const [texto, escribir] = useState('');
  const aplicada = hitos.some((h) => h.etapa === 'accion');
  const cerrada = hitos.some((h) => h.etapa === 'verificacion');
  const editable = tarde && !cerrada && (central ? aplicada && verificar : !aplicada);
  if (!tarde && !hitos.length) return null;
  return (
    <section className="ss4-panel ss11">
      <div className="ss4-linea">
        <h3>Seguimiento de la demora</h3>
        {tarde && (
          <em className={cerrada ? '' : 'pendiente'}>
            {cerrada ? 'Verificada' : aplicada ? 'Por verificar en Central' : 'Sin acción correctiva'}
          </em>
        )}
      </div>
      {hitos.map((h) => (
        <div className="ss11-hito" key={h.etapa}>
          <b>{etiquetas[h.etapa]}</b>
          <small>
            {new Date(h.fecha).toLocaleString('es-VE', { timeZone: 'America/Caracas' })}
            {h.actor ? ' · ' + h.actor : ''}
          </small>
          {h.texto && <p>{h.texto}</p>}
        </div>
      ))}
      {editable && (
        <>
          <label>
            {central ? 'Resultado de la verificación' : 'Acción correctiva realizada'}
            <textarea
              rows={2}
              value={texto}
              disabled={ocupado}
              onChange={(e) => escribir(e.target.value)}
              maxLength={500}
              placeholder="Describe la medida y su resultado. Mínimo 8 caracteres. Evita datos personales."
            />
          </label>
          <button
            className="principal"
            disabled={ocupado || texto.trim().length < 8}
            onClick={() =>
              enviar(
                base + '/relevos/' + id + (central ? '/verificar' : '/accion'),
                { texto: texto.trim() },
                actualizar,
              )
            }
          >
            <CheckCircle2 />
            {central ? 'Verificar acción' : 'Registrar acción'}
          </button>
        </>
      )}
      {error && <p role="alert">{error}</p>}
    </section>
  );
}

function Plazos({ ruta, tid }: { ruta: string; tid: string }) {
  const { ocupado, error, enviar } = useGuardar();
  const [listo, avisar] = useState(false);
  const q = useQuery({
    queryKey: ['ss11', ruta, tid],
    queryFn: async ({ signal }) =>
      (await api.get<Regla>(ruta + '/regla', { params: { territorio_id: tid }, signal })).data,
    gcTime: 0,
    retry: false,
  });
  if (q.error) return <p role="alert">{mensaje(q.error)}</p>;
  const r = q.data;
  if (!r) return <p>Consultando la regla…</p>;
  function guardar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    avisar(false);
    const datos = new FormData(e.currentTarget);
    void enviar(
      ruta + '/regla',
      {
        territorio_id: tid,
        revision: r?.revision,
        minutos: Number(datos.get('minutos')),
        adicional: Number(datos.get('adicional')),
        razon: datos.get('razon'),
      },
      () => {
        avisar(true);
        void q.refetch();
      },
    );
  }
  return (
    <section className="ss4-panel ss11">
      <h3>Plazos del territorio</h3>
      <p>
        Supervisión recibe el aviso al superar {r.minutos} min. Central interviene a los{' '}
        {r.minutos + r.adicional} min desde la entrega.
      </p>
      {r.editable ? (
        <form className="ss4-linea" key={r.revision} onSubmit={guardar} onChange={() => avisar(false)}>
          <label>
            Recepción (min)
            <input type="number" name="minutos" min={6} max={1440} required defaultValue={r.minutos} />
          </label>
          <label>
            Espera adicional (min)
            <input type="number" name="adicional" min={1} max={1440} required defaultValue={r.adicional} />
          </label>
          <label>
            Motivo del cambio
            <input name="razon" minLength={8} maxLength={500} required />
          </label>
          <button disabled={ocupado || q.isFetching} className="principal">
            Guardar plazos
          </button>
        </form>
      ) : (
        <small>Se necesita el permiso de escalamiento para cambiar la regla.</small>
      )}
      <small>Los cambios solo afectan a las próximas entregas.</small>
      {listo && <b role="status">Plazos guardados.</b>}
      {error && <p role="alert">{error}</p>}
    </section>
  );
}

export default function ControlGuardias({
  base,
  cat,
  zona,
  central,
  volver,
}: {
  base: string;
  cat: Catalogos;
  zona: string;
  central: boolean;
  volver: () => void;
}) {
  const [tid, elegir] = useState(zona);
  const hoy = fechaVE();
  const [mes, cambiar] = useState(hoy.slice(0, 7));
  const anterior = fechaVE(Number(hoy.slice(8))).slice(0, 7);
  const [ocupado, esperar] = useState(false);
  const [error, fallo] = useState('');
  const ruta = base + '/relevos';
  const params = { mes: mes + '-01', territorio_id: tid || undefined };
  const valido = /^\d{4}-(0[1-9]|1[0-2])$/.test(mes) && mes >= '1900-01' && mes <= '9998-12';
  const q = useQuery({
    queryKey: ['ss11', ruta, mes, tid, cat.territorios.map((t) => t.id)],
    queryFn: async ({ signal }) => (await api.get<Informe>(ruta + '/mensual', { params, signal })).data,
    enabled: valido,
    refetchInterval: 15000,
    gcTime: 0,
    retry: false,
  });
  const d = valido && !q.error ? q.data : undefined;
  async function descargar(formato: 'pdf' | 'xlsx') {
    if (!d?.exportar || ocupado) return;
    esperar(true);
    fallo('');
    try {
      const res = await api.get<Blob>(ruta + '/mensual', {
        params: { ...params, formato },
        responseType: 'blob',
        timeout: 60000,
      });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(res.data);
      a.download = 'Guardias-' + mes + '.' + formato;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 10000);
    } catch {
      fallo('No se pudo descargar. Comprueba tus permisos e inténtalo otra vez.');
    } finally {
      esperar(false);
    }
  }
  return (
    <div className="ss4-contenido ss9 ss11">
      <div className="ss4-linea">
        <button onClick={volver}>
          <ArrowLeft />
          Historial
        </button>
        <label>
          Mes de entrega
          <input
            type="month"
            min="1900-01"
            max="9998-12"
            value={mes}
            onChange={(e) => cambiar(e.target.value)}
          />
        </label>
        <button onClick={() => cambiar(anterior)}>Mes anterior</button>
        <label>
          Territorio
          <select value={tid} onChange={(e) => elegir(e.target.value)}>
            <option value="">Todos los autorizados</option>
            {cat.territorios.map((t) => (
              <option value={t.id} key={t.id}>
                {t.nombre}
              </option>
            ))}
          </select>
        </label>
        {d?.exportar && (
          <>
            <button disabled={ocupado} onClick={() => descargar('pdf')}>
              <FileText />
              PDF mensual
            </button>
            <button disabled={ocupado} onClick={() => descargar('xlsx')}>
              <Sheet />
              Excel mensual
            </button>
          </>
        )}
      </div>
      {central &&
        (tid ? (
          <Plazos key={tid} ruta={ruta} tid={tid} />
        ) : (
          <small>Selecciona un territorio para consultar o ajustar sus plazos.</small>
        ))}
      {error && <p role="alert">{error}</p>}
      {!valido ? (
        <p>Selecciona un mes válido.</p>
      ) : q.error ? (
        <p role="alert">{mensaje(q.error)}</p>
      ) : !d ? (
        <p>Consultando el mes…</p>
      ) : (
        <>
          <h3>Cumplimiento mensual · {mes}</h3>
          <div className="ss9-totales">
            <div>
              <b>{porcentaje(d.total.cumplimiento)}</b>A tiempo
            </div>
            <div>
              <b>
                {d.total.recibidos} / {d.total.total}
              </b>
              Recibidas / entregadas
            </div>
            <div>
              <b>{d.total.escalados}</b>A Central
            </div>
            <div className={d.reincidencias ? 'riesgo' : ''}>
              <b>{d.reincidencias}</b>Reincidencias
            </div>
            <div>
              <b>
                {d.total.verificadas} / {d.total.tarde}
              </b>
              Verificadas / tardías
            </div>
          </div>
          <small>
            Se cuenta una reincidencia por cada recepción tardía a partir de la segunda en el mismo territorio
            y mes. El nivel Central incluye pendientes. Hora de Venezuela.
          </small>
          {d.territorios.map((z) => (
            <article key={z.id} className={z.reincidencias ? 'alerta' : ''}>
              <div>
                <strong>{z.nombre}</strong>
                <small>
                  {z.recibidos} {z.recibidos === 1 ? 'recibida' : 'recibidas'} de {z.total}
                </small>
              </div>
              <div>
                <b>{porcentaje(z.cumplimiento)} a tiempo</b>
                <small>{z.escalados} a Central</small>
              </div>
              <div>
                {z.tarde} {z.tarde === 1 ? 'tardía' : 'tardías'}
                <small>
                  {z.reincidencias} {z.reincidencias === 1 ? 'reincidencia' : 'reincidencias'}
                </small>
              </div>
              <div>
                {z.tarde - z.acciones} sin acción
                <small>
                  {z.acciones - z.verificadas} por verificar · {z.verificadas}{' '}
                  {z.verificadas === 1 ? 'verificada' : 'verificadas'}
                </small>
              </div>
            </article>
          ))}
          <small>
            Para revisar una demora, abre su parte en Tiempos e informes. En Comunicaciones puedes programar
            el informe del mes anterior.
          </small>
        </>
      )}
    </div>
  );
}
