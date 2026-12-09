# Plan 16 — Bases sin blueprint visibles para agentes (MCP)

> **REEMPLAZADO por el [plan 18](18-bases-sin-blueprint-por-permiso-de-token.md).** La asignación
> directa base→proyecto (`project_managed_databases`, `PUT`/`DELETE .../agent-project`) contradice
> la regla del dueño: *los proyectos son dueños de blueprints, no de bases*. Se retiró; lo que
> sigue queda como historia de la decisión y NO describe el código vigente.

## Problema

Hoy el gate del MCP (`app/controllers/target_resolution.py`) decide a qué proyecto pertenece una
base **solo a través de su blueprint**: `JOIN DatabaseModel` + `JOIN ProjectDatabaseModel` +
blueprint exclusivo de un proyecto. Una base adoptada sin blueprint (`ManagedDatabase.model_id`
nulo, legal según `AdoptDatabaseIn`) es invisible para todo token aunque tenga el opt-in de
agentes y su entorno lo permita. Caso real: `dev_whmcs` (staging, opt-in activo, sin blueprint).
Ver `docs/development/analisis-mcp-inventario-vacio.md` (condición 3, defectos D1–D3).

## Decisión de diseño (recomendada)

Una base sin blueprint se asigna **explícitamente a un solo proyecto**. No se vuelve visible
para todos los tokens: eso entregaría la estructura y los datos de una base a agentes de
proyectos ajenos, que es justo la fuga que el gate evita.

- Nueva tabla `project_managed_databases` (`project_id`, `managed_database_id` UNIQUE,
  `created_by`, `created_at`), con COMMENT. UNIQUE en la base = pertenece a exactamente un
  proyecto, el mismo invariante que hoy cumple el blueprint exclusivo.
- La ruta directa aplica **solo si `ManagedDatabase.model_id IS NULL`**. Si la base recibe
  blueprint después, manda el blueprint (no hay dos fuentes de verdad para la misma base).
- Los ejes de política no cambian: entorno con `allows_agent_access`, `agent_access_allowed`,
  `agent_access_blocked = false`, credencial de solo lectura verificada.

## Cambios

1. **Una sola regla de pertenencia.** Reemplazar las copias del criterio (líneas ~147, ~273,
   ~1524, ~1624, ~1828 de `target_resolution.py`) por un único helper, p. ej.
   `_project_database_ids(session, project_id)`, que devuelve la unión de:
   (a) bases con blueprint vinculado al proyecto y a ningún otro (regla actual), y
   (b) bases con `model_id IS NULL` y fila en `project_managed_databases` para ese proyecto.
   `reachable_databases` y `resolve_agent_database` filtran `ManagedDatabase.id IN (helper)`;
   los JOIN a `DatabaseModel`/`ProjectDatabaseModel` pasan a OUTER (el blueprint es opcional en
   la salida: `model_id`, `model_slug`, `model_version` ya admiten `None`).
   Respuesta para una base fuera del proyecto: sigue siendo `mcp.not_found`, mismo número de
   consultas.
2. **Herramientas de blueprint** (`list_blueprints`, migraciones): sin cambios; una base sin
   blueprint no aporta blueprints.
3. **Endpoint de administración** para asignar y quitar el proyecto de una base sin blueprint
   (mismo rol que `PUT /managed-databases/{id}/agent-access`), con auditoría fail-closed
   (quién, cuándo, base, proyecto anterior y nuevo). Rechaza si la base tiene blueprint o si ya
   pertenece a otro proyecto (hay que quitarla primero).
4. **Lectura del estado (D1):** `ManagedDatabaseOut` expone `agent_access_allowed`,
   `agent_access_blocked` y el proyecto directo, para poder diagnosticar sin entrar a la BD de
   metadatos.
5. **Mensajes y docs (D2, D3):** checklist de `docs/features/mcp-para-colaboradores.md` con
   todas las condiciones reales (incluida "blueprint o proyecto directo"); el `note` de
   `list_databases` deja de nombrar una sola causa.
