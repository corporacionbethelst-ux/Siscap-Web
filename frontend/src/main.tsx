import React from 'react';
import ReactDOM from 'react-dom/client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Toaster } from 'sonner';
import App from './App';
import { Entorno } from './Entorno';
import './index.css';

import { useAuthStore } from './store/authStore';
import { api } from './services/api';
import { CENTRAL, GESTION_SS } from './config/departamentos';

api.interceptors.response.use(undefined, (error) => {
  const status = error.response?.status;
  const state = useAuthStore.getState();
  if (
    state.user &&
    (window.location.pathname.startsWith(CENTRAL) || window.location.pathname === GESTION_SS) &&
    error.config?.headers?.Authorization === 'Bearer ' + localStorage.getItem('siscap_token')
  ) {
    if (status === 401) state.logout();
    else if (status === 403 && error.config.url !== '/api/auth/me') void state.checkAuth();
  }
  return Promise.reject(error);
});

function Aplicacion() {
  const identidad = useAuthStore((s) => s.user && [s.user.id, s.user.rol, s.user.departamento_id].join('-'));
  const queryClient = React.useMemo(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            refetchOnWindowFocus: false,
            retry: 1,
          },
        },
      }),
    [identidad],
  );
  return (
    <QueryClientProvider client={queryClient}>
      <Entorno />
      <App />
    </QueryClientProvider>
  );
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <Aplicacion />
    <Toaster position="top-right" richColors />
  </React.StrictMode>,
);
