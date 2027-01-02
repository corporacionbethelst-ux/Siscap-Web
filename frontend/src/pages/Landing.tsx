import { Link } from 'react-router-dom';
import {
  ArrowUpRight,
  ShieldCheck,
  Network,
  MonitorPlay,
  LogOut,
  Shield,
  LockKeyhole,
  ArrowRight,
} from 'lucide-react';
import {
  modulos,
  gestionaSala,
  rutaArea,
  esCentral,
  permite,
  inicio,
  type Area,
} from '../config/departamentos';
import { useAuthStore } from '../store/authStore';
import { AREAS, useDatos } from '../services/central';

export default function Landing() {
  const { user, logout, isChecking } = useAuthStore();
  const catalogo = useDatos<Area[]>(AREAS, esCentral(user?.rol));
  const areas = catalogo.data ?? (user && user.rol !== 'ADMIN' ? [user.departamento] : []);
  const opciones = areas.length
    ? areas
        .filter((a) => a.estado !== 'inactivo')
        .map((a) => ({
          ...a,
          ruta: user && gestionaSala(user) ? inicio(user) : rutaArea(a),
          descripcion:
            user && gestionaSala(user)
              ? 'Registre hallazgos y consulte el seguimiento de su territorio.'
              : a.descripcion ||
                modulos.find((m) => m.codigo === a.codigo)?.descripcion ||
                'Apertura de turnos, registro de movimientos y consulta del historial operativo.',
        }))
    : modulos.map((m) => ({ ...m, estado: 'activo', color: null }));
  return (
    <div
      className="min-h-screen bg-slate-950 text-slate-100 flex flex-col"
      style={{ backgroundImage: 'radial-gradient(ellipse at 50% 0%,#162d50,transparent 70%)' }}
    >
      <header className="border-b border-white/10">
        <div className="max-w-7xl mx-auto px-6 py-5 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <ShieldCheck className="text-sky-400" size={32} />
            <b className="text-xl tracking-tight">SISCAP</b>
            <span className="hidden sm:block border-l border-white/20 pl-4 text-slate-300 text-sm">
              Unidad de Seguridad Integral
            </span>
          </div>
          {user ? (
            <div className="flex items-center gap-4">
              <span className="hidden sm:block text-sm">{user.nombre_completo}</span>
              <button className="flex items-center gap-2 text-sm" onClick={logout}>
                <LogOut size={16} />
                Salir
              </button>
            </div>
          ) : (
            <Link to="/login" className="flex items-center gap-2 text-sm font-semibold text-sky-200">
              Iniciar sesión <ArrowUpRight size={16} />
            </Link>
          )}
        </div>
      </header>
      <main className="mx-auto w-full max-w-7xl px-6 py-12 md:py-20 flex-1">
        <div className="text-center mb-12">
          <h1 className="font-bold tracking-tight text-3xl md:text-5xl">Portal de Seguridad Integral</h1>
          <p className="text-slate-300 mt-4">Seleccione el departamento al que desea ingresar.</p>
        </div>
        {isChecking ? (
          <p className="text-center">Verificando sesión…</p>
        ) : (
          <section className="flex flex-wrap justify-center gap-5">
            {opciones.map((area) => {
              const Icon =
                area.tipo === 'central' ? Network : area.tipo === 'observacion' ? MonitorPlay : Shield;
              const color =
                area.tipo === 'central' ? '#a99fff' : area.tipo === 'observacion' ? '#37d8b8' : '#60a5fa';
              const permitido = area.estado === 'activo' && (!user || permite(user, area.ruta));
              return (
                <article
                  key={area.codigo}
                  className="flex flex-col p-7 w-full md:w-[47%] lg:w-[31%] rounded-2xl bg-white/[0.045] border border-white/10"
                >
                  <div className="flex items-center justify-between mb-6">
                    <span style={{ color, background: color + '18' }} className="rounded-xl p-3">
                      <Icon size={27} />
                    </span>
                    <span className="text-xs tracking-widest font-bold" style={{ color }}>
                      {area.codigo}
                    </span>
                  </div>
                  <h2 className="text-xl font-semibold leading-tight">{area.nombre}</h2>
                  <p className="mt-3 mb-7 text-sm leading-6 text-slate-300 flex-1">{area.descripcion}</p>
                  {permitido ? (
                    <Link
                      to={area.ruta}
                      className="flex items-center justify-between gap-2 px-4 py-3 bg-blue-600 hover:bg-blue-500 rounded-lg text-sm font-semibold"
                    >
                      Ingresar al módulo
                      <ArrowRight size={17} />
                    </Link>
                  ) : (
                    <span className="text-slate-400 text-sm flex gap-2 py-3 items-center">
                      <LockKeyhole size={15} />
                      {area.estado === 'activo' ? 'Acceso desde la cuenta asignada' : 'Próximamente'}
                    </span>
                  )}
                </article>
              );
            })}
          </section>
        )}
        {!user && !isChecking && (
          <p className="mt-9 text-center text-sm text-slate-300">
            Para acceder a otra área,{' '}
            <Link to="/login" className="font-semibold text-sky-300 underline underline-offset-4">
              inicie sesión con su cuenta
            </Link>
            .
          </p>
        )}
        {catalogo.isError && user && (
          <Link className="block text-center mt-6 underline" to={inicio(user)}>
            Volver a mi módulo
          </Link>
        )}
      </main>
      <footer className="py-6 text-center text-xs text-slate-400">
        SISCAP Web · Uso exclusivo del personal autorizado
      </footer>
    </div>
  );
}
