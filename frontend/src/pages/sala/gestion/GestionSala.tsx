import { useCampo } from './Campo';
import Herramientas from './analisis/Herramientas';
import { isAxiosError } from 'axios';
import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { ShieldCheck, Plus, LayoutGrid, LogOut, ArrowLeft, RotateCw } from 'lucide-react';
import '@fontsource-variable/inter';
import { useAuthStore } from '../../../store/authStore';
import { useSala, nombres, mensaje, type Ir, type Catalogos } from '../../../services/gestionSala';
import Bandeja from './Bandeja';
import Nuevo from './Nuevo';
import { Reporte, CasoDetalle } from './Detalle';
import './gestion.css';

export default function GestionSala() {
  const { user, logout } = useAuthStore();
  const [params, setParams] = useSearchParams();
  const [clave, setClave] = useState(0);
  const cat = useSala<Catalogos>('catalogos', 30000);
  const valor = params.get('id') || '';
  const id = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(valor) ? valor : '';
  const sinRed = cat.data && isAxiosError(cat.error) && !cat.error.response;
  const campo = user?.rol === 'REPORTANTE_SS';
  const cola = useCampo(campo ? user?.id : undefined, cat.data);
  const vista = params.get('vista') || 'bandeja';
  const ir: Ir = (vista, id) => {
    setClave((n) => n + 1);
    setParams(vista === 'bandeja' ? {} : id ? { vista, id } : { vista });
  };
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [params]);
  if (!user) return null;
  const props = { cat: cat.data!, ir, user };
  return (
    <div className="ss2">
      <header className="barra">
        <div className="ancho linea">
          <Link to="/" className="marca">
            <ShieldCheck /> SISCAP
          </Link>
          <span className="modulo">Sala Situacional</span>
          <div className="usuario">
            <b>{user.nombre_completo}</b>
            <small>{nombres[user.rol]}</small>
          </div>
          <button onClick={logout} title="Cerrar sesión">
            <LogOut /> Salir
          </button>
        </div>
      </header>
      <nav>
        <div className="ancho linea">
          <button aria-current={vista !== 'nuevo' ? 'page' : undefined} onClick={() => ir('bandeja')}>
            <LayoutGrid />
            {campo ? 'Mis reportes' : 'Bandeja de atención'}
          </button>
          <button aria-current={vista === 'nuevo' ? 'page' : undefined} onClick={() => ir('nuevo')}>
            <Plus />
            Nuevo hallazgo
          </button>
        </div>
      </nav>
      <main className="ancho" key={vista + id + clave}>
        {campo && cola.panel}
        {vista !== 'bandeja' && (
          <button className="link volver" onClick={() => ir('bandeja')}>
            <ArrowLeft />
            Volver a {campo ? 'mis reportes' : 'la bandeja'}
          </button>
        )}
        {sinRed && !cola.registrar && (
          <p role="alert">Sin conexión. Mantén esta página abierta y reintenta cuando vuelva la red.</p>
        )}
        {cat.error && !sinRed ? (
          <section className="caja">
            <h2>Gestión de Sala</h2>
            <p role="alert">{mensaje(cat.error)}</p>
            <p>Para operar necesitas un territorio asignado en Central.</p>
            <button onClick={() => cat.refetch()}>
              <RotateCw />
              Reintentar
            </button>
          </section>
        ) : !cat.data ? (
          <p>Cargando territorios…</p>
        ) : vista === 'nuevo' ? (
          <Nuevo {...props} registrar={campo ? cola.registrar : undefined} />
        ) : vista === 'hallazgo' && id ? (
          <Reporte {...props} id={id} />
        ) : vista === 'caso' && id && !campo ? (
          <CasoDetalle {...props} id={id} />
        ) : (
          <>
            {!campo && (
              <Herramientas
                cat={cat.data}
                operador={user.rol === 'OPERADOR_SS'}
                abrir={(caso, id) => ir(caso ? 'caso' : 'hallazgo', id)}
              />
            )}
            <Bandeja {...props} />
          </>
        )}
      </main>
    </div>
  );
}
