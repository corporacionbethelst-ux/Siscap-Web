# SISCAP · Modelo propuesto para la Fase 1

**Pendiente de aprobación.** La migración `0001_siscap_v6` únicamente representa v6.
Los diagramas muestran las claves y relaciones propuestas que cambian el alcance de los datos.
PK indica clave primaria, FK indica clave foránea y UK indica unicidad.

## Operaciones y turnos

```mermaid
erDiagram
    departamentos ||--o{ zonas : clasifica
    departamentos ||--o{ puntos_control : administra
    zonas o|--o{ puntos_control : agrupa
    departamentos ||--o{ usuarios : adscribe
    usuarios ||--o{ sesiones : abre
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
- Para cada operación se validan usuario activo, rol, departamento y autorización sobre la sesión solicitada. El operador tiene un único departamento. Las credenciales reflejan el ámbito y el servidor vuelve a verificarlo.

## Visibilidad, auditoría y maestros

```mermaid
erDiagram
    departamentos ||--o{ alcances_sala : observa_desde
    departamentos ||--o{ alcances_sala : visible_en
    usuarios ||--o{ eventos : actua
    sesiones o|--o{ eventos : contextualiza
    eventos ||--o{ eventos_departamentos : afecta
    departamentos ||--o{ eventos_departamentos : registra
    usuarios ||--o{ importacion_logs : ejecuta
    departamentos ||--o{ importacion_logs : recibe
    departamentos ||--o{ personal : administra
    departamentos ||--o{ visitantes : administra
    departamentos ||--o{ vehiculos : administra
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
        int departamento_id FK
        string cedula
    }
    visitantes {
        int id PK
        int departamento_id FK
        string cedula
    }
    vehiculos {
        int id PK
        int departamento_id FK
        string placa
    }
```

- Sala Situacional comienza con acceso de lectura a DPP. El gestor central consulta todos los departamentos. Las acciones de gestión requieren permisos explícitos. Cada lectura o escritura transversal registra actor, alcance, acción, motivo e instante, incluso sin sesión. Los eventos históricos conservan el usuario textual si no se identifica al actor de forma inequívoca.
- **Decisión propuesta para aprobación** — maestros privados por departamento. Unicidad de `(departamento_id, cedula)` en personal y visitantes, y de `(departamento_id, placa)` en vehículos. El motor UPSERT utilizaría esas mismas claves. Central agrega movimientos y distingue registros por departamento. Si se necesitan conteos de personas únicas entre áreas, conviene usar identidades globales y tablas de asignación con permisos por departamento. Esa alternativa debe decidirse antes de migrar.
- Gerencias, empresas, condiciones, direcciones, estatus y turnos seguirían como referencias compartidas. No se presupone una jerarquía entre gerencias y departamentos.

## Transición propuesta

1. Ensayar en una copia restaurada, inventariar puntos por nombre normalizado y detener la migración si hay sesiones sin coincidencia o con coincidencias ambiguas. Resolverlas sin descartar historia.
2. Crear los departamentos por código estable. Asociar la operación histórica, eventos y maestros a DPP. Mantener los operadores en DPP, adscribir observadores a Sala con acceso inicial a DPP y revisar los administradores sin elevar privilegios automáticamente.
3. Completar claves por lotes repetibles, comparar totales y detectar discrepancias entre sesiones, puntos y movimientos. Validar primero las claves nuevas y el bloqueo antes de sustituir el índice anterior.
4. Probar la reversión en copia aislada. Si ya hay datos de varios departamentos con nombres o identificadores coincidentes, detener el retorno al esquema global y usar el plan de respaldo y conciliación aprobado. Nunca fusionar ni eliminar registros automáticamente.

Antes de implementar quedan por acordar los dos nombres y funciones, el alcance operativo de Central, la política de maestros y la necesidad de actualizaciones en tiempo real.
