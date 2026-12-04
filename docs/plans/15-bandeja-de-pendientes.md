# Plan 15 — Bandeja «Pendientes» (aprobar o rechazar desde un solo lugar)

## Qué se pidió

Una opción en el menú lateral que liste todo lo que hoy espera una aprobación, con contador, y que
permita aprobar (y rechazar donde el flujo actual lo permite) desde ahí.

## Hallazgos (verificados en el código, no solo en las notas previas)

1. **No existe una tabla única de aprobaciones.** Lo pendiente vive en cuatro sitios distintos, cada
   uno con su propia regla de quién aprueba. Por eso la bandeja es un **servicio que agrega**
   (lectura), no una vista SQL ni una tabla nueva: una vista duplicaría reglas de permisos que ya
   viven en cada controller y se desincronizaría en silencio.
2. **`site/` NO es el sitio con menú lateral.** Es el sitio público de presentación del producto
   (HTML estático generado desde `site_src/`, sin sesión ni API). La SPA autenticada, que es la que
   tiene el sidebar, es otro repositorio (`database-api-gateway-frontend`, React). Este plan entrega
   el contrato del backend y su documentación; la pantalla va en ese repositorio (decisión
   pendiente, ver «Pendiente»).
3. **Los jobs de clonado, colación y exportación NO esperan aprobación.** Su estado `pending` es un
   plan recién creado, que se ejecuta con un `confirm_token` firmado en la misma sesión (ver
   `operations_catalog.ACTIVE_STATUSES_BY_KIND`). Tampoco las consultas destructivas de la consola
   SQL: se confirman en el momento con token, no se guardan como solicitud. No entran a la bandeja.
4. **Una versión con un `SELECT` no tiene solicitud de aprobación guardada.** Un `SELECT` no es
   destructivo (`migration_facts`), así que no genera veredicto ni aprobación; aplicarla no pide
   aprobar nada. No se inventa un modelo nuevo: queda como decisión del dueño (ver «Pendiente»).

## Tipos de pendiente

| Tipo (`type`) | Origen (tabla del gateway) | Aprobar | Rechazar | Permiso que exige hoy |
|---|---|---|---|---|
| `destructive_migration` | `model_migration_destructive_verdicts` (veredicto) + `migration_destructive_approvals` (estado) + `managed_databases`/`environments` (qué bases están bloqueadas) | `POST /database-models/{id}/migrations/{version}/destructive-approvals` | no existe (solo se puede revocar lo ya aprobado) | `blueprints.approve_destructive` en cada entorno bloqueante + step-up + persona distinta del creador y del último editor |
| `access_elevation` | `access_change_requests` (`status=pending`) | `POST /access-requests/{id}/approve` | `POST /access-requests/{id}/reject` | `access.admin` + step-up; otro access_admin (cuatro ojos) |
| `capability_grant` | `capability_grants` (`status=pending`) | `POST /capability-grants/{id}/approve` | `POST /capability-grants/{id}/reject` | `access.admin` + step-up; otro access_admin |
| `data_access` | `managed_database_data_credentials` (`data_access_requested_by_id` sin abrir) | `POST /managed-databases/{id}/data-access/approve` | `POST /managed-databases/{id}/data-access/reject` (solo si sigue pendiente; el `DELETE` revoca también lo ya aprobado y no se usa para rechazar) | `data.read` en el entorno de la base + step-up; otro owner |

## Diseño

- `GET /api/v1/pending-approvals?type=&page=&per_page=` → ítems unificados, paginados, y
  `counts` por tipo. `GET /api/v1/pending-approvals/count` → solo el contador del menú (barato).
  `GET /api/v1/pending-approvals/destructive-migrations/{migration_id}` → detalle con el SQL, los
  motivos de destructividad y la huella.
- **Solo lectura.** Cada ítem trae `actions.approve` / `actions.reject` con método y ruta del
  endpoint EXISTENTE. Aprobar y rechazar siguen siendo esos endpoints: mismos permisos, step-up,
  auditoría y compare-and-set. No hay una vía nueva de aprobar, ni por lote.
- **Visibilidad = permiso de aprobar.** Un tipo solo aparece si la persona tiene la capacidad que
  exige su endpoint de aprobar; las máquinas (tokens) no ven nada, porque nunca aprueban. `can_decide`
  y `blocked_reason` salen de las mismas reglas del controller (no se reimplementan).
- **Atado a la huella.** El ítem destructivo lleva `sql_hash` (el `approval_hash` vigente). El
  cliente lo devuelve como `expected_sql_hash`; si el SQL cambió, el endpoint existente responde
  409 `destructive_approval.sql_changed`. Doble aprobación: 409 `destructive_approval.duplicate`.
- **Qué cuenta como pendiente destructivo:** dirección `up`, con veredicto destructivo, en un
  blueprint con alguna base en un entorno que bloquea lo destructivo y cuya versión cacheada
  (`managed_databases.model_version`) es anterior a esa versión, y sin aprobación vigente con la
  huella actual que cubra esa base (de la base o del blueprint). `down` no entra: el plan de
  rollback ya muestra lo que falta cuando se planea. Nunca se abre una base de un cliente.
- **Costo.** Todo sale de tablas del gateway, con una consulta por tipo y tope por página. Para lo
  destructivo, el descubrimiento es SQL sobre los veredictos; el SQL de una versión solo se carga
  para las que ya tienen alguna aprobación (hay que comparar la huella). El contador es barato: usa los
  veredictos guardados y solo completa los que faltan, sin comparar huellas, así que puede quedar por
  encima o por debajo si uno guardado quedó viejo (la lista y el detalle sí lo revalidan con la huella
  de hoy). No
  hace falta migración: los índices UNIQUE existentes cubren las uniones.

## Pendiente (decisión del dueño)

1. `SELECT` de una versión única: hoy no hay nada que aprobar (no existe una solicitud guardada).
   Si se quiere una aprobación para eso, es un modelo nuevo de negocio (quién, cuándo, para qué
   entornos) y no se construyó.
2. Rechazar una migración destructiva no existe en el backend: la bandeja solo ofrece «Aprobar».
   Construirlo (qué estado queda, quién lo ve, si bloquea la versión) también es decisión del dueño.

La pantalla vive en el repo del frontend (`database-api-gateway-frontend`), no en `site/` (público);
consume el contrato de `docs/api-reference.md`, sección «Pendientes».
