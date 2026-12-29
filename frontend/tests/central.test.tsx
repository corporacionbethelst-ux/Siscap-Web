// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { CENTRAL, DPP, SALA, inicio, permite, type Area } from '../src/config/departamentos';
import { type User, useAuthStore } from '../src/store/authStore';
import { api } from '../src/services/api';
import { leerFlujo, parametros, conectar, Fin } from '../src/services/central';
import { agrupar } from '../src/pages/central/Resumen';
import { periodo, valido, Barra } from '../src/pages/central/Filtros';
import { Turnos } from '../src/pages/central/Registros';
import { Gestion } from '../src/pages/central/Gestion';

const area: Area = {
  id: 21,
  nombre: 'Prueba',
  codigo: 'TEST',
  tipo: 'operativo',
  color: null,
  estado: 'activo',
  orden: 1,
  descripcion: null,
};
function cuenta(rol: User['rol'], departamento = area): User {
  return {
    rol,
    id: 4,
    usuario: 'prueba',
    nombre_completo: 'Prueba',
    estatus: 'ACTIVO',
    departamento_id: departamento.id,
    departamento,
  };
}

beforeEach(() => {
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
  };
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  localStorage.clear();
  useAuthStore.setState({ user: null });
});
function montar(jsx: React.ReactElement) {
  return render(<QueryClientProvider client={new QueryClient()}>{jsx}</QueryClientProvider>);
}

it('mantiene las rutas históricas de DPP y Sala y rechaza cruces no autorizados', () => {
  const dpp = cuenta('OPERADOR', { ...area, codigo: 'DPP' });
  expect(inicio(dpp)).toBe(DPP);
  expect(permite(dpp, DPP + '/personal/registro')).toBe(true);
  expect(permite(dpp, DPP + '/admin')).toBe(false);
  expect(permite(dpp, DPP + '/importacion')).toBe(false);
  const sala = cuenta('OBSERVADOR_SALA');
  expect(inicio(sala)).toBe(SALA);
  expect(permite(sala, SALA)).toBe(true);
  expect(permite(sala, DPP)).toBe(false);
  expect(permite(sala, SALA + '/personal')).toBe(false);
  for (const u of [sala, dpp]) expect(permite(u, CENTRAL + '/gestion')).toBe(false);
});

it('dirige al operador a su propia área sin depender de un ID fijo', () => {
  const op = cuenta('OPERADOR');
  expect(inicio(op)).toBe('/dept/21');
  expect(permite(op, '/dept/21/visitantes')).toBe(true);
  expect(permite(op, '/dept/22/visitantes')).toBe(false);
  expect(permite(op, DPP)).toBe(false);
});
it('permite Central a sus dos perfiles y limita las rutas operativas del gestor', () => {
  const gestor = cuenta('GESTOR_CENTRAL');
  expect(inicio(gestor)).toBe(CENTRAL);
  expect(permite(gestor, CENTRAL + '/personal/registro')).toBe(false);
  expect(permite(gestor, DPP + '/admin')).toBe(false);
  for (const u of [gestor, cuenta('ADMIN')]) expect(permite(u, CENTRAL + '/auditoria')).toBe(true);
});

it('mantiene los filtros múltiples y controla el máximo de 366 días', () => {
  const f = { ...periodo(), ids: [2, 8], desde: '2024-01-01', hasta: '2024-12-31', zona: '7', punto: '9' };
  expect(valido(f)).toBe(true);
  expect(valido({ ...f, hasta: '2025-01-01' })).toBe(false);
  expect(valido({ ...f, hasta: '2023-01-01' })).toBe(false);
  expect(parametros(f)).toBe(
    'departamento_id=2&departamento_id=8&zona_id=7&punto_id=9&desde=2024-01-01&hasta=2024-12-31',
  );
});

it('limpia zona y punto al seleccionar otro departamento', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({ data: [] });
  const cambiar = vi.fn();
  montar(
    <Barra turnos={false} areas={[area]} cambiar={cambiar} f={{ ...periodo(), zona: '1', punto: '3' }} />,
  );
  fireEvent.click(screen.getByRole('button', { name: 'Todos los departamentos' }));
  fireEvent.click(screen.getByRole('checkbox'));
  expect(cambiar).toHaveBeenCalledWith(expect.objectContaining({ ids: [21], zona: '', punto: '' }));
});

