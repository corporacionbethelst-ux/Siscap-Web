import { useState } from 'react';
import { api } from '../../services/api';
import { useDatos, type Cuenta } from '../../services/central';
import { type Catalogos, nombre } from '../../services/gestionSala';
import { Espera, type Accion } from './comun';

const base = '/api/central/ss/admin';
const titulos: Record<string, string> = {
  gestion: 'Operación en Sala',
  monitoreo: 'Supervisar desde Central',
  gps: 'Consultar GPS',
  evidencias: 'Consultar fotografías',
  escalar: 'Escalar con motivo',
  publicar: 'Publicar formatos',
  exportar: 'Exportar informes',
  comunicar: 'Recibir avisos e informes externos',
};
type Config = Catalogos & {
  sin_cobertura: string[];
  permisos: { id: string; usuario_id: number; territorio_id: string; capacidad: string; hasta?: string }[];
};

export default function PermisosSala({ cuenta, abrir }: { cuenta: Cuenta; abrir: (a: Accion) => void }) {
  const [activo, ver] = useState(false);
  const { data, error, refetch } = useDatos<Config>(base + '/configuracion', activo);
  const permisos = data?.permisos.filter((x) => x.usuario_id === cuenta.id) ?? [];
  const capacidades =
    cuenta.rol === 'GESTOR_CENTRAL'
      ? ['monitoreo', 'gps', 'evidencias', 'escalar', 'exportar', 'comunicar']
      : cuenta.rol === 'REPORTANTE_SS'
        ? ['gestion']
        : cuenta.rol === 'SUPERVISOR_SS'
          ? ['gestion', 'gps', 'evidencias', 'publicar', 'exportar', 'comunicar']
          : ['gestion', 'gps', 'evidencias'];
  function crear(tabla: 'territorios' | 'tipos') {
    abrir({
      titulo: tabla === 'tipos' ? 'Crear tipo de hallazgo' : 'Crear territorio',
      contexto: 'Catálogo exclusivo de Sala Situacional',
      contenido: (
        <>
          <label>
            Código
            <input
              required
              name="codigo"
              pattern="[A-Z][A-Z0-9_]{1,29}"
              placeholder="Ej. NORTE"
              title="De 2 a 30 caracteres, en mayúsculas y sin espacios"
            />
          </label>
          <label>
            Nombre
            <input required maxLength={150} name="nombre" />
          </label>
        </>
      ),
      guardar: (razon, f) =>
        api.post(base + '/catalogos/' + tabla, { codigo: f.get('codigo'), nombre: f.get('nombre'), razon }),
    });
  }
  return (
    <div className="alcance-ss">
      <button className="btn" aria-expanded={activo} onClick={() => ver(!activo)}>
        Permisos de Sala
      </button>
      {activo &&
        (!data || error ? (
          <Espera error={error} reintentar={refetch} />
        ) : (
          <>
            <h3>Catálogos de Sala</h3>
            <small>Tipos · {data.tipos.map((t) => t.nombre).join(', ') || 'Sin configurar'}</small>
            <small>
              Territorios sin monitoreo de Central ·{' '}
              {data.sin_cobertura.map((id) => nombre(data.territorios, id)).join(', ') || 'Ninguno'}
            </small>
            <div className="acciones">
              <button className="btn" onClick={() => crear('territorios')}>
                Crear territorio
              </button>
              <button className="btn" onClick={() => crear('tipos')}>
                Crear tipo
              </button>
            </div>
            <h3>Accesos de {cuenta.usuario}</h3>
            <small>
              Primero concede {titulos[capacidades[0]]}. Los permisos adicionales requieren ese acceso en el
              mismo territorio.
            </small>
            {permisos.map((p) => {
              const detalle = nombre(data.territorios, p.territorio_id) + ' · ' + titulos[p.capacidad];
              return (
                <div className="permiso-ss" key={p.id}>
                  <span>
                    {detalle}
                    {p.hasta && <small>Vence {new Date(p.hasta).toLocaleString()}</small>}
                  </span>
                  <button
                    className="btn baja"
                    onClick={() =>
                      abrir({
                        titulo: 'Revocar permiso de Sala',
                        contexto: cuenta.usuario + ' · ' + detalle,
                        guardar: (razon) => api.post(base + '/permisos/' + p.id + '/revocar', { razon }),
                      })
                    }
                  >
                    Revocar
                  </button>
                </div>
              );
            })}
            <button
              className="btn principal"
              disabled={!data.territorios.length || cuenta.estatus !== 'ACTIVO'}
              onClick={() =>
                abrir({
                  titulo: 'Otorgar permiso de Sala',
                  contexto: cuenta.usuario,
                  contenido: (
                    <>
                      <label>
                        Territorio
                        <select name="territorio_id" required defaultValue="">
                          <option value="" disabled>
                            Selecciona un territorio
                          </option>
                          {data.territorios.map((t) => (
                            <option key={t.id} value={t.id}>
                              {t.nombre}
                            </option>
                          ))}
                        </select>
                      </label>
                      <label>
                        Permiso
                        <select name="capacidad">
                          {capacidades.map((x) => (
                            <option key={x} value={x}>
                              {titulos[x]}
                            </option>
                          ))}
                        </select>
                      </label>
                      <label>
                        Vencimiento opcional
                        <input name="hasta" type="datetime-local" />
                      </label>
                    </>
                  ),
                  guardar: (razon, f) =>
                    api.post(base + '/permisos', {
                      usuario_id: cuenta.id,
                      territorio_id: f.get('territorio_id'),
                      capacidad: f.get('capacidad'),
                      hasta: f.get('hasta') ? new Date(String(f.get('hasta'))).toISOString() : null,
                      razon,
                    }),
                })
              }
            >
              Otorgar permiso
            </button>
          </>
        ))}
    </div>
  );
}
