"""
Motor de importación UPSERT (Insert or Update) usando PostgreSQL nativo.
Procesa archivos fila por fila con lógica anti-duplicados robusta.
"""
import json
import re
import time
from typing import TypedDict

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.orm import Session

from app.models.models import (
    Condicion,
    Direccion,
    EmpresaForanea,
    Gerencia,
    ImportacionLog,
    PermisoPersonal,
    PermisoVehiculo,
    PermisoVisitante,
    Personal,
    PuntoControl,
    Vehiculo,
    Visitante,
    Zona,
    id_departamento,
)


def limpiar_texto(valor) -> str:
    """Limpia el texto: elimina caracteres nulos, convierte a string y quita espacios."""
    if valor is None:
        return ""
    return str(valor).replace('\x00', '').replace('\r', '').strip()


def normalizar_placa(placa: str) -> str:
    if not placa:
        return ""
    return placa.upper().replace(" ", "").replace("-", "").strip()


def normalizar_cedula(cedula: str) -> str:
    if not cedula:
        return ""
    cedula = cedula.strip().upper()
    for prefijo in ["V-", "E-", "V ", "E ", "V:", "E:"]:
        cedula = cedula.removeprefix(prefijo)
    return cedula.strip()


class TipoMaestro(TypedDict):
    nombre: str
    descripcion: str
    columna_clave: str
    columnas_requeridas: list[str]
    mapeo_columnas: dict[str, list[str]]


TIPOS_IMPORTACION: dict[str, TipoMaestro] = {
    "PERSONAL": {
        "nombre": "Personal Activo",
        "descripcion": "Empleados, contratistas y personal interno",
        "columna_clave": "cedula",
        "columnas_requeridas": ["cedula", "nombres"],
        "mapeo_columnas": {
            "cedula": ["cedula", "cédula", "ci", "cedula_rif", "identificacion"],
            "nombres": ["nombres", "nombre", "nombres y apellidos", "nombre completo", "nombre_completo"],
            "empresa": ["empresa", "compania", "compañia", "razon_social"],
            "gerencia": ["gerencia", "gerencias", "departamento", "area", "área"],
            "tipo": ["tipo", "tipo_personal", "categoria", "categoría"],
            "estatus": ["estatus", "estado", "status"],
        }
    },
    "VEHICULOS": {
        "nombre": "Vehículos",
        "descripcion": "Vehículos registrados con sus datos",
        "columna_clave": "placa",
        "columnas_requeridas": ["placa"],
        "mapeo_columnas": {
            "placa": ["placa", "placas", "matricula", "matrícula"],
            "modelo": ["modelo"],
            "marca": ["marca", "make"],
            "color": ["color"],
            "serial": ["serial", "chasis", "vin", "serial_carroceria"],
            "anio": ["anio", "año", "year", "modelo_anio"],
            "condicion": ["condicion", "condición", "estatus", "estado"],
            "observacion": ["observacion", "observación", "obs", "notas"],
        }
    },
    "VISITANTES": {
        "nombre": "Visitantes",
        "descripcion": "Visitantes frecuentes y contactos",
        "columna_clave": "cedula",
        "columnas_requeridas": ["cedula", "nombres"],
        "mapeo_columnas": {
            "cedula": ["cedula", "cédula", "ci", "identificacion"],
            "nombres": ["nombres", "nombre", "nombres y apellidos"],
            "empresa": ["empresa", "compania", "compañia"],
            "telefono": ["telefono", "teléfono", "tel", "celular", "movil"],
            "tipo_visitante": ["tipo", "tipo_visitante", "categoria"],
        }
    },
    "PUNTOS_CONTROL": {
        "nombre": "Puntos de Control",
        "descripcion": "Puntos o puestos de seguridad (con zona opcional)",
        "columna_clave": "nombre",
        "columnas_requeridas": ["nombre"],
        "mapeo_columnas": {
            "nombre": ["nombre", "punto", "punto de control", "punto_control"],
            "zona": ["zona", "zona_geografica", "zona geografica", "ubicacion"],
        }
    },
    "GERENCIAS": {
        "nombre": "Gerencias",
        "descripcion": "Gerencias o departamentos",
        "columna_clave": "nombre",
        "columnas_requeridas": ["nombre"],
        "mapeo_columnas": {
            "nombre": ["nombre", "gerencia", "gerencias", "departamento"],
        }
    },
    "EMPRESAS_FORANEAS": {
        "nombre": "Empresas Foráneas",
        "descripcion": "Empresas externas o contratistas",
        "columna_clave": "nombre",
        "columnas_requeridas": ["nombre"],
        "mapeo_columnas": {
            "nombre": ["nombre", "empresa", "empresas", "empresa_foranea", "razon_social"],
        }
    },
    "CONDICIONES": {
        "nombre": "Condiciones",
        "descripcion": "Condiciones de vehículos o equipos",
        "columna_clave": "nombre",
        "columnas_requeridas": ["nombre"],
        "mapeo_columnas": {
            "nombre": ["nombre", "condicion", "condición"],
        }
    },
    "DIRECCIONES": {
        "nombre": "Direcciones",
        "descripcion": "Direcciones o ubicaciones",
        "columna_clave": "nombre",
        "columnas_requeridas": ["nombre"],
        "mapeo_columnas": {
            "nombre": ["nombre", "direccion", "dirección", "ubicacion", "ubicación"],
        }
    },
    "ZONAS": {
        "nombre": "Zonas Geográficas",
        "descripcion": "Zonas o regiones donde opera el sistema",
        "columna_clave": "nombre",
        "columnas_requeridas": ["nombre"],
        "mapeo_columnas": {
            "nombre": ["nombre", "zona", "zona_geografica"],
            "descripcion": ["descripcion", "descripción", "detalle"],
        }
    },
}


