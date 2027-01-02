import { useQuery } from '@tanstack/react-query';
import { api } from '../../../services/api';
import { fecha, corto, nombres, mensaje } from '../../../services/gestionSala';
import './coincidencias.css';

type Similar = {
  id: string;
  caso_id?: string;
  codigo?: string;
  estado: string;
  observado: string;
  relato: number;
  lugar: number;
  diferencia_min: number;
};
type Resultado = { total: number; items: Similar[] };

export default function Coincidencias({
  id,
  central = false,
  abrir,
}: {
  id: string;
  central?: boolean;
  abrir: (caso: boolean, id: string) => void;
}) {
  const ruta = (central ? '/api/central/ss' : '/api/ss') + '/hallazgos/' + id + '/coincidencias';
  const q = useQuery({
    queryKey: ['ss', ruta],
    queryFn: async ({ signal }) => (await api.get<Resultado>(ruta, { signal, timeout: 12000 })).data,
    retry: false,
    refetchInterval: 30000,
    gcTime: 0,
  });
  if (q.error) return <p role="alert">No se pudieron comprobar coincidencias. {mensaje(q.error)}</p>;
  if (!q.data) return <small>Buscando reportes similares…</small>;
  const { items, total } = q.data;
  return (
    <section className="ss7-similares">
      <h3>Posibles duplicados · {total}</h3>
      {!total ? (
        <small>Sin coincidencias cercanas del mismo tipo y territorio en un margen de 48 horas.</small>
      ) : (
        <>
          <p>
            Compare el lugar y la descripción antes de decidir. Los porcentajes miden palabras compartidas.{' '}
            {total > 10 && 'Se muestran las diez coincidencias más cercanas.'}
          </p>
          {items.map((x) => (
            <article key={x.id}>
              <b>
                {corto(x.id)} · {nombres[x.estado] ?? x.estado}
              </b>
              <small>
                Observación · {fecha(x.observado)} · Diferencia de {x.diferencia_min} min
              </small>
              <small>
                Lugar {x.lugar} % · Descripción {x.relato} %
              </small>
              <div>
                <button type="button" onClick={() => abrir(false, x.id)}>
                  Ver reporte
                </button>
                {x.caso_id && (
                  <button type="button" onClick={() => abrir(true, x.caso_id!)}>
                    Ver caso {x.codigo}
                  </button>
                )}
              </div>
            </article>
          ))}
          {!central && (
            <p>
              Si corresponde al mismo hecho, usa «Vincular a un caso existente» y comprueba el código. Si los
              dos están pendientes, abre primero un caso con uno de ellos.
            </p>
          )}
        </>
      )}
    </section>
  );
}