6. **Migración Alembic** nueva (nunca editar una aplicada), con downgrade.
7. **Frontend** (`database-api-gateway-frontend`): selector de proyecto en la ficha de una base
   sin blueprint. Tarea aparte, después del backend.

## Diseño de seguridad (Security Decisions, paso 0)

- Quién: solo el rol que hoy administra el opt-in de agentes (mínimo privilegio).
- Step-up / segundo aprobador: no se agregan; es un cambio de alcance de lectura en staging y ya
  exige el opt-in por base. Si se usa en entornos con datos reales, reevaluar.
- Idempotencia: asignar el mismo proyecto dos veces no crea filas ni eventos duplicados.
- Auditoría: cada asignación y retiro.
- Caminos fuera del código: escribir directo en la BD de metadatos sigue siendo posible; queda
  documentado.

## Pruebas (dirigidas)

- Base sin blueprint + asignada al proyecto A + opt-in: la ve el token de A; el de B recibe
  `not_found` en listado y por id.
- Base sin blueprint y sin asignación: invisible para todos.
- Base sin blueprint asignada, pero entorno sin agentes / sin opt-in / vetada: negada con su
  código (no `not_found`) para A.
- Base con blueprint del proyecto B y fila directa a A: la ve solo B (manda el blueprint).
- Blueprint compartido entre dos proyectos: sigue invisible (no se rompe el arreglo de la fuga).
- Endpoint: rechaza base con blueprint, base ya asignada a otro proyecto, rol sin permiso; deja
  auditoría; es idempotente.
- Regresión: las 4 bases de Cirox con blueprint siguen visibles igual.

## Fuera de alcance

Push, merge y despliegue a `datum.cero208.mx` (los decide el dueño). Cambios al frontend.

## Estado de la implementación

Backend hecho: tabla `project_managed_databases` (migración `a8c0e2f4b6d9`, con downgrade),
helper único `_project_database_ids`, `PUT`/`DELETE /managed-databases/{id}/agent-project`
(`environments.write`), `agent_project_id` en `ManagedDatabaseOut` y docs. Las herramientas de
blueprint no cambian (el criterio de blueprint exclusivo sigue en `_exclusive_model_ids`).

Decisiones al implementar: quitar la asignación se audita best-effort (solo reduce alcance);
`agent_project_id` solo informa la fila mientras la base no tiene blueprint; las bases borradas
y los proyectos borrados sueltan sus asignaciones.

**Pendiente (fuera de alcance):** frontend (selector de proyecto en la ficha de una base sin
blueprint) y aplicar la migración en los entornos compartidos.

## Ajustes tras la revisión ciega (jueces A y B)

Los dos jueces aprobaron: no hay fuga entre proyectos. Aplicado lo que confirmaron ambos:

- **Sin reactivación silenciosa:** cuando una base con asignación directa recibe blueprint
  (`update_database`, el único camino que cambia `model_id` de una base existente), la fila de
  `project_managed_databases` se borra en la misma transacción y se audita
  (`managed_database.agent_project_retired_by_blueprint`). Si luego se quita el blueprint, la base
  NO vuelve al proyecto anterior: hay que asignarla de nuevo con `PUT agent-project`.
- **Pruebas añadidas:** retiro al recibir blueprint, asignación fail-closed si la auditoría falla,
  rama `IntegrityError` de asignaciones concurrentes y borrado de la base (por inventario y por
  servidor) que elimina su fila directa.

**Aplicado tras dos revisiones independientes:** `assign_agent_project` relee la base con
`FOR UPDATE` en la revalidación de `model_id`, para cerrar la carrera con un `PATCH` que asigne
blueprint en paralelo (SQLite de pruebas ignora el candado: no hay prueba que lo demuestre).

**Pendiente:** limpieza explícita de las filas directas al borrar un servidor (hoy depende del
CASCADE de la FK; SQLite de pruebas no lo aplica).
