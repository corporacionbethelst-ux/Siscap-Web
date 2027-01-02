import axios from 'axios';
import { api } from './api';
import { uuid, type Catalogos } from './gestionSala';

export type Kit = { uid: number; material: string; cat: Catalogos; token: string; hasta: number };
type Cifrado = { iv: Uint8Array; datos: ArrayBuffer };
type Fila = Cifrado & { id: string; uid: number; fecha: number; estado?: number };
export type Pendiente = Pick<Fila, 'id' | 'fecha' | 'estado'>;
const encoder = new TextEncoder();
const almacen = 'pendientes';
const sesion = 'ss7.campo';
export const tokenActual = () => localStorage.getItem('siscap_token');
export function vigente(k: Kit) {
  return k.token === tokenActual() && Date.now() < k.hasta;
}

async function llave(raw: Uint8Array) {
  return crypto.subtle.importKey('raw', new Uint8Array(raw), 'AES-GCM', false, ['encrypt', 'decrypt']);
}
async function llaveSesion(token: string) {
  return llave(new Uint8Array(await crypto.subtle.digest('SHA-256', encoder.encode('SS7:' + token))));
}
function llaveCuenta(k: Kit) {
  return llave(Uint8Array.from(atob(k.material), (x) => x.charCodeAt(0)));
}

export async function sellar(key: CryptoKey, id: string, valor: unknown) {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const datos = await crypto.subtle.encrypt(
    { name: 'AES-GCM', iv, additionalData: encoder.encode(id) },
    key,
    encoder.encode(JSON.stringify(valor)),
  );
  return { iv, datos };
}
export async function abrir(key: CryptoKey, id: string, c: Cifrado) {
  const raw = await crypto.subtle.decrypt(
    { name: 'AES-GCM', iv: new Uint8Array(c.iv), additionalData: encoder.encode(id) },
    key,
    c.datos,
  );
  return JSON.parse(new TextDecoder().decode(raw));
}

export async function preparar(uid: number, cat: Catalogos) {
  const token = tokenActual();
  if (!token || !crypto.subtle || !window.indexedDB) throw Error();
  const r = await axios.get<{ uid: number; material: string }>('/api/ss/campo', {
    baseURL: api.defaults.baseURL,
    headers: { Authorization: 'Bearer ' + token },
    timeout: 10000,
  });
  if (uid !== r.data.uid || token !== tokenActual()) throw Error();
  const cuerpo = JSON.parse(atob(token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')));
  const hasta = Number(cuerpo.exp) * 1000;
  if (!Number.isFinite(hasta) || hasta <= Date.now()) throw Error();
  const datos = { uid, material: r.data.material, cat, hasta };
  const c = await sellar(await llaveSesion(token), sesion, datos);
  sessionStorage.setItem(
    sesion,
    JSON.stringify({ iv: Array.from(c.iv), datos: Array.from(new Uint8Array(c.datos)) }),
  );
  return { ...datos, token };
}

export async function recuperar() {
  const token = tokenActual();
  if (!token) throw Error();
  const c = JSON.parse(sessionStorage.getItem(sesion) ?? 'null');
  if (!c) throw Error();
  const k: Kit = {
    ...(await abrir(await llaveSesion(token), sesion, {
      iv: new Uint8Array(c.iv),
      datos: new Uint8Array(c.datos).buffer,
    })),
    token,
  };
  if (!vigente(k)) throw Error();
  return k;
}

function conectar() {
  return new Promise<IDBDatabase>((resolve, reject) => {
    const req = indexedDB.open('siscap-ss7', 1);
    req.onupgradeneeded = () =>
      req.result.createObjectStore(almacen, { keyPath: 'id' }).createIndex('cuenta', 'uid');
    req.onerror = () => reject(req.error);
    req.onsuccess = () => resolve(req.result);
  });
}

async function ejecutar<T>(accion: (store: IDBObjectStore) => IDBRequest<T>, escribir = false): Promise<T> {
  const db = await conectar();
  try {
    return await new Promise<T>((resolve, reject) => {
      const tx = db.transaction(almacen, escribir ? 'readwrite' : 'readonly');
      tx.onabort = () => reject(tx.error);
      const trabajo = accion(tx.objectStore(almacen));
      tx.oncomplete = () => resolve(trabajo.result);
    });
  } finally {
    db.close();
  }
}
export async function guardar(k: Kit, campos: Record<string, unknown>) {
  if (!vigente(k)) throw Error();
  const id = uuid();
  const fecha = Date.now();
  const datos = { ...campos, clave: id, observado: campos.observado ?? new Date(fecha).toISOString() };
  const fila: Fila = { id, fecha, uid: k.uid, ...(await sellar(await llaveCuenta(k), id, datos)) };
  await ejecutar((s) => s.add(fila), true);
  return id;
}

export async function listar(k: Kit): Promise<Pendiente[]> {
  if (!vigente(k)) return [];
  // El listado no carga las fotos de la cola completa en memoria.
  const db = await conectar();
  return new Promise((resolve, reject) => {
    const filas: Pendiente[] = [];
    const tx = db.transaction(almacen);
    const cursor = tx.objectStore(almacen).index('cuenta').openCursor(k.uid);
    cursor.onsuccess = () => {
      const fila = cursor.result;
      if (fila) {
        const { id, fecha, estado } = fila.value;
        filas.push({ id, fecha, estado });
        fila.continue();
      }
    };
    tx.onabort = () => reject(tx.error);
    tx.oncomplete = () => resolve(filas.sort((a, b) => a.fecha - b.fecha));
    db.close();
  });
}

async function obtener(k: Kit, id: string) {
  const fila: Fila | undefined = await ejecutar((s) => s.get(id));
  if (!vigente(k) || fila?.uid !== k.uid) return;
  return fila;
}
export async function revisar(k: Kit, id: string) {
  const fila = await obtener(k, id);
  if (!fila) throw Error();
  const r = await abrir(await llaveCuenta(k), id, fila);
  if (!vigente(k)) throw Error();
  return {
    relato: String(r.relato),
    ubicacion: String(r.ubicacion),
    territorio: String(r.territorio_id),
    prioridad: String(r.prioridad),
    fotos: Number(r.fotos?.length ?? 0),
    gps: r.latitud != null,
  };
}

export async function descartar(k: Kit, id: string) {
  async function quitar() {
    if (await obtener(k, id)) await ejecutar((s) => s.delete(id), true);
  }
  return navigator.locks ? navigator.locks.request('ss7-' + id, quitar) : quitar();
}

export async function sincronizar(k: Kit, id: string, manual = false) {
  async function uno() {
    const fila = await obtener(k, id);
    if (!fila || (fila.estado && !manual) || !navigator.onLine) return;
    const contenido = await abrir(await llaveCuenta(k), id, fila);
    if (!vigente(k)) return;
    try {
      const r = await axios.post('/api/ss/campo/' + k.uid + '/hallazgos', contenido, {
        baseURL: api.defaults.baseURL,
        headers: { Authorization: 'Bearer ' + k.token },
        timeout: 35000,
      });
      if (r.status !== 201 || !r.data.id) return;
      await ejecutar((s) => s.delete(id), true);
      return String(r.data.id);
    } catch (e) {
      const status = axios.isAxiosError(e) ? e.response?.status : undefined;
      if (status && status >= 400 && status < 500 && ![401, 408, 429].includes(status)) {
        await ejecutar((s) => s.put({ ...fila, estado: status }), true);
      }
      if (status === 401) throw Error('sesion');
    }
  }
  return navigator.locks ? navigator.locks.request('ss7-' + id, uno) : uno();
}
