import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Mail, MessageCircle, RefreshCw, CalendarClock } from 'lucide-react';
import { api } from '../../../../services/api';
import { mensaje, nombre, type Catalogos } from '../../../../services/gestionSala';
import './ss5.css';

const reloj = new Intl.DateTimeFormat('es-VE', {
  timeZone: 'America/Caracas',
  dateStyle: 'medium',
  timeStyle: 'short',
  hour12: false,
});
const fecha = (valor: string) => reloj.format(new Date(valor));
const canales = { correo: 'Correo electrónico', whatsapp: 'WhatsApp' };
const avisos = { urgentes: 'Críticos y vencimientos', todos: 'Todos los avisos', ninguno: 'Sin avisos' };
const dias = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo'];
const estados: Record<string, string> = {
  pendiente: 'En cola',
  procesando: 'En proceso',
  simulado: 'Simulado',
  aceptado: 'Aceptado',
  entregado: 'Entregado',
  leido: 'Leído',
  incierto: 'Por revisar',
  fallido: 'Fallido',
  cancelado: 'Cancelado',
  reintento: 'Reintento',
};
type Canal = keyof typeof canales;
type Plan = {
  id: string;
  territorio_id: string;
  canal: Canal;
  avisos: keyof typeof avisos;
  frecuencia: string;
  guardias?: boolean;
  hora: string;
  dia: number;
  formato: string;
  modo: string;
};
type Envio = {
  id: string;
  creada: string;
  canal: Canal;
  estado: string;
  propio: boolean;
  resumen: string;
  siguiente?: string;
  registro: { fecha: string; estado: string; bytes_adjunto?: number; manual?: boolean }[];
};
type Datos = {
  territorios: string[];
  exportar: string[];
  modo: string;
  destinos: Record<Canal, string | null>;
  suscripciones: Plan[];
  envios: Envio[];
  hay_mas: boolean;
};

