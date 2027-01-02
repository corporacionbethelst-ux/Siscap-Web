import { useEffect, useState } from 'react';
import { ArrowRightLeft, Check, KeyRound, Pencil, Plus, Power, ShieldCheck, X } from 'lucide-react';
import type { Area } from '../../config/departamentos';
import { api } from '../../services/api';
import { AREAS, useDatos, type Cuenta } from '../../services/central';
import { Confirmar, Espera, Paginas, texto, type Accion } from './comun';
import './directorio.css';
import PermisosSala from './PermisosSala';

const URL = '/api/cuentas';
type Fila = Cuenta & { departamento_id: number; temporal: boolean; nombre_completo: string };
type Detalle = Fila & { areas: string[]; permisos: string[]; turno: boolean };
type Abrir = (accion: Accion) => void;
const roles = { operativo: 'OPERADOR', central: 'GESTOR_CENTRAL', observacion: 'OBSERVADOR_SALA' };

const perfilesSala = ['REPORTANTE_SS', 'OPERADOR_SS', 'SUPERVISOR_SS'];
function opciones(area: Area, actual?: string) {
  const lista = area.codigo === 'SS' ? [roles.observacion, ...perfilesSala] : [roles[area.tipo]];
  return lista
    .filter((rol) => rol !== actual)
    .map((rol) => (
      <option key={area.id + '-' + rol} value={perfilesSala.includes(rol) ? area.id + ':' + rol : area.id}>
        {area.codigo} · {texto(rol)}
      </option>
    ));
}

export function reasignar(u: Cuenta, area: Area, destinos: Area[]): Accion {
  return {
    titulo: 'Reasignar cuenta',
    contexto: u.usuario + ' · ' + area.nombre,
    contenido: (
      <label>
        Nuevo departamento y perfil
        <select required name="destino" defaultValue="">
          <option disabled value="">
            Seleccione el destino
          </option>
          {destinos.map((d) => opciones(d, d.id === area.id ? u.rol : undefined))}
        </select>
      </label>
    ),
    guardar: (razon, form) => {
      const [id, perfil] = String(form.get('destino')).split(':');
      const d = destinos.find((a) => a.id === Number(id))!;
      return api.put(AREAS + '/' + d.id + '/usuarios/' + u.id, {
        razon,
        rol: perfil || roles[d.tipo],
      });
    },
  };
}

function Clave() {
  const [valor, cambiar] = useState('');
  return (
    <>
      <label>
        Contraseña temporal
        <input
          name="password"
          type="password"
          autoComplete="new-password"
          required
          minLength={12}
          value={valor}
          onChange={(e) => cambiar(e.target.value)}
        />
      </label>
      <label>
        Repetir contraseña temporal
        <input
          type="password"
          autoComplete="new-password"
          required
          ref={(n) => n?.setCustomValidity(n.value === valor ? '' : 'Las contraseñas deben coincidir')}
          onChange={(e) =>
            e.currentTarget.setCustomValidity(
              e.currentTarget.value === valor ? '' : 'Las contraseñas deben coincidir',
            )
          }
        />
      </label>
      <small>
        Usa al menos 12 caracteres y hasta 72 bytes. Vence en 24 horas. El usuario deberá cambiarla al entrar.
        Compártela por un canal seguro y omítela del motivo.
      </small>
    </>
  );
}

function nombre(u?: Fila) {
  return (
    <label>
      Nombre completo
      <input name="nombre_completo" required maxLength={150} defaultValue={u?.nombre_completo} />
    </label>
  );
}

function alta(areas: Area[], creado: (cuenta: Fila) => void): Accion {
  return {
    titulo: 'Crear usuario',
    contexto: 'En Sala elige el perfil según las tareas de la persona.',
    confirmar: 'Crear usuario',
    contenido: (
      <>
        <label>
          Usuario
          <input
            required
            name="usuario"
            autoComplete="off"
            pattern="[a-zA-Z0-9][a-zA-Z0-9_.\-]{2,49}"
            minLength={3}
            maxLength={50}
            title="Empieza con una letra o número. Usa letras sin tildes, números, punto, guion o guion bajo."
          />
        </label>
        {nombre()}
        <label>
          Departamento y perfil
          <select name="departamento_id" required defaultValue="">
            <option value="" disabled>
              Seleccione el departamento
            </option>
            {areas.filter((a) => a.estado === 'activo').map((a) => opciones(a))}
          </select>
        </label>
        <Clave />
      </>
    ),
    guardar: async (razon, form) => {
      const [id, perfil] = String(form.get('departamento_id')).split(':');
      const { data } = await api.post<Fila>(URL, {
        ...Object.fromEntries(form),
        departamento_id: Number(id),
        ...(perfil ? { perfil_ss: perfil } : {}),
        razon,
      });
      creado(data);
    },
  };
}