def mapear_columnas(columnas_archivo: list[str], tipo: str) -> dict[str, str | None]:
    """Mapea las columnas del archivo, tolerante a sufijos numéricos (ej: Cédula__998)."""
    config = TIPOS_IMPORTACION.get(tipo)
    if not config:
        raise ValueError(f"Tipo de importación desconocido: {tipo}")

    mapeo: dict[str, str | None] = {}
    columnas_normalizadas = {}
    for c in columnas_archivo:
        if not c:
            continue
        c_lower = c.lower().strip()
        c_clean = re.sub(r'__\d+$', '', c_lower)
        c_clean = re.sub(r'_\d+$', '', c_clean)
        columnas_normalizadas[c_clean] = c

    for campo_sistema, posibles_nombres in config["mapeo_columnas"].items():
        mapeo[campo_sistema] = None
        for nombre_posible in posibles_nombres:
            if nombre_posible.lower().strip() in columnas_normalizadas:
                mapeo[campo_sistema] = columnas_normalizadas[nombre_posible.lower().strip()]
                break
    return mapeo


def validar_columnas_requeridas(mapeo: dict[str, str | None], tipo: str) -> tuple[bool, list[str]]:
    config = TIPOS_IMPORTACION[tipo]
    errores = [
        f"Columna requerida '{col_req}' no encontrada"
        for col_req in config["columnas_requeridas"]
        if not mapeo.get(col_req)
    ]
    return len(errores) == 0, errores


