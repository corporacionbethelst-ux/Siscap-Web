from passlib.context import CryptContext
from sqlalchemy.orm import Session

from app.models.models import AlcanceSala, Departamento, Turno, Usuario, Zona, id_departamento

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def seed_departamentos(db: Session):
    """Completar solo departamentos institucionales faltantes. No sobrescribir permisos configurados."""
    iniciales = (
        ("DPP", "Departamento de Protección y Prevención", "operativo", "activo", 1, "#2563EB"),
        ("SS", "Departamento de Sala Situacional", "observacion", "activo", 2, "#059669"),
        ("CENTRAL", "Departamento Central", "central", "activo", 3, "#075985"),
    )
    existentes = {d.codigo: d for d in db.query(Departamento)}
    nuevo = "SS" not in existentes
    for codigo, nombre, tipo, estado, orden, color in iniciales:
        if codigo not in existentes:
            depto = Departamento(codigo=codigo, nombre=nombre, tipo=tipo, estado=estado, orden=orden, color=color)
            db.add(depto)
            existentes[codigo] = depto
    db.flush()
    if nuevo:
        db.add(AlcanceSala(sala_id=existentes["SS"].id, departamento_visible_id=existentes["DPP"].id))
        db.flush()


def seed_database(db: Session, *, production: bool, admin_password: str | None = None):
    """Carga datos iniciales si la BD está vacía."""
    try:
        seed_departamentos(db)
        # 1. Turnos por defecto
        if db.query(Turno).count() == 0:
            turnos = [
                Turno(
                    codigo="24H", nombre="24 HORAS (7AM-7AM)", hora_inicio="07:00",
                    hora_fin="07:00", duracion_horas=24, cruza_medianoche=True,
                    descripcion="Jornada completa",
                ),
                Turno(
                    codigo="D", nombre="DIURNO (7AM-3PM)", hora_inicio="07:00",
                    hora_fin="15:00", duracion_horas=8, cruza_medianoche=False,
                    descripcion="Turno diurno",
                ),
                Turno(
                    codigo="V", nombre="VESPERTINO (3PM-11PM)", hora_inicio="15:00",
                    hora_fin="23:00", duracion_horas=8, cruza_medianoche=False,
                    descripcion="Turno vespertino",
                ),
                Turno(
                    codigo="N", nombre="NOCTURNO (11PM-7AM)", hora_inicio="23:00",
                    hora_fin="07:00", duracion_horas=8, cruza_medianoche=True,
                    descripcion="Turno nocturno",
                ),
            ]
            db.add_all(turnos)

        # 2. Usuarios por defecto
        usuarios = db.query(Usuario).execution_options(identificar_usuario=True)
        if production:
            # Solo aprovisionar una instalación nueva, nunca cambiar una cuenta existente.
            if usuarios.first() is None:
                if not admin_password or len(admin_password.strip()) < 12 or len(admin_password.encode()) > 72:
                    raise RuntimeError("Defina SISCAP_ADMIN_PASSWORD de al menos 12 caracteres y hasta 72 bytes")
                db.add(Usuario(
                    usuario="admin", password=pwd_context.hash(admin_password),
                    nombre_completo="Administrador del Sistema", rol="ADMIN",
                ))
        else:
            if usuarios.filter(Usuario.usuario == "admin").count() == 0:
                db.add(Usuario(
                    usuario="admin", password=pwd_context.hash("admin123"),
                    nombre_completo="Administrador del Sistema", rol="ADMIN",
                ))
            if usuarios.filter(Usuario.usuario == "operador").count() == 0:
                db.add(Usuario(
                    usuario="operador", password=pwd_context.hash("operador123"),
                    nombre_completo="Operador del Sistema", rol="OPERADOR",
                ))
            # Usuario demo del módulo Sala Situacional (SOLO LECTURA global de DPP)
            if usuarios.filter(Usuario.usuario == "sala").count() == 0:
                db.add(Usuario(
                    usuario="sala", password=pwd_context.hash("sala123"),
                    nombre_completo="Observador Sala Situacional", rol="OBSERVADOR_SALA",
                    departamento_id=id_departamento("SS"),
                ))

        # NUEVO: Zonas geográficas
        if db.query(Zona).count() == 0:
            zonas = [
                Zona(nombre="MACAGUA", descripcion="Zona industrial Macagua"),
                Zona(nombre="TOCOMA", descripcion="Zona Tocoma"),
                Zona(nombre="GURI", descripcion="Zona Guri - Central Hidroeléctrica"),
                Zona(nombre="CARUACHI", descripcion="Zona Caruachi - Central Hidroeléctrica"),
                Zona(nombre="EDIFICIO SEDE", descripcion="Edificio sede corporativo"),
                Zona(nombre="TORRE CORPORATIVA", descripcion="Torre corporativa"),
            ]
            db.add_all(zonas)

        db.commit()
    except Exception:
        db.rollback()
        raise
