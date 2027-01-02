// @vitest-environment jsdom
import { afterEach, it, expect } from 'vitest';
import { render, screen, cleanup } from '@testing-library/react';
import { Campos } from '../src/pages/sala/gestion/Formatos';
import { fechaVE, porcentaje } from '../src/pages/sala/gestion/analisis/Analisis';
import { sugerir } from '../src/pages/sala/gestion/Nuevo';
import Mapa from '../src/pages/sala/gestion/analisis/Mapa';
afterEach(cleanup);
it('aplica el límite de medianoche de Venezuela a los períodos', () => {
  expect(fechaVE(0, Date.parse('2026-01-01T03:59:00Z'))).toBe('2025-12-31');
  expect(fechaVE(0, Date.parse('2026-01-01T04:00:00Z'))).toBe('2026-01-01');
  expect(porcentaje(null)).toBe('—');
  expect(porcentaje(0)).toBe('0 %');
});
it('valida el rango y los campos requeridos de la versión seleccionada', () => {
  render(
    <Campos
      campos={[
        { tipo: 'numero', requerido: true, etiqueta: 'Lectura', opciones: [], minimo: 0, maximo: 100 },
      ]}
    />,
  );
  const input = screen.getByLabelText(/Lectura/) as HTMLInputElement;
  expect(input.checkValidity()).toBe(false);
  input.value = '200';
  expect(input.checkValidity()).toBe(false);
  input.value = '0';
  expect(input.checkValidity()).toBe(true);
});
it('no representa coordenadas sin celdas autorizadas', () => {
  render(<Mapa puntos={[]} />);
  expect(screen.queryByRole('img')).toBeNull();
});
it('propone una clasificación que debe confirmar la persona', () => {
  expect(sugerir('Arco ELÉCTRICO en el acceso')?.prioridad).toBe('critica');
  expect(sugerir('sin novedad')).toBeNull();
});