function Ficha({
  id,
  areas,
  abrir,
  cerrar,
}: {
  id: number;
  areas: Area[];
  abrir: Abrir;
  cerrar: () => void;
}) {
  const ruta = URL + '/' + id;
  const datos = useDatos<Detalle>(ruta);
  const u = datos.data;
  const area = areas.find((a) => a.id === u?.departamento_id);
  if (!u || !area || datos.error) return <Espera error={datos.error} reintentar={datos.refetch} />;
  const destinos = areas.filter((a) => (a.id !== area.id || a.codigo === 'SS') && a.estado === 'activo');
  const activo = u.estatus === 'ACTIVO';
  const cambio = activo ? 'Desactivar' : 'Activar';
  const contexto = u.usuario + ' · ' + area.codigo;
  return (
    <aside className="bloque ficha" aria-label="Detalle de cuenta">
      <header>
        <h2>Permisos efectivos</h2>
        <button aria-label="Cerrar detalle" onClick={cerrar}>
          <X />
        </button>
      </header>
      <div className="identidad">
        <ShieldCheck size={26} />
        <div>
          <strong>{u.nombre_completo}</strong>
          <small>
            {contexto} · {texto(u.rol)}
          </small>
        </div>
      </div>
      {!u.permisos.length ? (
        <p>Sin acceso habilitado. Revisa el estado de la cuenta, su departamento y el alcance de Sala.</p>
      ) : (
        <>
          {u.temporal && <p className="nota">Acceso pendiente de cambio de contraseña.</p>}
          <ul>
            {u.permisos.map((p) => (
              <li key={p}>
                <Check size={16} />
                {p}
              </li>
            ))}
          </ul>
          <small>Departamentos operativos visibles</small>
          <b>{u.areas.join(' · ') || 'Ninguno'}</b>
        </>
      )}
      {u.rol === 'ADMIN' ? (
        <p className="nota">Cuenta de administrador protegida.</p>
      ) : (
        <>
          {(perfilesSala.includes(u.rol) || u.rol === 'GESTOR_CENTRAL') && (
            <PermisosSala key={u.id} cuenta={u} abrir={abrir} />
          )}
          {u.turno && (
            <p className="nota">Turno abierto. Coordina el cierre normal antes de modificar el acceso.</p>
          )}
          <div className="acciones">
            <button
              className="btn"
              onClick={() =>
                abrir({
                  titulo: 'Editar nombre',
                  contexto,
                  contenido: nombre(u),
                  guardar: (razon, f) =>
                    api.put(ruta + '/nombre', { razon, nombre_completo: f.get('nombre_completo') }),
                })
              }
            >
              <Pencil />
              Editar nombre
            </button>
            <button
              className="btn"
              disabled={u.turno || !destinos.length}
              onClick={() => abrir(reasignar(u, area, destinos))}
            >
              <ArrowRightLeft />
              Reasignar
            </button>
            <button
              className="btn"
              disabled={u.turno}
              onClick={() =>
                abrir({
                  titulo: 'Restablecer contraseña',
                  contexto: contexto + ' · Se invalidarán los accesos anteriores.',
                  contenido: <Clave />,
                  guardar: (razon, f) => api.put(ruta + '/clave', { razon, password: f.get('password') }),
                })
              }
            >
              <KeyRound />
              Restablecer contraseña
            </button>
            <button
              className={'btn ' + (activo ? 'baja' : '')}
              disabled={u.turno}
              onClick={() =>
                abrir({
                  titulo: cambio + ' cuenta',
                  confirmar: cambio,
                  contexto,
                  guardar: (razon) =>
                    api.put(ruta + '/estado', { razon, estatus: activo ? 'INACTIVO' : 'ACTIVO' }),
                })
              }
            >
              <Power />
              {cambio} cuenta
            </button>
          </div>
        </>
      )}
    </aside>
  );
}