it('agrupa por fecha, incluso con días vacíos y cambio de año', () => {
  const fila = { departamento_id: 1, fecha: '2026-12-31', entradas: 2, salidas: 1, movimientos: 3 };
  expect(agrupar([fila, { ...fila, departamento_id: 2 }], fila.fecha, '2027-01-01')).toEqual([
    { fecha: fila.fecha, entradas: 4, salidas: 2 },
    { fecha: '2027-01-01', entradas: 0, salidas: 0 },
  ]);
});

it('lee SSE fragmentado, ignora pulsos y corta ante revocación', async () => {
  const bytes = new TextEncoder().encode(
    ': conectado\r\n\r\nevent: panel\r\ndata: {"zona":"Área"}\r\n\r\nevent: fin\ndata: {"estado":403}\n\n',
  );
  const body = new ReadableStream({
    start(controller) {
      for (const b of bytes) controller.enqueue(new Uint8Array([b]));
      controller.close();
    },
  });
  const recibir = vi.fn();
  await expect(leerFlujo(body, recibir)).rejects.toMatchObject({ estado: 403 });
  expect(recibir).toHaveBeenCalledExactlyOnceWith({ zona: 'Área' });
});

it('envía la credencial SSE por cabecera y respeta la cancelación', async () => {
  localStorage.setItem('siscap_token', 'prueba');
  const fetch = vi.fn().mockResolvedValue({ ok: false, status: 401 });
  vi.stubGlobal('fetch', fetch);
  const { signal } = new AbortController();
  await expect(conectar('zona_id=7', signal, vi.fn())).rejects.toBeInstanceOf(Fin);
  expect(fetch.mock.calls[0][0]).toMatch(/stream\?zona_id=7$/);
  expect(fetch.mock.calls[0][1]).toMatchObject({ headers: { Authorization: 'Bearer prueba' }, signal });
});

it('exige confirmación y motivo antes de una liberación en lote', async () => {
  const turno = {
    id: 1,
    punto_control: 'Acceso',
    departamento_id: 21,
    usuario_nombre: 'Operador',
    hora_inicio: '2026-01-01T12:30:00',
  };
  vi.spyOn(api, 'get').mockResolvedValue({ data: [turno, { ...turno, id: 2 }] });
  const post = vi.spyOn(api, 'post').mockResolvedValue({ data: {} });
  montar(<Turnos sigla={() => 'TEST'} query="" />);
  fireEvent.click(await screen.findByLabelText('Seleccionar página'));
  fireEvent.click(screen.getByText('Liberar seleccionados (2)'));
  const confirmar = screen.getByText('Confirmar liberación');
  fireEvent.change(screen.getByLabelText('Motivo del cambio'), { target: { value: '  ' } });
  expect(confirmar.hasAttribute('disabled')).toBe(true);
  expect(post).not.toHaveBeenCalled();
  fireEvent.change(screen.getByLabelText('Motivo del cambio'), { target: { value: ' Fin de turno ' } });
  fireEvent.click(confirmar);
  await waitFor(() =>
    expect(post).toHaveBeenCalledExactlyOnceWith('/api/consolidacion/liberar', {
      sesiones: [1, 2],
      razon: 'Fin de turno',
    }),
  );
});

it('el gestor puede revisar cuentas pero no reasignarlas', async () => {
  useAuthStore.setState({ user: cuenta('GESTOR_CENTRAL') });
  vi.spyOn(api, 'get').mockResolvedValue({ data: { usuarios: [cuenta('OPERADOR')], salas: [], puntos: [] } });
  montar(<Gestion areas={[area]} />);
  await screen.findByText('prueba');
  expect(screen.queryByText('Reasignar')).toBeNull();
});

it('da por terminada una conexión sin pulsos para que el panel se reconecte', async () => {
  vi.useFakeTimers();
  try {
    const cancelar = vi.fn();
    const stream = new ReadableStream<Uint8Array>({ cancel: cancelar });
    const pendiente = leerFlujo(stream, vi.fn());
    await vi.advanceTimersByTimeAsync(45000);
    await pendiente;
    expect(cancelar).toHaveBeenCalledTimes(1);
  } finally {
    vi.useRealTimers();
  }
});

