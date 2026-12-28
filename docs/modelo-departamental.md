# SISCAP · Modelo departamental de la Fase 1

La revisión `0002_departamentos` añade seis tablas al esquema de 18 tablas de v6.
DPP y Sala Situacional permanecen activos. CENTRAL se registra como próximamente.
Los dos departamentos aún sin nombre quedan fuera del catálogo hasta su definición.

PK indica clave primaria, FK indica clave foránea y UK indica unicidad.

## Operaciones y turnos

```mermaid
erDiagram
    departamentos ||--o{ zonas : clasifica
    departamentos ||--o{ puntos_control : administra
    zonas o|--o{ puntos_control : agrupa
    departamentos ||--o{ usuarios : adscribe
    usuarios o|--o{ sesiones : abre
    puntos_control ||--o{ sesiones : recibe
    sesiones ||--o{ movimientos_personal : registra
    sesiones ||--o{ movimientos_materiales : registra
    sesiones ||--o{ movimientos_visitantes : registra
    departamentos {
        int id PK
        string codigo UK
        string nombre
        string descripcion
        string color
        string estado
        int orden
        string tipo
    }
    zonas {
        int id PK
        int departamento_id FK
        string nombre
    }
    puntos_control {
        int id PK
        int departamento_id FK
        int zona_id FK
        string nombre
    }
    usuarios {
        int id PK
        int departamento_id FK
        string usuario UK
        string rol
    }
    sesiones {
        int id PK
        int departamento_id FK
        int punto_control_id FK
        int usuario_id FK
        string punto_control
        string zona
        string estado
    }
    movimientos_personal {
        int id PK
        int departamento_id FK
        int sesion_id FK
    }
    movimientos_materiales {
        int id PK
        int departamento_id FK
        int sesion_id FK
    }
    movimientos_visitantes {
        int id PK
        int departamento_id FK
        int sesion_id FK
    }
```

- Cada departamento tiene tipo operativo, observación o central y estado activo, próximamente o inactivo. Los nombres de zona y punto son únicos dentro de su departamento. La zona sigue siendo opcional y nunca bloquea un turno.
- Un índice único parcial sobre `punto_control_id` para `estado = 'ACTIVA'` conserva el bloqueo por punto físico. Dos puntos distintos llamados PRINCIPAL pueden operar en departamentos distintos. Un punto físico compartido requeriría un único identificador y una política explícita de uso compartido.
- Guardar `departamento_id` en sesiones y movimientos permite filtrar el histórico aun cuando cambie la adscripción del usuario. La API lo obtiene del recurso autorizado. Claves compuestas `(departamento_id, zona_id)`, `(departamento_id, punto_control_id)` y `(departamento_id, sesion_id)` apuntan a pares únicos `(departamento_id, id)` en sus respectivos padres. Impiden mezclar departamentos. Conservar los nombres históricos y añadir índices por departamento y fecha.
- Durante la transición, las consultas ORM de la API v6 se limitan a la operación de DPP. El cambio de ámbito en JWT y los permisos de gestión de Central corresponden a la Fase 2. No habilitar nuevas áreas operativas hasta completar esa autorización.

## Visibilidad, auditoría y maestros

```mermaid
erDiagram
    departamentos ||--o{ alcances_sala : observa_desde
    departamentos ||--o{ alcances_sala : visible_en
    usuarios o|--o{ eventos : actua
    sesiones o|--o{ eventos : contextualiza
    eventos ||--o{ eventos_departamentos : afecta
    departamentos ||--o{ eventos_departamentos : registra
    usuarios o|--o{ importacion_logs : ejecuta
    departamentos ||--o{ importacion_logs : recibe
    departamentos ||--o{ permisos_personal : autoriza
    personal ||--o{ permisos_personal : comparte
    departamentos ||--o{ permisos_visitantes : autoriza
    visitantes ||--o{ permisos_visitantes : comparte
    departamentos ||--o{ permisos_vehiculos : autoriza
    vehiculos ||--o{ permisos_vehiculos : comparte
    alcances_sala {
        int sala_id PK, FK
        int departamento_visible_id PK, FK
    }
    eventos {
        int id PK
        int actor_id FK
        int sesion_id FK
        string usuario
        string accion
        string razon
        datetime instante
    }
    eventos_departamentos {
        int evento_id PK, FK
        int departamento_id PK, FK
    }
    importacion_logs {
        int id PK
        int usuario_id FK
        int departamento_id FK
    }
    personal {
        int id PK
        string cedula UK
    }
    permisos_personal {
        int departamento_id PK, FK
        int identidad_id PK, FK
        boolean puede_editar
    }
    visitantes {
        int id PK
        string cedula UK
    }
    permisos_visitantes {
        int departamento_id PK, FK
        int identidad_id PK, FK
        boolean puede_editar
    }
    vehiculos {
        int id PK
        string placa UK
    }
    permisos_vehiculos {
        int departamento_id PK, FK
        int identidad_id PK, FK
        boolean puede_editar
    }
```

- Cada catálogo mantiene su identidad global por cédula o placa. Personal y visitantes siguen siendo catálogos distintos. La migración conserva los identificadores y evita fusionar fichas históricas.
- La existencia de una asignación permite consultar la ficha desde el departamento. La edición requiere además `puede_editar` y el rol correspondiente. Los registros anteriores y las altas de v6 reciben asignación a DPP. Una importación sin permiso se registra como error de fila sin sobrescribir ni duplicar la identidad. Las altas manuales detectan conflictos.
- Sala tiene acceso inicial de lectura a DPP. Las rutas de proyección de Sala comprueban esa asignación para el observador. El usuario ADMIN conserva sus permisos. Los movimientos quedan vinculados al departamento de la sesión aunque cambien las asignaciones de los catálogos.
- Los eventos admiten varios departamentos afectados y conservan usuario y detalle originales. Si el texto histórico no identifica al actor se mantiene `actor_id` vacío. Los nuevos cierres, liberaciones y aperturas forzadas registran el actor, el alcance y el motivo aportado.
- Gerencias, empresas, condiciones, direcciones, estatus y turnos siguen como referencias compartidas.

## Siguientes fases

El Departamento Central se dedicará a consolidación y gestión auditada. Su primera vista tendrá actualizaciones en tiempo real. La API de consolidación, las credenciales con ámbito departamental y la interfaz quedan pendientes de sus fases respectivas.

Consultar la [guía de migraciones](../backend/migrations/README) para el ensayo, la conciliación de nombres históricos y la reversión.
