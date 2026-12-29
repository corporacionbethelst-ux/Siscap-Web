import { inicio, permite, modulos } from '../config/departamentos';
import { isAxiosError } from 'axios';
import { useState } from 'react';
import { useNavigate, Link, useLocation } from 'react-router-dom';
import { useAuthStore } from '../store/authStore';
import { Shield, Lock, User, Loader2, ArrowLeft } from 'lucide-react';

export default function Login() {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const { login, isLoading } = useAuthStore();
  const [temporal, cambiar] = useState(false);
  const [nueva, escribir] = useState('');
  const navigate = useNavigate();
  const location = useLocation();

  const next = new URLSearchParams(location.search).get('next') ?? '';
  const modulo = modulos.find((m) => next === m.ruta || next.startsWith(m.ruta + '/'));
  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const user = await login(username, password, temporal ? nueva : undefined);
      const permitido = /^\/dept\/[a-z0-9/-]+$/.test(next) && permite(user, next);
      navigate(permitido ? next : inicio(user), { replace: true });
    } catch (error) {
      if (isAxiosError(error) && error.response?.status === 428) cambiar(true);
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 flex items-center justify-center p-4 relative overflow-hidden">
      {/* Fondo decorativo */}
      <div className="pointer-events-none absolute inset-0">
        <div className="absolute -top-32 -left-32 w-96 h-96 bg-blue-700/20 rounded-full blur-3xl" />
        <div className="absolute bottom-0 right-0 w-[28rem] h-[28rem] bg-indigo-700/15 rounded-full blur-3xl" />
      </div>

      <Link
        to="/"
        className="absolute top-5 left-5 z-20 inline-flex items-center gap-2 text-xs font-medium text-slate-400 hover:text-white transition-colors px-3 py-2 rounded-lg border border-white/10 bg-white/5 backdrop-blur"
      >
        <ArrowLeft className="w-4 h-4" />
        Volver al portal
      </Link>

      <div className="relative z-10 bg-white/5 backdrop-blur-xl border border-white/10 rounded-2xl shadow-2xl shadow-black/40 w-full max-w-md overflow-hidden">
        {/* Header */}
        <div className="p-8 text-center border-b border-white/10">
          <div className="inline-flex items-center justify-center w-16 h-16 rounded-2xl bg-gradient-to-br from-blue-600 to-indigo-700 mb-4 shadow-lg shadow-blue-950/50">
            <Shield className="w-8 h-8 text-white" />
          </div>
          <h1 className="text-2xl font-bold text-white">SISCAP Web</h1>
          <p className="text-slate-400 text-sm mt-1">{modulo?.nombre ?? 'Unidad de Seguridad Integral'}</p>
        </div>

        {/* Formulario */}
        <div className="p-8">
          <form onSubmit={handleSubmit} className="space-y-6">
            <div>
              <label className="block text-sm font-semibold text-slate-300 mb-2">Usuario</label>
              <div className="relative">
                <User className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-500" />
                <input
                  type="text"
                  value={username}
                  onChange={(e) => {
                    setUsername(e.target.value);
                    cambiar(false);
                    escribir('');
                  }}
                  className="w-full pl-10 pr-4 py-3 bg-white/5 border border-white/10 rounded-lg text-white placeholder-slate-500 focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none transition-all"
                  placeholder="Nombre de usuario"
                  autoComplete="username"
                  required
                />
              </div>
            </div>

            <div>
              <label className="block text-sm font-semibold text-slate-300 mb-2">Contraseña</label>
              <div className="relative">
                <Lock className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-500" />
                <input
                  type="password"
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full pl-10 pr-4 py-3 bg-white/5 border border-white/10 rounded-lg text-white placeholder-slate-500 focus:ring-2 focus:ring-blue-500 focus:border-blue-500 outline-none transition-all"
                  placeholder="••••••••"
                  required
                />
              </div>
            </div>

            {temporal && (
              <div className="space-y-3 text-sm text-slate-200">
                <p>Reemplaza la clave temporal. Usa al menos 12 caracteres y hasta 72 bytes.</p>
                <label className="block">
                  Nueva contraseña
                  <input
                    type="password"
                    required
                    autoComplete="new-password"
                    minLength={12}
                    value={nueva}
                    onChange={(e) => escribir(e.target.value)}
                    className="mt-1 w-full p-3 bg-white/5 border border-white/10 rounded-lg"
                  />
                </label>
                <label className="block">
                  Repetir nueva contraseña
                  <input
                    type="password"
                    autoComplete="new-password"
                    required
                    ref={(n) =>
                      n?.setCustomValidity(n.value === nueva ? '' : 'Las contraseñas deben coincidir')
                    }
                    onInput={(e) =>
                      e.currentTarget.setCustomValidity(
                        e.currentTarget.value === nueva ? '' : 'Las contraseñas deben coincidir',
                      )
                    }
                    className="mt-1 w-full p-3 bg-white/5 border border-white/10 rounded-lg"
                  />
                </label>
              </div>
            )}
            <button
              type="submit"
              disabled={isLoading}
              className="w-full bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-500 hover:to-indigo-500 text-white font-bold py-3 px-4 rounded-lg transition-all flex items-center justify-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed shadow-lg shadow-blue-950/50"
            >
              {isLoading ? (
                <>
                  <Loader2 className="w-5 h-5 animate-spin" />
                  Validando...
                </>
              ) : temporal ? (
                'Cambiar contraseña e ingresar'
              ) : (
                'Iniciar Sesión'
              )}
            </button>
          </form>
        </div>

        <div className="px-8 pb-6 text-center">
          <p className="text-[11px] text-slate-500">
            Acceso restringido al personal autorizado de la Unidad de Seguridad Integral.
          </p>
        </div>
      </div>
    </div>
  );
}