it('guarda el permiso para la identidad y el departamento elegidos con motivo', async () => {
  useAuthStore.setState({ user: cuenta('ADMIN') });
  vi.spyOn(api, 'get').mockImplementation(async (ruta) => ({
    data: ruta.includes('/permisos/')
      ? [{ id: 87, identificador: '4567', acceso: 'lectura' }]
      : { usuarios: [], salas: [], puntos: [] },
  }));
  const guardar = vi.spyOn(api, 'put').mockResolvedValue({ data: {} });
  montar(<Gestion areas={[area]} />);
  fireEvent.click(await screen.findByText('Permisos'));
  fireEvent.click(await screen.findByText('Modificar'));
  fireEvent.change(screen.getByLabelText('Acceso'), { target: { value: 'edicion' } });
  const confirmar = screen.getByText('Guardar cambios');
  expect(confirmar.hasAttribute('disabled')).toBe(true);
  fireEvent.change(screen.getByLabelText('Motivo del cambio'), { target: { value: ' Actualizar datos ' } });
  fireEvent.click(confirmar);
  await waitFor(() =>
    expect(guardar).toHaveBeenCalledExactlyOnceWith('/api/departamentos/21/permisos/personal/87', {
      acceso: 'edicion',
      razon: 'Actualizar datos',
    }),
  );
});

it('reserva la vista de usuarios al administrador', () => {
  for (const rol of ['GESTOR_CENTRAL', 'OPERADOR', 'OBSERVADOR_SALA'] as const)
    expect(permite(cuenta(rol), CENTRAL + '/usuarios')).toBe(false);
  expect(permite(cuenta('ADMIN'), CENTRAL + '/usuarios')).toBe(true);
});

it('ofrece alta directa en Central con contraseña temporal, sin elegir ADMIN', async () => {
  const { Directorio } = await import('../src/pages/central/Directorio');
  vi.spyOn(api, 'get').mockResolvedValue({ data: { cuentas: [], total: 0 } });
  const crear = vi.spyOn(api, 'post').mockResolvedValue({ data: { id: 44, usuario: 'qa_prueba' } });
  montar(
    <Directorio
      areas={[
        area,
        { ...area, id: 22, codigo: 'CENTRAL', tipo: 'central' },
        { ...area, id: 23, estado: 'inactivo' },
      ]}
    />,
  );
  fireEvent.click(screen.getByText('Nuevo usuario'));
  const dialogo = screen.getByRole('dialog');
  const opciones = screen
    .getAllByRole('option')
    .filter((o) => dialogo.contains(o))
    .map((o) => o.textContent);
  expect(opciones).toEqual(['Seleccione el departamento', 'TEST · Operador', 'CENTRAL · Gestor central']);
  const clave = 'temporal-prueba';
  const confirmar = screen.getByRole('button', { name: 'Crear usuario' });
  expect(confirmar.hasAttribute('disabled')).toBe(true);
  for (const [label, value] of [
    ['Usuario', 'qa_prueba'],
    ['Nombre completo', 'Prueba'],
    ['Contraseña temporal', clave],
    ['Repetir contraseña temporal', clave],
    ['Motivo del cambio', 'Alta QA'],
  ]) {
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
  }
  fireEvent.change(dialogo.querySelector('select')!, { target: { value: '22' } });
  fireEvent.click(confirmar);
  await waitFor(() =>
    expect(crear).toHaveBeenCalledExactlyOnceWith('/api/cuentas', {
      usuario: 'qa_prueba',
      nombre_completo: 'Prueba',
      departamento_id: 22,
      password: clave,
      razon: 'Alta QA',
    }),
  );
});

it('muestra los permisos y protege al operador con turno abierto', async () => {
  const { Directorio } = await import('../src/pages/central/Directorio');
  const u = cuenta('OPERADOR');
  vi.spyOn(api, 'get').mockImplementation(async (ruta) => ({
    data: ruta.startsWith('/api/cuentas?')
      ? { cuentas: [u], total: 1 }
      : { ...u, turno: true, permisos: ['Historial operativo'], areas: ['TEST'] },
  }));
  montar(<Directorio areas={[area]} />);
  await screen.findByText('Historial operativo');
  for (const name of ['Restablecer contraseña', 'Desactivar cuenta', 'Reasignar'])
    expect(screen.getByRole('button', { name }).hasAttribute('disabled')).toBe(true);
});
