import { useState, useEffect, useRef } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { CloudOff, Wifi, RefreshCw } from 'lucide-react';
import { nombre, nombres, corto, fecha, type Catalogos } from '../../../services/gestionSala';
import {
  descartar,
  guardar,
  listar,
  preparar,
  revisar,
  sincronizar,
  vigente,
  type Kit,
  type Pendiente,
} from '../../../services/campo';
import './campo.css';

function Revision({ kit, id }: { kit: Kit; id: string }) {
  const [datos, ver] = useState<Awaited<ReturnType<typeof revisar>>>();
  const [error, fallo] = useState(false);
  return (
    <>
      <button
        type="button"
        onClick={async () => {
          if (datos) {
            ver(undefined);
            return;
          }
          try {
            ver(await revisar(kit, id));
            fallo(false);
          } catch {
            fallo(true);
          }
        }}
      >
        {datos ? 'Ocultar' : 'Revisar'}
      </button>
      {error && <p role="alert">No se pudo leer la copia local.</p>}
      {datos && vigente(kit) && (
        <div className="ss7-revision">
          <strong>
            {nombre(kit.cat.territorios, datos.territorio)} · {nombres[datos.prioridad]}
          </strong>
          <p>{datos.relato}</p>
          <small>
            {datos.ubicacion} · Fotos {datos.fotos} · {datos.gps ? 'Con GPS' : 'Sin GPS'}
          </small>
        </div>
      )}
    </>
  );
}

export type Registrar = (datos: Record<string, unknown>) => Promise<string | undefined>;
export function useCampo(uid?: number, cat?: Catalogos, inicio?: Kit) {
  const [kit, fijar] = useState(inicio);
  const [red, conectar] = useState(navigator.onLine);
  const [filas, mostrar] = useState<Pendiente[]>([]);
  const [error, fallo] = useState('');
  const [aviso, informar] = useState('');
  const [ocupado, esperar] = useState(false);
  const [reabrir, activar] = useState(!!inicio);
  const cache = useQueryClient();
  const procesando = useRef(false);
  useEffect(() => {
    const cambiar = () => conectar(navigator.onLine);
    window.addEventListener('online', cambiar);
    window.addEventListener('offline', cambiar);
    return () => {
      window.removeEventListener('online', cambiar);
      window.removeEventListener('offline', cambiar);
    };
  }, []);
  useEffect(() => {
    if (!uid || !cat || inicio || !red) return;
    let vivo = true;
    preparar(uid, cat)
      .then((k) => {
        if (!vivo) return;
        fijar(k);
        fallo('');
        if (import.meta.env.PROD && 'serviceWorker' in navigator)
          navigator.serviceWorker
            .register('/ss7-worker.js', { scope: '/dept/sala-situacional/gestion', updateViaCache: 'none' })
            .then(async (reg) => {
              const worker = reg.installing ?? reg.waiting;
              if (reg.active) activar(true);
              worker?.addEventListener('statechange', () => {
                if (worker.state === 'activated') activar(true);
              });
            })
            .catch(() => activar(false));
      })
      .catch(() => {
        if (vivo && !kit)
          fallo(
            'No se pudo preparar el almacenamiento seguro. Con conexión puede usar el registro habitual.',
          );
      });
    return () => {
      vivo = false;
    };
  }, [uid, cat, inicio, red]);
  async function cargar(k: Kit) {
    const datos = await listar(k);
    if (vigente(k)) mostrar(datos);
  }
  async function procesar(manual = false) {
    if (!kit || procesando.current) return;
    if (!vigente(kit)) {
      fallo('Sesión vencida. Vuelva a entrar con la misma cuenta para continuar.');
      mostrar([]);
      return;
    }
    procesando.current = true;
    esperar(true);
    try {
      const lista = await listar(kit);
      mostrar(lista);
      if (!navigator.onLine) return;
      fallo('');
      for (const x of lista) {
        if (!vigente(kit) || !navigator.onLine) break;
        try {
          const id = await sincronizar(kit, x.id, manual);
          if (id && vigente(kit)) {
            informar('Recibido en Sala · ' + corto(id));
            void cache.invalidateQueries({ queryKey: ['ss'] });
          }
        } catch (e) {
          if (e instanceof Error && e.message === 'sesion') {
            fallo('Inicie sesión nuevamente con la misma cuenta.');
            break;
          }
          fallo('Un reporte no se pudo leer. Conserve los datos del navegador y contacte al administrador.');
        }
      }
      await cargar(kit);
    } catch {
      fallo('No se pudo abrir la cola local. Compruebe los permisos del navegador.');
    } finally {
      procesando.current = false;
      esperar(false);
    }
  }
  useEffect(() => {
    if (!kit) return;
    void procesar();
    const timer = window.setInterval(() => void procesar(), 15000);
    return () => window.clearInterval(timer);
  }, [kit, red]);
  const registrar: Registrar | undefined = kit
    ? async (datos) => {
        if (!vigente(kit)) throw Error('Sesión vencida. Conserve el formulario y vuelva a iniciar sesión.');
        let clave: string;
        try {
          clave = await guardar(kit, datos);
        } catch {
          throw Error(
            'No se pudo guardar el reporte. Revise el espacio del dispositivo y vuelva a intentarlo.',
          );
        }
        let id: string | undefined;
        try {
          id = await sincronizar(kit, clave);
          await cargar(kit);
        } catch {
          fallo('El reporte está guardado en este equipo. Revise la conexión y su sesión.');
        }
        informar(
          id ? 'Recibido en Sala · ' + corto(id) : 'Guardado en este equipo. Falta la confirmación de Sala.',
        );
        return id;
      }
    : undefined;
  const panel =
    kit || error ? (
      <section className="ss7-cola caja" aria-label="Sincronización de campo">
        <div className="linea">
          <b>
            {red ? <Wifi /> : <CloudOff />}
            {red ? 'Con conexión' : 'Sin conexión'} · {filas.length}{' '}
            {filas.length === 1 ? 'pendiente' : 'pendientes'}
          </b>
          {kit && !!filas.length && (
            <button disabled={!red || ocupado} onClick={() => procesar(true)}>
              <RefreshCw />
              Sincronizar ahora
            </button>
          )}
        </div>
        {kit && (
          <small>
            {reabrir
              ? 'Registro sin conexión disponible en esta pestaña.'
              : 'Mantenga esta página abierta para registrar sin conexión.'}{' '}
            Los pendientes se enviarán al recuperar la red con esta cuenta.
          </small>
        )}
        {aviso && <p role="status">{aviso}</p>}
        {error && <p role="alert">{error}</p>}
        {kit &&
          filas.map((x) => (
            <div className="linea ss7-fila" key={x.id}>
              <span>
                Local · {x.id.slice(0, 8)} · {fecha(new Date(x.fecha).toISOString())}
              </span>
              <Revision kit={kit} id={x.id} />
              <strong>
                {x.estado
                  ? [403, 404].includes(x.estado)
                    ? 'Revisar permisos del territorio'
                    : 'Revisar datos · ' + x.estado
                  : 'Pendiente de envío'}
              </strong>
              <button
                disabled={ocupado}
                onClick={async () => {
                  if (confirm('¿Quitar esta copia local? Si Sala no recibió el reporte se perderá.')) {
                    try {
                      await descartar(kit, x.id);
                      await cargar(kit);
                      informar('Copia local retirada.');
                    } catch {
                      fallo('No se pudo retirar la copia.');
                    }
                  }
                }}
              >
                Quitar
              </button>
            </div>
          ))}
      </section>
    ) : null;
  return { registrar, panel, red };
}
