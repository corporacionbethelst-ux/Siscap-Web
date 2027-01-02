// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, render, screen, fireEvent, waitFor } from '@testing-library/react';
import { CENTRAL, permite } from '../src/config/departamentos';
import type { User } from '../src/store/authStore';
import MonitorSala, { duracion, vencimiento } from '../src/pages/central/monitor/MonitorSala';
import type { Tablero } from '../src/pages/central/monitor/useMonitor';
import { api } from '../src/services/api';
import type { Fila } from '../src/services/gestionSala';

const datos: Tablero = {
  alcance: { territorios: [], tipos: [] },
  totales: { pendientes: 17, criticos_vencidos: 2 },
  casos: [],
  hallazgos: [],
  nombres: {},
  hay_mas: true,
  ultimos_cambios: [],
  rendimiento: { atenciones: 0, mediana_s: null, p90_s: null, reaperturas: 0 },
};
function flujo() {
  let emitir!: (evento: string, dato: unknown) => void;
  const body = new ReadableStream<Uint8Array>({
    start(c) {
      emitir = (evento, dato) =>
        c.enqueue(new TextEncoder().encode('event: ' + evento + '\ndata: ' + JSON.stringify(dato) + '\n\n'));
    },
  });
  const respuesta = new Response(body, { headers: { 'content-type': 'text/event-stream' } });
  return { respuesta, emitir };
}
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  localStorage.clear();
});
it('solo ofrece la ruta al gestor de Central', () => {
  for (const rol of [
    'GESTOR_CENTRAL',
    'ADMIN',
    'OPERADOR',
    'OBSERVADOR_SALA',
    'SUPERVISOR_SS',
    'OPERADOR_SS',
    'REPORTANTE_SS',
  ])
    expect(permite({ rol } as User, CENTRAL + '/sala')).toBe(rol === 'GESTOR_CENTRAL');
});
it('distingue tiempo cero, sin datos y los plazos de cada etapa', () => {
  expect(duracion(null)).toBe('—');
  expect(duracion(0)).toBe('0 s');
  expect(duracion(66)).toBe('1 min 6 s');
  const c = { limite_atencion: 'a', limite_resolucion: 'b' } as Fila;
  expect(vencimiento(c)).toBe('a');
  c.primera_atencion = 'hora';
  expect(vencimiento(c)).toBe('b');
  c.resolucion = 'fin';
  expect(vencimiento(c)).toBeUndefined();
});
it('abre el flujo autorizado, actualiza indicadores y elimina los datos al revocar', async () => {
  localStorage.setItem('siscap_token', 'prueba');
  vi.spyOn(api, 'get').mockResolvedValue({ data: { pendientes: 0, items: [] } });
  const f = flujo();
  const fetch = vi.fn().mockResolvedValue(f.respuesta);
  vi.stubGlobal('fetch', fetch);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MonitorSala />
    </QueryClientProvider>,
  );
  f.emitir('panel', datos);
  await screen.findByText('17');
  const [url, op] = fetch.mock.calls[0];
  expect(url).toContain('/api/central/ss/stream?');
  expect(url).not.toContain('prueba');
  expect(op.headers.Authorization).toBe('Bearer prueba');
  f.emitir('panel', { ...datos, totales: { pendientes: 19 } });
  await screen.findByText('19');
  f.emitir('fin', { estado: 403 });
  await screen.findByText('Monitoreo no disponible');
  expect(screen.queryByText('19')).toBeNull();
});
it('cierra el canal previo al cambiar de grupo y reinicia la paginación', async () => {
  localStorage.setItem('siscap_token', 'prueba');
  vi.spyOn(api, 'get').mockResolvedValue({ data: { pendientes: 0, items: [] } });
  const fetch = vi.fn().mockImplementation(() => {
    const f = flujo();
    f.emitir('panel', datos);
    return Promise.resolve(f.respuesta);
  });
  vi.stubGlobal('fetch', fetch);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MonitorSala />
    </QueryClientProvider>,
  );
  fireEvent.click(await screen.findByLabelText('Página siguiente'));
  await waitFor(() => expect(fetch.mock.calls[1][0]).toContain('offset=10'));
  fireEvent.click(await screen.findByText('Revisar'));
  await waitFor(() => expect(fetch.mock.calls[2][0]).toContain('grupo=criticos_vencidos'));
  expect(fetch.mock.calls[2][0]).toContain('offset=0');
  expect(fetch.mock.calls[0][1].signal.aborted).toBe(true);
  expect(fetch.mock.calls[1][1].signal.aborted).toBe(true);
});
it('distingue la consulta de respaldo de una transmisión activa', async () => {
  localStorage.setItem('siscap_token', 'prueba');
  vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('corte')));
  const respaldo = vi
    .spyOn(api, 'get')
    .mockResolvedValueOnce({ data: datos })
    .mockResolvedValue({ data: { pendientes: 0, items: [] } });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MonitorSala />
    </QueryClientProvider>,
  );
  await screen.findByText('17');
  expect(respaldo.mock.calls[0][0]).toContain('/api/central/ss/panel?');
  expect(screen.getByText('Reconectando')).toBeTruthy();
  expect(screen.queryByText('En vivo')).toBeNull();
});