export default function Comunicaciones({
  base,
  cat,
  central,
}: {
  base: string;
  cat: Catalogos;
  central: boolean;
}) {
  const ruta = base + '/comunicaciones';
  const [pagina, paginar] = useState(0);
  const [fallos, filtrar] = useState(false);
  const [zona, elegir] = useState('');
  const [canal, cambiar] = useState<Canal>('correo');
  const [frecuencia, programar] = useState('nunca');
  const [ocupado, esperar] = useState(false);
  const [error, fallo] = useState('');
  const [exito, informar] = useState('');
  const q = useQuery({
    queryKey: ['ss5', ruta, pagina, fallos],
    queryFn: async ({ signal }) =>
      (await api.get<Datos>(ruta, { params: { offset: pagina * 20, incidencias: fallos }, signal })).data,
    refetchInterval: 5000,
    gcTime: 0,
    retry: false,
  });
  async function enviar(accion: string, datos: object, confirmacion: string) {
    esperar(true);
    fallo('');
    informar('');
    try {
      await api.post(ruta + accion, datos);
      informar(confirmacion);
      await q.refetch();
      return true;
    } catch (e) {
      fallo(mensaje(e));
      return false;
    } finally {
      esperar(false);
    }
  }
  if (q.error) return <p role="alert">{mensaje(q.error)}</p>;
  if (!q.data) return <p>Consultando comunicaciones…</p>;
  const d = q.data;
  const zonas = cat.territorios.filter((t) => d.territorios.includes(t.id));
  const tid = zonas.find((t) => t.id === zona)?.id ?? zonas[0]?.id ?? '';
  const exportable = d.exportar.includes(tid);
  const activo = d.modo !== 'apagado';
  const existe = d.suscripciones.some((p) => p.canal === canal && p.territorio_id === tid);
  return (
    <div className="ss4-contenido ss5">
      <div className="ss4-linea ss5-modo">
        <b>
          {d.modo === 'simulado'
            ? 'Simulación local · Sin envíos externos'
            : activo
              ? 'Envíos reales habilitados'
              : 'Envíos externos desactivados'}
        </b>
        <span>Hora de Venezuela · UTC−4</span>
      </div>
      {!zonas.length ? (
        <p>Necesita el permiso de comunicaciones en un territorio. Solicítelo al administrador de Central.</p>
      ) : (
        <>
          <div className="ss5-grid">
            {activo && (
              <form
                key={tid + canal}
                onSubmit={async (e) => {
                  e.preventDefault();
                  const form = e.currentTarget;
                  const datos = Object.fromEntries(new FormData(form));
                  if (
                    datos.guardias !== 'true' &&
                    datos.avisos === 'ninguno' &&
                    datos.frecuencia === 'nunca'
                  ) {
                    informar('');
                    fallo('Seleccione avisos inmediatos o un informe programado.');
                    return;
                  }
                  const ok = await enviar(
                    '',
                    {
                      ...datos,
                      guardias: datos.guardias === 'true',
                      canal,
                      territorio_id: tid,
                      consentimiento: true,
                      dia: Number(datos.dia ?? 0),
                    },
                    'Suscripción activada.',
                  );
                  if (ok) {
                    form.reset();
                    programar('nunca');
                  }
                }}
              >
                <h3>Nueva suscripción</h3>
                <div className="ss5-campos">
                  <label>
                    Territorio
                    <select
                      value={tid}
                      onChange={(e) => {
                        elegir(e.target.value);
                        programar('nunca');
                      }}
                    >
                      {zonas.map((t) => (
                        <option key={t.id} value={t.id}>
                          {t.nombre}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Canal
                    <select value={canal} onChange={(e) => cambiar(e.target.value as Canal)}>
                      <option value="correo">Correo electrónico</option>
                      <option value="whatsapp">WhatsApp</option>
                    </select>
                  </label>
                  <label>
                    Avisos de casos y hallazgos
                    <select name="avisos">
                      {Object.entries(avisos).map(([k, v]) => (
                        <option key={k} value={k}>
                          {v}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Demoras de guardia
                    <select name="guardias">
                      <option value="false">Sin avisos de guardia</option>
                      <option value="true">
                        {central ? 'Al escalar a Central' : 'Al superar el plazo de Sala'}
                      </option>
                    </select>
                  </label>
                  <label>
                    Informe programado
                    <select
                      name="frecuencia"
                      value={exportable ? frecuencia : 'nunca'}
                      onChange={(e) => programar(e.target.value)}
                    >
                      <option value="nunca">Sin informe</option>
                      {exportable && (
                        <>
                          <option value="diario">Diario</option>
                          <option value="semanal">Semanal</option>
                          <option value="mensual">Mensual de guardias</option>
                        </>
                      )}
                    </select>
                  </label>
                  {exportable && frecuencia !== 'nunca' && (
                    <>
                      {frecuencia === 'semanal' && (
                        <label>
                          Día de envío
                          <select name="dia">
                            {dias.map((n, i) => (
                              <option key={n} value={i}>
                                {n}
                              </option>
                            ))}
                          </select>
                        </label>
                      )}
                      <label>
                        Hora de envío
                        <input type="time" name="hora" required defaultValue="07:00" />
                      </label>
                      <label>
                        Formato
                        <select name="formato">
                          <option value="pdf">PDF</option>
                          {canal === 'correo' && <option value="xlsx">Excel</option>}
                        </select>
                      </label>
                    </>
                  )}
                </div>
                {!exportable ? (
                  <p>Programar informes requiere permiso de exportación.</p>
                ) : (
                  frecuencia !== 'nunca' && (
                    <p>
                      {frecuencia === 'mensual'
                        ? 'Se enviará el día 1 con el cumplimiento de guardias del mes anterior.'
                        : frecuencia === 'diario'
                          ? 'Se incluirá el día anterior.'
                          : 'Se incluirá la semana anterior de lunes a domingo.'}
                    </p>
                  )
                )}
                {existe ? (
                  <p>Ya tiene este canal activo. Cancele la suscripción para cambiar la programación.</p>
                ) : d.destinos[canal] ? (
                  <>
                    <label>
                      Motivo
                      <input name="razon" required maxLength={500} placeholder="Ej. Seguimiento del turno" />
                    </label>
                    <label className="ss4-linea ss5-opt">
                      <input required type="checkbox" />
                      Autorizo el envío a {d.destinos[canal]}
                    </label>
                    <button className="principal" disabled={ocupado}>
                      <CalendarClock />
                      Activar suscripción
                    </button>
                  </>
                ) : (
                  <p>Solicite la verificación de este destino al administrador.</p>
                )}
              </form>
            )}
            <section className="ss4-panel">
              <h3>Mis suscripciones</h3>
              {!d.suscripciones.length && (
                <p>Aún no tiene suscripciones. Los avisos internos siguen disponibles.</p>
              )}
              {d.suscripciones.map((p) => (
                <div key={p.id} className="ss5-item">
                  <b>
                    {nombre(cat.territorios, p.territorio_id)} · {canales[p.canal]}
                  </b>
                  <p>
                    {avisos[p.avisos]}
                    {p.guardias ? ' · Demoras de guardia' : ''}
                    {p.frecuencia !== 'nunca' &&
                      ' · ' +
                        p.formato.toUpperCase() +
                        ' ' +
                        (p.frecuencia === 'mensual'
                          ? 'mensual de guardias'
                          : p.frecuencia === 'diario'
                            ? 'diario'
                            : dias[p.dia]) +
                        ' a las ' +
                        p.hora}
                  </p>
                  <div className="ss4-linea">
                    {d.modo === 'simulado' && p.modo === d.modo && p.frecuencia !== 'nunca' && (
                      <button
                        disabled={ocupado}
                        onClick={() =>
                          enviar(
                            '/' + p.id + '/simular',
                            { razon: 'Ensayo del último período completo' },
                            'Informe en cola. Revise el historial en unos segundos.',
                          )
                        }
                      >
                        Simular informe
                      </button>
                    )}
                    <button
                      disabled={ocupado}
                      onClick={() => {
                        if (confirm('¿Cancelar esta suscripción y sus envíos pendientes?'))
                          void enviar(
                            '/' + p.id + '/baja',
                            { razon: 'Retiro del consentimiento por el titular' },
                            'Suscripción cancelada.',
                          );
                      }}
                    >
                      Cancelar suscripción
                    </button>
                  </div>
                </div>
              ))}
            </section>
          </div>
          {exito && <b role="status">{exito}</b>}
          {error && <p role="alert">{error}</p>}
          <section className="ss4-panel">
            <div className="ss4-linea">
              <h3>{central ? 'Envíos de Sala y Central' : 'Mis envíos'}</h3>
              <button
                aria-pressed={fallos}
                onClick={() => {
                  filtrar(!fallos);
                  paginar(0);
                }}
              >
                Solo incidencias
              </button>
              <button onClick={() => q.refetch()}>
                <RefreshCw />
                Actualizar
              </button>
            </div>
            <p>
              Los datos se actualizan cada 5 segundos. «Aceptado» indica que el proveedor recibió la
              solicitud.
            </p>
            {!d.envios.length && <p>No hay envíos en esta vista.</p>}
            {d.envios.map((s) => (
              <div className="ss4-linea ss5-item" key={s.id}>
                <div>
                  <b>{s.resumen}</b>
                  <small>
                    {fecha(s.creada)} · {s.propio ? 'Mi cuenta' : 'Otra cuenta'}
                    {s.siguiente && ' · Próximo intento ' + fecha(s.siguiente)}
                  </small>
                  {!!s.registro.length && (
                    <details>
                      <summary>Ver seguimiento</summary>
                      <small>Referencia de envío · {s.id}</small>
                      {s.registro.map((r, i) => (
                        <small key={i}>
                          {fecha(r.fecha)} · {estados[r.estado]}
                          {r.manual ? ' · Revisión manual' : ''}
                          {r.bytes_adjunto ? ' · Adjunto de ' + r.bytes_adjunto + ' bytes' : ''}
                        </small>
                      ))}
                    </details>
                  )}
                </div>
                {s.canal === 'correo' ? <Mail size={16} /> : <MessageCircle size={16} />}
                {canales[s.canal]}
                <b className="ss5-estado" data-estado={s.estado}>
                  {estados[s.estado]}
                </b>
                {central && s.estado === 'incierto' && (
                  <details>
                    <summary>Conciliar</summary>
                    <form
                      onSubmit={(e) => {
                        e.preventDefault();
                        void enviar(
                          '/' + s.id + '/conciliar',
                          Object.fromEntries(new FormData(e.currentTarget)),
                          'Revisión registrada sin reenvío.',
                        );
                      }}
                    >
                      <label>
                        Resultado verificado
                        <select name="resultado" required defaultValue="">
                          <option value="">Seleccione</option>
                          <option value="aceptado">Aceptado</option>
                          <option value="fallido">Fallido</option>
                        </select>
                      </label>
                      <label>
                        Constancia del proveedor
                        <input required name="razon" maxLength={500} />
                      </label>
                      <button disabled={ocupado}>Registrar sin reenviar</button>
                    </form>
                  </details>
                )}
              </div>
            ))}
            {(pagina > 0 || d.hay_mas) && (
              <div className="ss4-linea">
                <button disabled={!pagina} onClick={() => paginar(pagina - 1)}>
                  Anterior
                </button>
                {pagina + 1}
                <button disabled={!d.hay_mas} onClick={() => paginar(pagina + 1)}>
                  Siguiente
                </button>
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}
