import { CENTRAL, DPP, GESTION_SS, SALA, inicio, permite } from './config/departamentos';
import { BrowserRouter, Routes, Route, Navigate, useLocation } from 'react-router-dom';
import { useEffect, lazy, Suspense } from 'react';
import { useAuthStore } from './store/authStore';
import Landing from './pages/Landing';
import Login from './pages/Login';

// OPTIMIZACIÓN (M-3): carga diferida de páginas pesadas por ruta.
// Landing/Login/AperturaTurno quedan eager para el primer render;
// el resto del bundle operativo se divide en chunks bajo demanda.
const Central = lazy(() => import('./pages/central/Central'));
const AperturaTurno = lazy(() => import('./pages/AperturaTurno'));
const Dashboard = lazy(() => import('./pages/Dashboard'));
const PersonalPage = lazy(() => import('./pages/Personal'));
const PersonalRegistro = lazy(() => import('./pages/PersonalRegistro'));
const Materiales = lazy(() => import('./pages/Materiales'));
const Visitantes = lazy(() => import('./pages/Visitantes'));
const Historial = lazy(() => import('./pages/Historial'));
const Admin = lazy(() => import('./pages/Admin'));
const Importacion = lazy(() => import('./pages/Importacion'));
const ConsultaDatos = lazy(() => import('./pages/ConsultaDatos'));
// Módulo SALA SITUACIONAL — proyección de solo lectura (roles ADMIN / OBSERVADOR_SALA)
const GestionSala = lazy(() => import('./pages/sala/gestion/GestionSala'));
const SalaSituacional = lazy(() => import('./pages/sala/SalaSituacional'));

function PageFallback() {
  return (
    <div className="min-h-screen flex items-center justify-center">
      <div className="w-10 h-10 border-4 border-blue-600 border-t-transparent rounded-full animate-spin"></div>
    </div>
  );
}

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { user, isChecking } = useAuthStore();
  const { pathname } = useLocation();
  useEffect(() => {
    if (useAuthStore.getState().user) void useAuthStore.getState().checkAuth();
  }, [pathname]);
  if (isChecking) return <PageFallback />;
  if (!user) return <Navigate to={'/login?next=' + encodeURIComponent(pathname)} replace />;
  if (!permite(user, pathname))
    return (
      <Navigate to={inicio(user)} replace state={{ denied: 'Su perfil no tiene acceso a ese módulo.' }} />
    );
  return <>{children}</>;
}

const operacion = {
  '': AperturaTurno,
  dashboard: Dashboard,
  personal: PersonalPage,
  'personal/registro': PersonalRegistro,
  materiales: Materiales,
  visitantes: Visitantes,
  historial: Historial,
  admin: Admin,
  importacion: Importacion,
  consulta: ConsultaDatos,
};

function App() {
  useEffect(() => {
    void useAuthStore.getState().checkAuth();
    function cambiar(event: StorageEvent) {
      if (event.key === 'siscap_token' || event.key === null) window.location.reload();
    }
    window.addEventListener('storage', cambiar);
    return () => window.removeEventListener('storage', cambiar);
  }, []);
  return (
    <BrowserRouter>
      <Suspense fallback={<PageFallback />}>
        <Routes>
          <Route path="/" element={<Landing />} />
          <Route path="/login" element={<Login />} />
          <Route path={DPP + '/login'} element={<Navigate to="/login" replace />} />
          <Route
            path={GESTION_SS}
            element={
              <ProtectedRoute>
                <GestionSala />
              </ProtectedRoute>
            }
          />
          <Route
            path={SALA}
            element={
              <ProtectedRoute>
                <SalaSituacional />
              </ProtectedRoute>
            }
          />
          <Route
            path={CENTRAL + '/:vista?'}
            element={
              <ProtectedRoute>
                <Central />
              </ProtectedRoute>
            }
          />
          {Object.entries(operacion).map(([pagina, Pagina]) => (
            <Route
              key={pagina}
              path={'/dept/:deptoId' + (pagina ? '/' + pagina : '')}
              element={
                <ProtectedRoute>
                  <Pagina />
                </ProtectedRoute>
              }
            />
          ))}
          {Object.keys(operacion).map((pagina) => (
            <Route
              key={pagina}
              path={'/' + (pagina || 'apertura-turno')}
              element={<Navigate to={DPP + (pagina ? '/' + pagina : '')} replace />}
            />
          ))}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
    </BrowserRouter>
  );
}

export default App;
