import { createRoot } from 'react-dom/client';
import { useState, useEffect } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { recuperar, vigente, type Kit } from './services/campo';
import { useCampo } from './pages/sala/gestion/Campo';
import Nuevo from './pages/sala/gestion/Nuevo';
import './index.css';
import './pages/sala/gestion/gestion.css';

function Formulario({ kit }: { kit: Kit }) {
  const [n, limpiar] = useState(0);
  const { panel, registrar, red } = useCampo(undefined, undefined, kit);
  return (
    <main className="ancho">
      <h2>SISCAP · Sala Situacional</h2>
      {panel}
      {red && (
        <button onClick={() => location.assign('/dept/sala-situacional/gestion')}>Volver a Sala</button>
      )}
      <Nuevo
        key={n}
        cat={kit.cat}
        registrar={registrar}
        ir={() => {
          limpiar((x) => x + 1);
          window.scrollTo(0, 0);
        }}
      />
    </main>
  );
}
function Inicio() {
  const [kit, usar] = useState<Kit | null>();
  useEffect(() => {
    recuperar()
      .then(usar)
      .catch(() => usar(null));
    function cambio(event: StorageEvent) {
      if (event.key === null || event.key === 'siscap_token') usar(null);
    }
    window.addEventListener('storage', cambio);
    return () => window.removeEventListener('storage', cambio);
  }, []);
  useEffect(() => {
    if (!kit) return;
    const timer = setInterval(() => {
      if (!vigente(kit)) usar(null);
    }, 1000);
    return () => clearInterval(timer);
  }, [kit]);
  return (
    <div className="ss2">
      {kit && vigente(kit) ? (
        <Formulario kit={kit} />
      ) : (
        <main className="ancho">
          <h2>Registro de campo</h2>
          {kit === undefined ? (
            'Preparando…'
          ) : (
            <>
              <p>
                Conéctese e inicie sesión con la cuenta de campo para continuar. Sus pendientes se conservan
                en este equipo.
              </p>
              <a href="/login">Iniciar sesión</a>
            </>
          )}
        </main>
      )}
    </div>
  );
}
createRoot(document.getElementById('root')!).render(
  <QueryClientProvider client={new QueryClient()}>
    <Inicio />
  </QueryClientProvider>,
);
