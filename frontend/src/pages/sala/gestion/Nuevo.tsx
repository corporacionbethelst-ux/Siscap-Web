import { useState } from 'react';
import { LocateFixed, ShieldCheck } from 'lucide-react';
import { prioridad, nombres, useEnviar } from '../../../services/gestionSala';
import { Guardar, type Props } from './Comun';
import type { Registrar } from './Campo';
import { Adjuntar } from './Fotos';

export function sugerir(relato: string) {
  const texto = relato
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase();
  if (/\b(cable energizado|cable expuesto|electrocucion|arco electrico)\b/.test(texto))
    return { tipo: 'Riesgo eléctrico', prioridad: 'critica' };
  if (/\b(intrusion|acceso forzado|porton sin seguro)\b/.test(texto))
    return { tipo: 'Control perimetral', prioridad: 'alta' };
  if (/\b(derrumbe|colapso estructural)\b/.test(texto))
    return { tipo: 'Infraestructura', prioridad: 'critica' };
  return null;
}
export default function Nuevo({
  cat,
  ir,
  registrar,
}: Omit<Props, 'user'> & { user?: Props['user']; registrar?: Registrar }) {
  const [fotos, setFotos] = useState<string[]>([]);
  const [procesando, procesar] = useState(false);
  const [gps, posicion] = useState<GeolocationCoordinates>();
  const [buscando, buscar] = useState(false);
  const [error, fallo] = useState('');
  const envio = useEnviar(ir);
  const [guardando, guardar] = useState(false);
  const [texto, describir] = useState('');
  const [tipo, elegirTipo] = useState('');
  const [nivel, elegirNivel] = useState('media');
  const sugerencia = sugerir(texto);
  const candidato = cat.tipos.find((x) => x.nombre.toLowerCase() === sugerencia?.tipo.toLowerCase());
  function localizar() {
    if (!navigator.geolocation) {
      fallo('El GPS requiere HTTPS o localhost. Escribe la referencia manual.');
      return;
    }
    buscar(true);
    fallo('');
    navigator.geolocation.getCurrentPosition(
      (p) => {
        posicion(p.coords);
        buscar(false);
      },
      () => {
        fallo('GPS no disponible. Puedes continuar con la referencia manual.');
        buscar(false);
      },
      { enableHighAccuracy: true, timeout: 12000 },
    );
  }
  return (
    <>
      <div className="nivel">Registro de campo</div>
      <h1>Nuevo hallazgo</h1>
      <p>Describe lo que observaste. Sala verificará la prioridad y el tipo de intervención.</p>
      <div className="division">
        <form
          className="caja"
          onSubmit={async (e) => {
            e.preventDefault();
            if (procesando || buscando || guardando) return;
            fallo('');
            const campos = Object.fromEntries(new FormData(e.currentTarget));
            const observado = campos.observado ? new Date(String(campos.observado)) : undefined;
            if (observado && observado.getTime() > Date.now()) {
              fallo('La fecha de observación no puede estar en el futuro.');
              return;
            }
            const datos = {
              ...campos,
              observado: observado?.toISOString(),
              latitud: gps?.latitude,
              longitud: gps?.longitude,
              precision_m: gps?.accuracy,
              fotos,
            };
            if (!registrar) return envio.enviar('hallazgos', datos, 'hallazgo');
            if (!String(campos.relato).trim() || !String(campos.ubicacion).trim()) {
              fallo('Complete descripción y lugar.');
              return;
            }
            guardar(true);
            try {
              const id = await registrar(datos);
              if (id) ir('hallazgo', id);
              else ir('nuevo');
            } catch (e) {
              fallo(e instanceof Error ? e.message : 'Error de almacenamiento local.');
            } finally {
              guardar(false);
            }
          }}
        >
          <fieldset disabled={envio.ocupado || guardando}>
            <h2>Información del hallazgo</h2>
            <div className="campos dos">
              <label>
                Territorio
                <select
                  name="territorio_id"
                  defaultValue={cat.territorios.length === 1 ? cat.territorios[0].id : ''}
                  required
                >
                  <option value="" disabled>
                    Selecciona el lugar
                  </option>
                  {cat.territorios.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.nombre}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Tipo
                <select name="tipo_id" required value={tipo} onChange={(e) => elegirTipo(e.target.value)}>
                  <option value="" disabled>
                    Selecciona el tipo
                  </option>
                  {cat.tipos.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.nombre}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Prioridad sugerida
                <select name="prioridad" value={nivel} onChange={(e) => elegirNivel(e.target.value)}>
                  {prioridad.map((x) => (
                    <option key={x} value={x}>
                      {nombres[x]}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Observado el · opcional
                <input name="observado" type="datetime-local" />
              </label>
            </div>
            <label>
              Descripción
              <textarea
                name="relato"
                onChange={(e) => describir(e.target.value)}
                required
                maxLength={2500}
                placeholder="¿Qué ocurrió y qué riesgo observas?"
              />
            </label>
            {sugerencia && (nivel !== sugerencia.prioridad || (candidato && tipo !== candidato.id)) && (
              <div role="status">
                <p>
                  Sugerencia por palabras clave · {candidato?.nombre} {nombres[sugerencia.prioridad]}.
                  Verifica el contexto antes de aplicarla.
                </p>
                <button
                  type="button"
                  onClick={() => {
                    if (candidato) elegirTipo(candidato.id);
                    elegirNivel(sugerencia.prioridad);
                  }}
                >
                  Aplicar sugerencia
                </button>
              </div>
            )}
            <label>
              Referencia del lugar
              <input
                name="ubicacion"
                required
                maxLength={250}
                placeholder="Ej. Entrada lateral del edificio"
              />
            </label>
            <div className="linea pie">
              {gps ? (
                <>
                  <small>
                    {gps.latitude.toFixed(5)}, {gps.longitude.toFixed(5)} · ±{Math.round(gps.accuracy)} m
                  </small>
                  <button type="button" onClick={() => posicion(undefined)}>
                    Quitar GPS
                  </button>
                </>
              ) : (
                <button type="button" disabled={buscando} onClick={localizar}>
                  <LocateFixed />
                  {buscando ? 'Localizando…' : 'Usar mi ubicación'}
                </button>
              )}
            </div>
            {error && <p role="alert">{error}</p>}
            <Adjuntar fotos={fotos} cambiar={setFotos} procesando={procesar} />
          </fieldset>
          {!cat.tipos.length && (
            <p role="alert">Central debe registrar un tipo de hallazgo antes del envío.</p>
          )}
          <Guardar
            envio={{ ...envio, ocupado: envio.ocupado || guardando }}
            bloqueado={!cat.tipos.length || procesando || buscando}
            titulo="Registrar hallazgo"
          />
        </form>
        <aside className="caja ayuda">
          <ShieldCheck />
          <h2>Recepción en Sala</h2>
          <p>
            Sala asigna un código al recibir el reporte. Si queda pendiente, Central podrá verlo cuando se
            sincronice.
          </p>
          <hr />
          <h3>Privacidad</h3>
          <p>
            Las fotos se guardan sin metadatos. Las coordenadas solo se adjuntan si autorizas el GPS. Evita
            incluir información personal en el relato.
          </p>
        </aside>
      </div>
    </>
  );
}
