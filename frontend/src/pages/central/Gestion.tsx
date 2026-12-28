import { useState } from 'react';
import { Plus, Pencil, MapPin, KeyRound, Users, Building2, ArrowRightLeft } from 'lucide-react';
import type { Area } from '../../config/departamentos';
import { useAuthStore } from '../../store/authStore';
import { api } from '../../services/api';
import { AREAS, useDatos, type Configuracion, type Permiso } from '../../services/central';
import { Confirmar, Espera, Tabla, Paginas, texto, type Accion } from './comun';

type Abrir = (a: Accion) => void;
const estados = { activo: 'Activo', inactivo: 'Inactivo', proximamente: 'Próximamente' };
function ficha(area?: Area): Accion {
  const esencial = area && ['DPP', 'SS', 'CENTRAL'].includes(area.codigo);
  return {
    titulo: area ? 'Editar departamento' : 'Nuevo departamento',
    contexto: area
      ? area.codigo + ' · ' + area.nombre
      : 'El nuevo departamento utilizará el módulo operativo y sus propios puntos de control.',
    contenido: (
      <>
        {!area && (
          <label>
            Código
            <input
              required
              name="codigo"
              pattern="[A-Z][A-Z0-9_]{1,29}"
              title="De 2 a 30 caracteres en mayúsculas, números o guion bajo"
              maxLength={30}
              placeholder="Sigla oficial"
            />
          </label>
        )}
        <label>
          Nombre
          <input required name="nombre" defaultValue={area?.nombre} maxLength={150} />
        </label>
        <label>
          Descripción
          <textarea rows={2} name="descripcion" maxLength={1000} defaultValue={area?.descripcion ?? ''} />
        </label>
        <div className="campos">
          <label>
            Estado
            <select name="estado" defaultValue={area?.estado ?? 'proximamente'} disabled={esencial}>
              {Object.entries(estados).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </label>
          <label>
            Orden
            <input name="orden" type="number" min={0} max={10000} required defaultValue={area?.orden ?? 10} />
          </label>
          <label>
            Color
            <input type="color" name="color" defaultValue={area?.color || '#2563eb'} />
          </label>
        </div>
      </>
    ),
    guardar: (razon, form) => {
      const datos = { ...Object.fromEntries(form), orden: Number(form.get('orden')), razon };
      return area ? api.patch(AREAS + '/' + area.id, datos) : api.post(AREAS, datos);
    },
  };
}
function Permisos({ url, area, abrir }: { url: string; area: Area; abrir: Abrir }) {
  const [tipo, catalogo] = useState('personal');
  const [pagina, cambiar] = useState(0);
  const base = url + '/permisos/' + tipo;
  const lista = useDatos<Permiso[]>(base + '?limite=26&offset=' + pagina * 25);
  function modificar(p: Permiso) {
    abrir({
      titulo: 'Permiso de identidad',
      contexto: area.codigo + ' · ' + texto(tipo) + ' · ' + p.identificador,
      contenido: (
        <label>
          Acceso
          <select name="acceso" defaultValue={p.acceso || 'lectura'}>
            <option value="lectura">Lectura</option>
            <option value="edicion">Edición</option>
            {p.acceso && <option value="revocar">Revocar permiso</option>}
          </select>
        </label>
      ),
      guardar: (razon, form) => api.put(base + '/' + p.id, { acceso: form.get('acceso'), razon }),
    });
  }
  return (
    <>
      <header>
        <h3>Identidades globales</h3>
        <select
          aria-label="Catálogo"
          value={tipo}
          onChange={(e) => {
            catalogo(e.target.value);
            cambiar(0);
          }}
        >
          <option value="personal">Personal</option>
          <option value="visitantes">Visitantes</option>
          <option value="vehiculos">Vehículos</option>
        </select>
      </header>
      {lista.data ? (
        <>
          <Tabla columnas={['Identificador', 'Acceso', 'Acción']} vacio={!lista.data.length}>
            {lista.data.slice(0, 25).map((p) => (
              <tr key={p.id}>
                <td>{p.identificador}</td>
                <td>{p.acceso === 'edicion' ? 'Edición' : p.acceso ? 'Lectura' : 'Sin acceso'}</td>
                <td>
                  <button className="enlace" onClick={() => modificar(p)}>
                    Modificar
                  </button>
                </td>
              </tr>
            ))}
          </Tabla>
          <Paginas pagina={pagina} cambiar={cambiar} mas={lista.data.length > 25} />
        </>
      ) : (
        <Espera error={lista.error} reintentar={lista.refetch} />
      )}
    </>
  );
}

const roles = { operativo: 'OPERADOR', central: 'GESTOR_CENTRAL', observacion: 'OBSERVADOR_SALA' };
function Ajustes({ area, areas, abrir }: { area: Area; areas: Area[]; abrir: Abrir }) {
  const [tab, set] = useState('Cuentas');
  const url = AREAS + '/' + area.id;
  const config = useDatos<Configuracion>(url + '/configuracion');
  const admin = useAuthStore((s) => s.user?.rol === 'ADMIN');
  const operativa = area.tipo === 'operativo';
  const tabs = operativa ? ['Cuentas', 'Puntos', 'Sala', 'Permisos'] : ['Cuentas'];
  const crearPunto = () =>
    abrir({
      titulo: 'Nuevo punto de control',
      contexto: area.nombre,
      contenido: (
        <>
          <label>
            Punto de control
            <input name="nombre" maxLength={100} required />
          </label>
          <label>
            Zona
            <input
              name="zona"
              list="zonas"
              required
              maxLength={100}
              placeholder="Indique una zona nueva o existente"
            />
          </label>
          <datalist id="zonas">
            {[...new Set(config.data?.puntos.map((p) => p.zona).filter(Boolean))].map((z) => (
              <option key={z} value={z!} />
            ))}
          </datalist>
        </>
      ),
      guardar: (razon, form) => api.post(url + '/puntos', { ...Object.fromEntries(form), razon }),
    });
  const destinos = areas.filter((a) => a.id !== area.id && a.estado === 'activo');
  const { data } = config;
  return (
    <section className="bloque sin">
      <header>
        <div>
          <h2>{area.nombre}</h2>
          <small>
            {area.codigo} · {estados[area.estado]}
          </small>
        </div>
        <button className="btn" onClick={() => abrir(ficha(area))}>
          <Pencil />
          Editar
        </button>
      </header>
      <div className="pestanas">
        {tabs.map((t, i) => {
          const Icon = [Users, MapPin, Building2, KeyRound][i];
          return (
            <button key={t} aria-pressed={tab === t} onClick={() => set(t)}>
              <Icon />
              {t}
            </button>
          );
        })}
      </div>
      {!data ? (
        <Espera error={config.error} reintentar={config.refetch} />
      ) : (
        <>
          {tab === 'Cuentas' && (
            <Tabla
              columnas={['Usuario', 'Perfil', 'Estado', ...(admin ? ['Asignación'] : [])]}
              vacio={!data.usuarios.length}
            >
              {data.usuarios.map((u) => (
                <tr key={u.id}>
                  <td>{u.usuario}</td>
                  <td>{texto(u.rol)}</td>
                  <td>{texto(u.estatus)}</td>
                  {admin && (
                    <td>
                      {u.rol === 'ADMIN' ? (
                        'Protegida'
                      ) : (
                        <button
                          className="enlace"
                          onClick={() =>
                            abrir({
                              titulo: 'Reasignar cuenta',
                              contexto: u.usuario + ' · ' + area.nombre,
                              contenido: (
                                <label>
                                  Nuevo departamento y perfil
                                  <select required name="destino" defaultValue="">
                                    <option disabled value="">
                                      Seleccione el destino
                                    </option>
                                    {destinos.map((d) => (
                                      <option key={d.id} value={d.id}>
                                        {d.codigo} · {texto(roles[d.tipo])}
                                      </option>
                                    ))}
                                  </select>
                                </label>
                              ),
                              guardar: (razon, form) => {
                                const d = destinos.find((a) => a.id === Number(form.get('destino')))!;
                                return api.put(AREAS + '/' + d.id + '/usuarios/' + u.id, {
                                  razon,
                                  rol: roles[d.tipo],
                                });
                              },
                            })
                          }
                        >
                          <ArrowRightLeft />
                          Reasignar
                        </button>
                      )}
                    </td>
                  )}
                </tr>
              ))}
            </Tabla>
          )}
          {tab === 'Puntos' && (
            <>
              <header>
                <h3>Puntos de control</h3>
                <button className="btn" onClick={crearPunto}>
                  <Plus />
                  Nuevo punto
                </button>
              </header>
              <Tabla columnas={['Punto', 'Zona']} vacio={!data.puntos.length}>
                {data.puntos.map((p) => (
                  <tr key={p.id}>
                    <td>{p.nombre}</td>
                    <td>{p.zona || 'Sin zona'}</td>
                  </tr>
                ))}
              </Tabla>
            </>
          )}
          {tab === 'Sala' &&
            areas
              .filter((a) => a.tipo === 'observacion')
              .map((s) => {
                const activo = data.salas.includes(s.id);
                const titulo = activo ? 'Retirar lectura' : 'Autorizar lectura';
                return (
                  <header key={s.id}>
                    <div>
                      <h3>{s.nombre}</h3>
                      <small>
                        {activo ? 'Lectura autorizada' : 'Sin acceso'} · {area.codigo}
                      </small>
                    </div>
                    <button
                      className="btn"
                      onClick={() =>
                        abrir({
                          titulo,
                          contexto: s.nombre + ' · ' + area.nombre,
                          confirmar: titulo,
                          guardar: (razon) => api.put(url + '/sala/' + s.id, { autorizado: !activo, razon }),
                        })
                      }
                    >
                      {titulo}
                    </button>
                  </header>
                );
              })}
          {tab === 'Permisos' && <Permisos area={area} url={url} abrir={abrir} />}
        </>
      )}
    </section>
  );
}
export function Gestion({ areas }: { areas: Area[] }) {
  const [id, cambiar] = useState<number>();
  const [accion, abrir] = useState<Accion>();
  const area = areas.find((d) => d.id === id) ?? areas[0];
  return (
    <div className="gestion">
      <aside className="bloque">
        <button className="btn principal" onClick={() => abrir(ficha())}>
          <Plus />
          Nuevo departamento
        </button>
        {areas.map((d) => (
          <button className="area" key={d.id} aria-pressed={d === area} onClick={() => cambiar(d.id)}>
            <span style={{ background: d.color ?? '#475569' }} />
            <div>
              <b>{d.codigo}</b>
              <small>{d.nombre}</small>
            </div>
          </button>
        ))}
      </aside>
      {area && <Ajustes key={area.id} area={area} areas={areas} abrir={abrir} />}
      {accion && <Confirmar accion={accion} cerrar={() => abrir(undefined)} />}
    </div>
  );
}