export function Directorio({ areas }: { areas: Area[] }) {
  const [buscar, escribir] = useState('');
  const [filtro, filtrar] = useState('');
  const [area, elegir] = useState('');
  const [pagina, paginar] = useState(0);
  const [id, seleccionar] = useState<number>();
  const [accion, abrir] = useState<Accion>();
  useEffect(() => {
    const timer = setTimeout(() => {
      filtrar(buscar.trim());
      paginar(0);
    }, 300);
    return () => clearTimeout(timer);
  }, [buscar]);
  const p = new URLSearchParams({ offset: String(pagina * 20) });
  if (area) p.set('departamento_id', area);
  if (filtro) p.set('buscar', filtro);
  const datos = useDatos<{ cuentas: Fila[]; total: number }>(URL + '?' + p);
  const filas = datos.data?.cuentas ?? [];
  const total = datos.data?.total ?? 0;
  const actual = filas.find((f) => f.id === id) ?? filas[0];
  const [oculto, ocultar] = useState(false);
  return (
    <div className="directorio">
      <div className="herramientas">
        <input
          type="search"
          aria-label="Buscar usuario"
          value={buscar}
          maxLength={150}
          placeholder="Buscar por usuario o nombre"
          onChange={(e) => {
            escribir(e.target.value);
            seleccionar(undefined);
          }}
        />
        <select
          aria-label="Filtrar departamento"
          value={area}
          onChange={(e) => {
            elegir(e.target.value);
            paginar(0);
            seleccionar(undefined);
          }}
        >
          <option value="">Todos los departamentos</option>
          {areas.map((a) => (
            <option key={a.id} value={a.id}>
              {a.codigo} · {a.nombre}
            </option>
          ))}
        </select>
        <button
          className="btn principal"
          onClick={() =>
            abrir(
              alta(areas, (u) => {
                elegir('');
                escribir(u.usuario);
                filtrar(u.usuario);
                paginar(0);
                seleccionar(u.id);
                ocultar(false);
              }),
            )
          }
        >
          <Plus />
          Nuevo usuario
        </button>
      </div>
      <div className={'paneles ' + (actual && !oculto ? '' : 'solo')}>
        <section className="bloque sin lista-cuentas">
          <header>
            <h2>Directorio</h2>
            <small>
              {total} {total === 1 ? 'cuenta' : 'cuentas'}
            </small>
          </header>
          {!datos.data || datos.error ? (
            <Espera error={datos.error} reintentar={datos.refetch} />
          ) : (
            <>
              {!filas.length && <p className="aviso">No hay usuarios con estos filtros.</p>}
              {filas.map((u) => (
                <button
                  className="fila-cuenta"
                  key={u.id}
                  aria-pressed={actual?.id === u.id && !oculto}
                  onClick={() => {
                    seleccionar(u.id);
                    ocultar(false);
                    if (window.innerWidth <= 900)
                      requestAnimationFrame(() =>
                        document
                          .querySelector('.directorio .detalle-cuenta')
                          ?.scrollIntoView({ block: 'start' }),
                      );
                  }}
                >
                  <span>
                    <b>{u.nombre_completo}</b>
                    <small>{u.usuario}</small>
                  </span>
                  <span>
                    {areas.find((a) => a.id === u.departamento_id)?.codigo}
                    <small>{texto(u.rol)}</small>
                  </span>
                  <span className={'estado ' + (u.estatus === 'ACTIVO' ? 'activa' : '')}>
                    {texto(u.estatus)}
                  </span>
                </button>
              ))}
              <Paginas
                pagina={pagina}
                mas={total > (pagina + 1) * 20}
                cambiar={(n) => {
                  paginar(n);
                  seleccionar(undefined);
                }}
              />
            </>
          )}
        </section>
        {actual && !oculto && (
          <div className="detalle-cuenta">
            <Ficha id={actual.id} areas={areas} abrir={abrir} cerrar={() => ocultar(true)} />
          </div>
        )}
      </div>
      {accion && <Confirmar accion={accion} cerrar={() => abrir(undefined)} />}
    </div>
  );
}
