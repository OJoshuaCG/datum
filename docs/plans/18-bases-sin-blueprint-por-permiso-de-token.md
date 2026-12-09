# Plan 18 — Bases sin blueprint visibles por permiso del token (MCP)

Reemplaza la asignación directa del [plan 16](16-bases-sin-blueprint-visibles-para-agentes.md).

## Regla del dueño (decisión de dominio)

**Los proyectos son dueños de BLUEPRINTS, no de bases.** Una base hereda su proyecto solo por su
blueprint (`project_database_models`). El plan 16 la torció: agregó `project_managed_databases`,
un vínculo directo base→proyecto. Eso contradice la regla y se retira.

Regla nueva:

- Base **con** blueprint: igual que hoy. Su blueprint pertenece a **exactamente un** proyecto y ese
  proyecto es el del token.
- Base **sin** blueprint: no tiene proyecto. La alcanza un token de agente **solo si** tiene el
  permiso nuevo «ver bases de datos sin proyecto asignado» (`can_read_unassigned_databases`).
- Los demás ejes no cambian: entorno que admite agentes, opt-in por base y sin veto (más la
  credencial de solo lectura verificada). El permiso abre solo la *pertenencia*.
- El permiso nace en `false`: los tokens existentes ven exactamente lo mismo que hoy.

## Qué token es

El que usa el MCP es `ApiToken` (tabla `api_tokens`, `app/models/api_token.py`), el que
`authenticate_agent` resuelve a un `Actor` de tipo `api_token` con `project_id`. **No** es
`IntegrationToken`: ese es el bearer de la API REST de integración y no pasa por el gate del MCP.
(El docstring de `integration_token.py` lo dice al revés de lo que sugería el encargo: los tokens de
agente están atados a un proyecto; los de integración, a un usuario emisor.)

## Cambios

1. **Se quita la asignación directa:** modelo `ProjectManagedDatabase`, rama directa de
   `_project_database_ids`, `PUT`/`DELETE /managed-databases/{id}/agent-project`, `AgentProjectIn`,
   `agent_project_id` de `ManagedDatabaseOut`, la limpieza al asignar blueprint, las limpiezas al
   borrar base/servidor/proyecto, el código de error asociado y sus pruebas y docs.
2. **Permiso en el token:** columna `api_tokens.can_read_unassigned_databases` (BOOLEAN NOT NULL
   DEFAULT false, con COMMENT), campo `can_read_unassigned_databases: bool` en
   `ApiTokenCreate` (default false), `ApiTokenUpdate` (opcional) y `ApiTokenOut`. Se lee de la fila
   en cada request (como los scopes): revocarlo rige desde la llamada siguiente.
3. **Gate** (`app/controllers/target_resolution.py`): helper único `_agent_reach_condition`, que
   comparten `reachable_databases` y `resolve_agent_database`. Sin el permiso, una base con
   `model_id` nulo no existe para el token (`mcp.not_found`, igual que una ajena). Con él, entra
   por la pertenencia y sigue pasando por entorno, opt-in y veto. Orden y fail-closed intactos
   (autorización primero, política después).
4. **Mensajes y docs:** el `note` de `list_databases`, `docs/features/mcp-para-colaboradores.md`
   y `docs/api-reference.md`.
5. **Migración nueva** `b9d1f3a5c7e0` (con downgrade; `a8c0e2f4b6d9` no se toca, ya está aplicada).

## Migración y el DROP

- **Supuesto:** el dueño nunca llamó al endpoint de asignación, así que `project_managed_databases`
  está vacía en los ambientes desplegados. Se verificó en el código y los docs que nada más usa la
  tabla (solo el modelo, el controller de bases, el de proyectos, el de servidores y el gate;
  ninguna vista, script ni SQL crudo).
- Como el supuesto no se puede comprobar desde acá, el `upgrade` **aborta con un mensaje si la
  tabla tiene filas** en vez de borrarlas en silencio. Con la tabla vacía (lo esperado) borra y
  sigue.
- Idempotente (MySQL/MariaDB sin DDL transaccional): lee el estado real antes de cada paso.
- `downgrade`: recrea la tabla vacía y quita la columna. Lo perdido no se recupera.

## Diseño de seguridad (Security Decisions, paso 0)

- **Quién:** prender el permiso exige `environments.write` (security_officer) o `access.admin`, en
  el alta y en el PATCH, igual que la asignación directa que reemplaza. También al mantenerlo
  prendido en un token que el editor no emitió (como `_require_editor_may_add_data_scopes` con los
  scopes de datos). El emisor que ya lo tiene y lo reafirma en su propio token no cambia nada.
  Apagarlo lo puede quien edita el token. `tokens.own` solo (los tres roles) recibe 403
  `access.forbidden`: el permiso saca al token del acotado por proyecto y no puede quedar a su
  alcance. Mismo step-up del PATCH; sin endpoint ni rol nuevo.
- **Idempotencia:** repetir el mismo valor no cambia nada ni audita.
- **Auditoría:** activar el permiso deja una intención **fail-closed**
  (`api_token.unassigned_databases_grant`); todo cambio de valor, incluido el alta con el permiso
  en true, deja `api_token.unassigned_databases_change` con quién, cuándo, valor anterior y nuevo.
  Quitarlo no es fail-closed (achica el alcance).
- **Caminos fuera del código:** `UPDATE api_tokens` directo en la BD de metadatos sigue otorgándolo.
- **Sin cambios de dinero ni de credenciales.**

## Pruebas (dirigidas)

`tests/test_mcp_database_without_blueprint.py` (reescrito) y `tests/test_api_token_unassigned_databases.py`:

- token sin permiso: no ve la base sin blueprint (listado y por id: `mcp.not_found`);
- token con permiso: la ve en el listado y la lee por id;
- el permiso no salta entorno sin agentes, opt-in ni veto (cada uno con su código), ni la
  credencial de solo lectura;
- bases con blueprint: siguen con la regla de un solo proyecto (blueprint de otro proyecto o
  compartido, invisible aun con el permiso);
- quién: un viewer (`tokens.own`) recibe 403 al crear y al editar; un security_officer puede; apagarlo siempre se permite; mantenerlo prendido en un token ajeno exige la capacidad;
- el campo: default false, alta, PATCH solo del campo, PATCH solo de scopes (no lo toca), `{}` es
  422, auditoría con antes→después, idempotencia, fail-closed al activar sin rastro;
- migración: la suite de migraciones del proyecto, si cubre upgrade y downgrade.

## Fuera de alcance

Push, merge y despliegue (los decide el dueño). Frontend: un interruptor en el alta/edición del
token (ver el contrato en el reporte) y retirar el selector de proyecto de la ficha de la base, si
llegó a hacerse.
