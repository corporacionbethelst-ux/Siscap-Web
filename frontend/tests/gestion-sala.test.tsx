// @vitest-environment jsdom
import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { CENTRAL, DPP, SALA, GESTION_SS, inicio, permite } from '../src/config/departamentos';
import type { User } from '../src/store/authStore';
import { opciones } from '../src/pages/sala/gestion/Detalle';
import Nuevo from '../src/pages/sala/gestion/Nuevo';
import { type Expediente, plazo } from '../src/services/gestionSala';
import { api } from '../src/services/api';

const usuario = (rol: User['rol']) =>
  ({ rol, id: 4, departamento: { codigo: 'SS', tipo: 'observacion' } }) as User;
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});
it('separa la gestión del monitoreo de DPP y de las cuentas centrales', () => {
  for (const rol of ['REPORTANTE_SS', 'OPERADOR_SS', 'SUPERVISOR_SS'] as const) {
    const u = usuario(rol);
    expect(inicio(u)).toBe(GESTION_SS);
    expect(permite(u, GESTION_SS)).toBe(true);
    for (const ruta of [DPP, SALA, CENTRAL, GESTION_SS + '/admin']) expect(permite(u, ruta)).toBe(false);
  }
  for (const rol of ['ADMIN', 'OBSERVADOR_SALA', 'GESTOR_CENTRAL', 'OPERADOR'] as const)
    expect(permite(usuario(rol), GESTION_SS)).toBe(false);
  expect(permite(usuario('OBSERVADOR_SALA'), SALA)).toBe(true);
});
it('solo el asignado resuelve y el supervisor valida y reabre', () => {
  const c = { estado: 'en_atencion', asignaciones: [{ responsable_id: 4 }], hallazgos: [{}] } as Expediente;
  expect(opciones(c, false, 4)).toEqual(['resolver']);
  expect(opciones(c, false, 1)).toEqual([]);
  expect(opciones(c, true, 1)).toEqual(['asignar']);
  c.estado = 'resuelto';
  expect(opciones(c, true, 1)).toEqual(['cerrar', 'devolver']);
  c.estado = 'cerrado';
  expect(opciones(c, true, 1)).toEqual(['reabrir']);
});
it('distingue plazo futuro y vencido sin depender del huso horario', () => {
  const t = '2026-12-31T12:00:00-04:00';
  expect(plazo(t, Date.parse(t) - 90000)?.texto).toBe('Restan 2 min');
  expect(plazo(t, Date.parse(t) + 1)?.vencido).toBe(true);
  expect(plazo()).toBeNull();
});
it('conserva la clave de envío al reintentar y admite ubicación manual sin coordenadas', async () => {
  const ir = vi.fn();
  const enviar = vi
    .spyOn(api, 'post')
    .mockRejectedValueOnce(new Error('interrupción'))
    .mockResolvedValue({ data: { id: 'ab123456' } });
  const item = { id: 'a', codigo: 'NORTE', nombre: 'Norte' };
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Nuevo cat={{ territorios: [item], tipos: [item] }} ir={ir} user={usuario('REPORTANTE_SS')} />
    </QueryClientProvider>,
  );
  fireEvent.change(screen.getByLabelText(/Tipo/), { target: { value: 'a' } });
  fireEvent.change(screen.getByLabelText('Descripción'), { target: { value: 'Acceso sin luz' } });
  fireEvent.change(screen.getByLabelText('Referencia del lugar'), { target: { value: 'Patio' } });
  const guardar = screen.getByText('Registrar hallazgo');
  fireEvent.click(guardar);
  await screen.findByRole('alert');
  fireEvent.click(guardar);
  await waitFor(() => expect(ir).toHaveBeenCalledWith('hallazgo', 'ab123456'));
  const [primero, segundo] = enviar.mock.calls;
  expect(primero[1]).toEqual(segundo[1]);
  expect(primero[1]).toMatchObject({
    clave: expect.stringMatching(/^[0-9a-f-]{36}$/),
    ubicacion: 'Patio',
    latitud: undefined,
  });
});
