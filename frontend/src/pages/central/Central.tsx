import { lazy, useState } from 'react';
import { Link, Navigate, useParams } from 'react-router-dom';
import {
  ArrowLeft,
  ArrowRightLeft,
  Clock3,
  LayoutDashboard,
  Radio,
  ListChecks,
  LogOut,
  Settings2,
  Users,
  ShieldAlert,
  ShieldCheck,
  RefreshCw,
} from 'lucide-react';
import { useQueryClient } from '@tanstack/react-query';
import { useAuthStore } from '../../store/authStore';
import { CENTRAL, type Area } from '../../config/departamentos';
import { AREAS, BASE, parametros, useDatos, type Filtros, type Resumen } from '../../services/central';
import { Barra, Exportar, periodo } from './Filtros';
import { Directorio } from './Directorio';
import { Gestion } from './Gestion';
import { Espera } from './comun';
import { Registros, Turnos } from './Registros';
import { ResumenVista } from './Resumen';
import { usePanel } from './usePanel';
import '@fontsource-variable/inter';
import './central.css';

const MonitorSala = lazy(() => import('./monitor/MonitorSala'));

const paginas = [
  ['', 'Resumen', 'Panorama general', LayoutDashboard],
  ['sala', 'Sala Situacional', 'Sala Situacional', Radio],
  ['movimientos', 'Movimientos', 'Movimientos', ArrowRightLeft],
  ['turnos', 'Turnos', 'Turnos activos', Clock3],
  ['eventos', 'Eventos', 'Eventos críticos', ShieldAlert],
  ['auditoria', 'Auditoría', 'Auditoría consolidada', ListChecks],
  ['gestion', 'Gestión', 'Gestión departamental', Settings2],
  ['usuarios', 'Usuarios', 'Usuarios y permisos', Users],
] as const;

function EnVivo({ query }: { query: string }) {
  const { panel, estado, hora } = usePanel(query);
  const alterno = useDatos<Resumen>(BASE + '/resumen?' + query, estado === 'Reconectando', 15000);
  const datos = estado === 'Reconectando' ? (alterno.data ?? panel) : panel;
  return (
    <>
      <div className="conexion" role="status">
        <span className={estado === 'En vivo' ? 'en-vivo' : ''}>{estado}</span>
        {estado === 'En vivo' && hora && <span>Actualizado a las {hora}</span>}
        {estado === 'Reconectando' && (
          <span>La transmisión está interrumpida. Se consulta el resumen cada 15 s.</span>
        )}
      </div>
      {datos ? (
        <ResumenVista
          query={query}
          datos={datos}
          ultimos={estado === 'En vivo' ? panel?.ultimos_movimientos : undefined}
          criticos={estado === 'En vivo' ? panel?.eventos_criticos : undefined}
        />
      ) : estado === 'Sin acceso' ? (
        <div className="aviso">No se pudo abrir esta selección. Restablezca los filtros.</div>
      ) : (
        <Espera error={alterno.error} reintentar={alterno.refetch} />
      )}
    </>
  );
}

export default function Central() {
  const { vista = '' } = useParams();
  const pagina = paginas.find((p) => p[0] === vista);
  const { user, logout } = useAuthStore();
  const [f, cambiar] = useState<Filtros>(() => periodo());
  const catalogo = useDatos<Area[]>(AREAS, vista !== 'sala', 60000);
  const cache = useQueryClient();
  if (
    !pagina ||
    (vista === 'sala' && user?.rol !== 'GESTOR_CENTRAL') ||
    (vista === 'usuarios' && user?.rol !== 'ADMIN')
  )
    return <Navigate to={CENTRAL} replace />;
  if (!user) return null;
  const areas = catalogo.data ?? [];
  const operativas = areas.filter((a) => a.tipo === 'operativo');
  const sigla = (id: number) => areas.find((a) => a.id === id)?.codigo || '#' + id;
  const opciones = vista === 'auditoria' ? areas : operativas;
  const filtros = { ...f, ids: f.ids.filter((i) => opciones.some((a) => a.id === i)) };
  const query = parametros(vista === 'turnos' ? { ...filtros, desde: '', hasta: '' } : filtros);
  const partes = user.nombre_completo.trim().split(/\s+/);
  const iniciales = (partes[0][0] + (partes.length > 1 ? partes[partes.length - 1][0] : '')).toUpperCase();
  const gestion = vista === 'gestion';
  return (
    <div className="central">
      <header className="cabecera">
        <div className="contenedor">
          <Link to="/" className="marca-app">
            <ShieldCheck size={29} /> SISCAP
          </Link>
          <span className="modulo">Departamento Central</span>
          <Link className="volver" to="/">
            <ArrowLeft />
            Portal
          </Link>
          <span className="avatar">{iniciales}</span>
          <div className="perfil">
            {user.nombre_completo}
            <small>{user.rol === 'ADMIN' ? 'Administrador' : 'Gestor central'}</small>
          </div>
          <button aria-label="Cerrar sesión" title="Cerrar sesión" onClick={logout}>
            <LogOut />
          </button>
        </div>
      </header>
      <nav aria-label="Central">
        <div className="contenedor">
          {paginas
            .filter(
              ([id]) =>
                (id !== 'usuarios' || user.rol === 'ADMIN') &&
                (id !== 'sala' || user.rol === 'GESTOR_CENTRAL'),
            )
            .map(([id, label, , Icon]) => (
              <Link
                key={id}
                to={CENTRAL + (id ? '/' + id : '')}
                aria-current={vista === id ? 'page' : undefined}
              >
                <Icon />
                {label}
              </Link>
            ))}
        </div>
      </nav>
      <main className="contenedor">
        {vista === 'sala' ? (
          <MonitorSala />
        ) : (
          <>
            <div className="titulo">
              <h1>{pagina[2]}</h1>
              <div>
                {vista && (
                  <button
                    className="btn"
                    title="Actualizar datos"
                    aria-label="Actualizar datos"
                    onClick={() => cache.invalidateQueries({ queryKey: ['central'] })}
                  >
                    <RefreshCw />
                  </button>
                )}
                {(!vista || vista === 'movimientos') && <Exportar f={filtros} />}
              </div>
            </div>
            {catalogo.isError ? (
              <Espera error={catalogo.error} reintentar={catalogo.refetch} />
            ) : !catalogo.data ? (
              <Espera />
            ) : vista === 'usuarios' ? (
              <Directorio areas={areas} />
            ) : gestion ? (
              <Gestion areas={areas} />
            ) : (
              <>
                <Barra areas={opciones} f={filtros} cambiar={cambiar} turnos={vista === 'turnos'} />
                {!vista ? (
                  <EnVivo key={query} query={query} />
                ) : vista === 'turnos' ? (
                  <Turnos key={query} query={query} sigla={sigla} />
                ) : (
                  <Registros key={vista + query} vista={vista} sigla={sigla} query={query} />
                )}
              </>
            )}
          </>
        )}
      </main>
    </div>
  );
}