def procesar_importacion(
    db: Session, tipo: str, filas: list[dict], mapeo: dict[str, str | None],
    usuario_id: int, usuario_nombre: str, nombre_archivo: str, ruta_archivo: str, tamano_kb: int
) -> ImportacionLog:
    inicio_tiempo = time.time()
    insertados = 0
    actualizados = 0
    omitidos = 0
    detalles_error = []

    for numero, fila in enumerate(filas, start=1):
        try:
            # El SAVEPOINT incluye el flush de altas y cambios ORM al salir.
            # Un fallo de la fila revierte solo sus escrituras.
            with db.begin_nested():
                resultado = _procesar_fila(db, tipo, fila, mapeo)
        except (ValueError, DataError, IntegrityError) as e:
            detalles_error.append({
                "fila": numero + 1,  # La primera fila contiene los encabezados.
                "error": str(e) if isinstance(e, ValueError) else str(e.orig).strip(),
                "datos": {k: fila.get(v, "") for k, v in mapeo.items() if v}
            })
        else:
            if resultado == "INSERT":
                insertados += 1
            elif resultado == "UPDATE":
                actualizados += 1
            elif resultado == "SKIP":
                omitidos += 1

        # Un fallo al confirmar el lote debe interrumpir la importación.
        # El último lote se confirma junto con su registro de auditoría.
        if numero % 100 == 0 and numero < len(filas):
            db.commit()

    errores = len(detalles_error)
    tiempo_total = int(time.time() - inicio_tiempo)
    estado = "COMPLETADO" if errores == 0 else ("PARCIAL" if (insertados + actualizados) > 0 else "FALLIDO")

    log = ImportacionLog(
        nombre_archivo=nombre_archivo,
        tipo_importacion=tipo,
        usuario_id=usuario_id,
        usuario_nombre=usuario_nombre,
        total_filas=len(filas),
        insertados=insertados,
        actualizados=actualizados,
        omitidos=omitidos,
        errores=errores,
        detalles_error=json.dumps(detalles_error, ensure_ascii=False),
        estado=estado,
        ruta_archivo=ruta_archivo,
        tamano_archivo_kb=tamano_kb,
        tiempo_procesamiento_seg=tiempo_total
    )

    db.add(log)
    db.commit()
    db.refresh(log)
    return log


def _procesar_fila(db: Session, tipo: str, fila: dict, mapeo: dict[str, str | None]) -> str:
    valores = {campo: limpiar_texto(fila.get(col)) for campo, col in mapeo.items() if col}

    config = TIPOS_IMPORTACION[tipo]
    for col_req in config["columnas_requeridas"]:
        if not valores.get(col_req):
            raise ValueError(f"Campo requerido '{col_req}' está vacío")

    if tipo == "PERSONAL":
        return _upsert_personal(db, valores)
    elif tipo == "VEHICULOS":
        return _upsert_vehiculos(db, valores)
    elif tipo == "VISITANTES":
        return _upsert_visitantes(db, valores)
    elif tipo == "ZONAS":
        return _upsert_zonas(db, valores)
    elif tipo == "PUNTOS_CONTROL":
        return _upsert_puntos_control(db, valores)
    elif tipo in ["GERENCIAS", "EMPRESAS_FORANEAS", "CONDICIONES", "DIRECCIONES"]:
        return _upsert_catalogo(db, tipo, valores)
    else:
        raise ValueError(f"Tipo no soportado: {tipo}")


def _guardar_identidad(db, modelo, permiso, clave, datos):
    """La unicidad es global. Un alta otorga acceso al departamento, una edición lo requiere."""
    tabla = modelo.__table__
    identidad_id = db.scalar(select(tabla.c.id).where(tabla.c[clave] == datos[clave]))
    stmt = insert(modelo).values(**datos)
    if identidad_id is None:
        identidad_id = db.scalar(stmt.returning(modelo.id))
        db.add(permiso(identidad_id=identidad_id, puede_editar=True))
        return "INSERT"

    acceso = db.query(permiso).filter_by(
        departamento_id=db.info.get("escritura", id_departamento()), identidad_id=identidad_id, puede_editar=True,
    ).with_for_update().first()
    if not acceso:
        raise ValueError("Identidad sin permiso de edición en el departamento")
    db.execute(stmt.on_conflict_do_update(index_elements=[clave], set_=datos))
    return "UPDATE"


def _upsert_personal(db: Session, valores: dict) -> str:
    cedula = normalizar_cedula(valores["cedula"])
    nombres = valores["nombres"].upper()
    empresa = valores.get("empresa", "").upper() or None
    gerencia = valores.get("gerencia", "").upper() or None
    tipo = valores.get("tipo", "INTERNO").upper()
    estatus = valores.get("estatus", "ACTIVO").upper()

    datos = dict(cedula=cedula, nombres=nombres, empresa=empresa, gerencia=gerencia, tipo=tipo, estatus=estatus)
    return _guardar_identidad(db, Personal, PermisoPersonal, "cedula", datos)


def _upsert_vehiculos(db: Session, valores: dict) -> str:
    placa = normalizar_placa(valores["placa"])

    datos = {
        "placa": placa, "modelo": valores.get("modelo") or None, "marca": valores.get("marca") or None,
        "color": valores.get("color") or None, "serial": valores.get("serial") or None,
        "anio": valores.get("anio") or None, "condicion": valores.get("condicion") or None,
        "observacion": valores.get("observacion") or None
    }

    return _guardar_identidad(db, Vehiculo, PermisoVehiculo, "placa", datos)


def _upsert_visitantes(db: Session, valores: dict) -> str:
    cedula = normalizar_cedula(valores["cedula"])
    nombres = valores["nombres"].upper()

    datos = {
        "cedula": cedula, "nombres": nombres,
        "empresa": valores.get("empresa", "").upper() or None,
        "telefono": valores.get("telefono") or None,
        "tipo_visitante": valores.get("tipo_visitante", "VISITANTE").upper()
    }

    return _guardar_identidad(db, Visitante, PermisoVisitante, "cedula", datos)


def _upsert_catalogo(db: Session, tipo: str, valores: dict) -> str:
    nombre = valores["nombre"].strip().upper()
    modelos = {
        "PUNTOS_CONTROL": PuntoControl, "GERENCIAS": Gerencia, "EMPRESAS_FORANEAS": EmpresaForanea,
        "CONDICIONES": Condicion, "DIRECCIONES": Direccion,
    }
    modelo = modelos[tipo]
    existente = db.query(modelo).filter(modelo.nombre == nombre).first()

    if existente:
        return "SKIP"
    else:
        db.execute(insert(modelo).values(nombre=nombre))
        return "INSERT"

def _upsert_zonas(db: Session, valores: dict) -> str:
    """UPSERT para Zonas Geográficas (clave: nombre)."""
    nombre = valores["nombre"].strip().upper()
    descripcion = valores.get("descripcion", "").strip() or None

    existente = db.query(Zona).filter(Zona.nombre == nombre).first()
    if existente:
        if descripcion:
            existente.descripcion = descripcion
            return "UPDATE"
        return "SKIP"
    else:
        db.add(Zona(nombre=nombre, descripcion=descripcion, estatus="ACTIVO"))
        return "INSERT"


def _upsert_puntos_control(db: Session, valores: dict) -> str:
    """UPSERT para Puntos de Control con lookup automático de zona."""
    nombre = valores["nombre"].strip().upper()
    zona_nombre = valores.get("zona", "").strip().upper()

    # Lookup de zona_id (si se especificó zona)
    zona_id = None
    if zona_nombre:
        zona = db.query(Zona).filter(Zona.nombre == zona_nombre).first()
        if zona:
            zona_id = zona.id
        else:
            raise ValueError(
                f"La zona '{zona_nombre}' no existe. "
                f"Importe primero el archivo de ZONAS."
            )

    existente = db.query(PuntoControl).filter(PuntoControl.nombre == nombre).first()
    if existente:
        existente.zona_id = zona_id
        return "UPDATE"
    else:
        db.add(PuntoControl(nombre=nombre, zona_id=zona_id, estatus="ACTIVO"))
        return "INSERT"

def obtener_tipos_disponibles() -> list[dict]:
    return [
        {"codigo": codigo, "nombre": config["nombre"], "descripcion": config["descripcion"],
         "columna_clave": config["columna_clave"], "columnas_requeridas": config["columnas_requeridas"]}
        for codigo, config in TIPOS_IMPORTACION.items()
    ]
