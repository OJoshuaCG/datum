"""
Bandeja «Pendientes»: lee, de tablas del gateway, todo lo que hoy espera una aprobación.

REGLAS DE DISEÑO (el porqué completo está en ``docs/plans/15-bandeja-de-pendientes.md``)
----------------------------------------------------------------------------------------
- **Solo LECTURA.** Este controller no aprueba ni rechaza nada. Cada ítem apunta al endpoint
  existente que decide (``actions``), así que permisos, step-up, cuatro ojos, auditoría y
  compare-and-set son los de siempre. No hay una vía nueva de aprobar.
- **Se ve lo que se puede aprobar.** Un tipo solo aparece si la persona tiene la capacidad que
  exige su endpoint de aprobar (y, donde hay destino, la capa 2 en ese destino). Una máquina
  (token) nunca aprueba, así que no ve nada.
- **Nunca se abre una base de un cliente.** Todo sale de tablas de metadatos del gateway. Lo único
  que se parsea es el SQL de las versiones destructivas que YA tienen una aprobación, para comparar
  su huella: el descubrimiento sale de los veredictos precalculados.
- **La aprobación sigue atada a la huella.** El detalle de una migración destructiva devuelve el SQL
  y su ``sql_hash``; la SPA lo reenvía como ``expected_sql_hash`` al endpoint existente, que
  responde 409 ``destructive_approval.sql_changed`` si el SQL cambió desde que se mostró.
"""

from datetime import datetime

from app.controllers.access_request_controller import AccessRequestController
from app.controllers.capability_grant_controller import CapabilityGrantController
from app.controllers.destructive_approval_controller import DestructiveApprovalController
from app.controllers.managed_migration_controller import ManagedMigrationController
from app.core.actor import Actor, identity_of
from app.core.database import Database
from app.core.logger import get_logger
from app.core.scope import ScopePoint, can_at, can_at_point
from app.core.scope_targets import database, model
from app.exceptions import AppHttpException
from app.models.database_model import DatabaseModel
from app.models.environment import Environment
from app.models.managed_database import ManagedDatabase
from app.models.managed_database_data_credential import ManagedDatabaseDataCredential
from app.models.model_migration import ModelMigration
from app.models.model_migration_destructive_verdict import ModelMigrationDestructiveVerdict
from app.models.user import User
from app.services import pending_approval_catalog as catalog
from app.services.capability_catalog import (
    CODE_FORBIDDEN,
    CODE_SELF_APPROVAL,
    Capability,
    spec,
)
from app.services.db_admin.migration_integrity import version_sort_key
from app.services.destructive_approval_catalog import (
    APPROVAL_STATUS_APPROVED,
    CODE_NOT_FOUND,
    DIRECTION_UP,
)
from app.services.destructive_approval_policy import (
    approval_hash,
    author_person_id,
    classify_approval,
    load_approval_rows,
    person_id,
)
from app.services.destructive_verdicts import (
    decode_reasons,
    load_verdict_rows,
    stored_reasons_if_current,
)

logger = get_logger(__name__)

#: Capacidad que exige el endpoint de aprobar de cada tipo. Es la misma de la ruta existente: la
#: bandeja no define permisos propios.
_APPROVE_CAPABILITY = {
    catalog.TYPE_DESTRUCTIVE_MIGRATION: Capability.BLUEPRINTS_APPROVE_DESTRUCTIVE,
    catalog.TYPE_ACCESS_ELEVATION: Capability.ACCESS_ADMIN_CAP,
    catalog.TYPE_CAPABILITY_GRANT: Capability.ACCESS_ADMIN_CAP,
    catalog.TYPE_DATA_ACCESS: Capability.DATA_READ,
}


def _requires_step_up(capability: Capability) -> bool:
    return spec(capability).requires_step_up


def _action(
    method: str, path: str, capability: Capability, body_template: dict | None = None
) -> dict:
    return {
        "method": method,
        "path": path,
        "body_template": body_template,
        "requires_step_up": _requires_step_up(capability),
    }


def _person(admin_id: int | None, username: str | None) -> dict | None:
    if admin_id is None and username is None:
        return None
    return {"id": admin_id, "username": username}


class PendingApprovalController:
    def __init__(self) -> None:
        self._db = Database()

    # ------------------------------------------------------------------ #
    # Visibilidad                                                         #
    # ------------------------------------------------------------------ #
    @staticmethod
    def visible_types(actor: Actor) -> list[str]:
        """
        Los tipos que ``actor`` puede ver. Una máquina no ve ninguno: nunca aprueba (la misma regla
        que ``DestructiveApprovalController._assert_not_machine`` y el step-up de las máquinas).
        Las migraciones destructivas exigen además leer blueprints, porque el detalle muestra su SQL.
        """
        if actor.is_machine:
            return []
        visible: list[str] = []
        for pending_type in catalog.PENDING_APPROVAL_TYPES:
            if not actor.has(_APPROVE_CAPABILITY[pending_type]):
                continue
            if pending_type == catalog.TYPE_DESTRUCTIVE_MIGRATION and not actor.has(
                Capability.BLUEPRINTS_READ
            ):
                continue
            visible.append(pending_type)
        return visible

    # ------------------------------------------------------------------ #
    # API pública                                                         #
    # ------------------------------------------------------------------ #
    def count(self, actor: Actor) -> dict:
        """
        El contador del menú: cuántos pendientes hay por tipo visible.

        Es barato a propósito (la SPA lo consulta seguido): usa los veredictos ya guardados y solo
        completa los que FALTAN (una consulta; una vez guardados, no vuelve a trabajar). No compara
        huellas: si un veredicto guardado quedó viejo, el número puede quedar por encima o por
        debajo hasta que alguien abra la lista, que sí lo recalcula.
        """
        visible = self.visible_types(actor)
        items_by_type = self._collect(actor, visible, refresh_verdicts=False)
        by_type = {pending_type: len(items) for pending_type, items in items_by_type.items()}
        return {"total": sum(by_type.values()), "by_type": by_type, "types_visible": visible}

    def list_items(
        self, actor: Actor, *, pending_type: str | None, offset: int, limit: int
    ) -> tuple[list[dict], int]:
        """Una página de pendientes (más recientes primero) y el total del filtro."""
        visible = self.visible_types(actor)
        if pending_type is not None:
            visible = [t for t in visible if t == pending_type]
        items_by_type = self._collect(actor, visible, refresh_verdicts=True)
        merged = [item for items in items_by_type.values() for item in items]
        merged.sort(
            key=lambda item: (item["created_at"] or datetime.min, item["key"]), reverse=True
        )
        return merged[offset : offset + limit], len(merged)

    def destructive_detail(self, actor: Actor, migration_id: int) -> dict:
        """
        El SQL, los motivos y la huella de UNA migración destructiva pendiente (dirección ``up``).

        Revalida contra el SQL de HOY: si el veredicto guardado quedó viejo y la versión ya no es
        destructiva, responde 404 en vez de mostrar algo que el guard no bloquea.
        """
        if catalog.TYPE_DESTRUCTIVE_MIGRATION not in self.visible_types(actor):
            raise self._forbidden()

        session = self._db.get_declarative_base_session()
        try:
            migration = session.get(ModelMigration, migration_id)
            if migration is None:
                raise self._not_found()
            # Capa 2: el mismo destino que usa la ruta de aprobar por blueprint.
            if not can_at(
                actor, Capability.BLUEPRINTS_APPROVE_DESTRUCTIVE, model(migration.model_id)
            ) or not self._has_authority_over_every_protected_environment(session, actor):
                raise self._forbidden()

            blueprint = session.get(DatabaseModel, migration.model_id)
            spec_row = ManagedMigrationController._load_specs(
                session, migration.model_id, only_ids=[migration.id]
            )[0]
            approvals = load_approval_rows(session, [migration.id], DIRECTION_UP)[migration.id]
            verdicts = load_verdict_rows(session, [migration.id])
            reasons_by_engine = stored_reasons_if_current(verdicts, spec_row, DIRECTION_UP)
            if reasons_by_engine is None:
                reasons_by_engine = DestructiveApprovalController()._reasons_by_engine(
                    spec_row, DIRECTION_UP
                )
            if not reasons_by_engine:
                raise self._not_found()

            current_hash = approval_hash(spec_row, DIRECTION_UP)
            affected = self._affected_databases(session, migration.model_id, migration.version)
            pending_database_ids = self._pending_database_ids(affected, approvals, current_hash)
            if not pending_database_ids:
                # Ya aprobada o sin bases bloqueadas: igual que la lista, no hay nada pendiente.
                raise self._not_found()
            status, _ = classify_approval(approvals, current_hash, None)

            creator_person_id = author_person_id(
                migration.created_by_admin_id, migration.created_by_actor_type
            )
            blocked_reason = self._four_eyes_block(
                actor, creator_person_id, migration.last_sql_editor_admin_id
            )
            can_decide = blocked_reason is None
            approve_action = _action(
                catalog.HTTP_POST,
                f"/api/v1/database-models/{migration.model_id}/migrations/"
                f"{migration.version}/destructive-approvals",
                Capability.BLUEPRINTS_APPROVE_DESTRUCTIVE,
                {"direction": DIRECTION_UP, "expected_sql_hash": current_hash, "reason": None},
            )
            shown = affected[: catalog.DETAIL_AFFECTED_DATABASES_LIMIT]
            return {
                "migration_id": migration.id,
                "model_id": migration.model_id,
                "model_name": blueprint.name if blueprint is not None else "",
                "version": migration.version,
                "name": migration.name,
                "direction": DIRECTION_UP,
                "sql_hash": current_hash,
                "sql": migration.up_sql,
                "sql_mysql": migration.up_sql_mysql,
                "sql_postgresql": migration.up_sql_postgresql,
                "reasons_by_engine": {e: list(r) for e, r in reasons_by_engine.items()},
                "approval_status": status,
                "author": _person(creator_person_id, migration.created_by_username) or {},
                "last_sql_editor": _person(
                    migration.last_sql_editor_admin_id, migration.last_sql_editor_username
                )
                or {},
                "affected_databases": shown,
                "affected_databases_total": len(affected),
                "can_decide": can_decide,
                "blocked_reason": blocked_reason,
                "actions": {"approve": approve_action, "reject": None},
            }
        finally:
            session.close()

    # ------------------------------------------------------------------ #
    # Recolección                                                         #
    # ------------------------------------------------------------------ #
    def _collect(
        self, actor: Actor, types: list[str], *, refresh_verdicts: bool
    ) -> dict[str, list[dict]]:
        items_by_type: dict[str, list[dict]] = {}
        for pending_type in types:
            if pending_type == catalog.TYPE_ACCESS_ELEVATION:
                items_by_type[pending_type] = self._access_elevations(actor)
            elif pending_type == catalog.TYPE_CAPABILITY_GRANT:
                items_by_type[pending_type] = self._capability_grants(actor)
            elif pending_type == catalog.TYPE_DATA_ACCESS:
                items_by_type[pending_type] = self._data_access(actor)
            elif pending_type == catalog.TYPE_DESTRUCTIVE_MIGRATION:
                items_by_type[pending_type] = self._destructive_migrations(
                    actor, refresh_verdicts=refresh_verdicts
                )
        return items_by_type

    # -- elevaciones de acceso -----------------------------------------------------------------
    def _access_elevations(self, actor: Actor) -> list[dict]:
        # Reusa el listado del controller: él decide ``can_decide``/``blocked_reason`` y barre las
        # vencidas. La tabla es chica (vigencia de 7 días), no hace falta paginar en SQL.
        rows = AccessRequestController().list_pending(actor)
        capability = Capability.ACCESS_ADMIN_CAP
        items = []
        for row in rows:
            request_id = row["id"]
            target_name = (row.get("target") or {}).get("username") or ""
            desired = row.get("desired") or {}
            items.append(
                {
                    "key": f"{catalog.TYPE_ACCESS_ELEVATION}:{request_id}",
                    "type": catalog.TYPE_ACCESS_ELEVATION,
                    "title": f"Elevación de acceso de {target_name}",
                    "summary": f"Rol pedido: {desired.get('gateway_role')}",
                    "requested_by": self._ref(row.get("requested_by")),
                    "created_at": row.get("created_at"),
                    "expires_at": row.get("expires_at"),
                    "can_decide": row["can_decide"],
                    "blocked_reason": row["blocked_reason"],
                    "reinforced_confirmation": False,
                    "detail_path": None,
                    "actions": {
                        "approve": _action(
                            catalog.HTTP_POST,
                            f"/api/v1/access-requests/{request_id}/approve",
                            capability,
                            {"reason": None},
                        ),
                        "reject": _action(
                            catalog.HTTP_POST,
                            f"/api/v1/access-requests/{request_id}/reject",
                            capability,
                            {"reason": None},
                        ),
                    },
                    "detail": row,
                }
            )
        return items

    # -- capacidades puntuales -----------------------------------------------------------------
    def _capability_grants(self, actor: Actor) -> list[dict]:
        rows = CapabilityGrantController().list_pending(actor)
        capability = Capability.ACCESS_ADMIN_CAP
        items = []
        for row in rows:
            grant_id = row["id"]
            items.append(
                {
                    "key": f"{catalog.TYPE_CAPABILITY_GRANT}:{grant_id}",
                    "type": catalog.TYPE_CAPABILITY_GRANT,
                    "title": f"Capacidad puntual para {row.get('username') or ''}",
                    "summary": (
                        f"{row.get('capability')} en {row.get('scope_type')} "
                        f"{row.get('scope_name') or row.get('scope_id')}"
                    ),
                    "requested_by": self._ref(row.get("requested_by")),
                    "created_at": row.get("requested_at"),
                    "expires_at": row.get("expires_at"),
                    "can_decide": row["can_decide"],
                    "blocked_reason": row["blocked_reason"],
                    "reinforced_confirmation": False,
                    "detail_path": None,
                    "actions": {
                        "approve": _action(
                            catalog.HTTP_POST,
                            f"/api/v1/capability-grants/{grant_id}/approve",
                            capability,
                            {"reason": None},
                        ),
                        "reject": _action(
                            catalog.HTTP_POST,
                            f"/api/v1/capability-grants/{grant_id}/reject",
                            capability,
                            {"reason": None},
                        ),
                    },
                    "detail": row,
                }
            )
        return items

    # -- acceso a datos ------------------------------------------------------------------------
    def _data_access(self, actor: Actor) -> list[dict]:
        actor_id, _ = identity_of(actor)
        session = self._db.get_declarative_base_session()
        try:
            rows = (
                session.query(
                    ManagedDatabaseDataCredential.managed_database_id,
                    ManagedDatabaseDataCredential.data_access_requested_by_id,
                    ManagedDatabaseDataCredential.updated_at,
                    ManagedDatabase.name,
                    Environment.slug,
                )
                .join(
                    ManagedDatabase,
                    ManagedDatabase.id == ManagedDatabaseDataCredential.managed_database_id,
                )
                .outerjoin(Environment, Environment.id == ManagedDatabase.environment_id)
                .filter(
                    ManagedDatabaseDataCredential.data_access_allowed.is_(False),
                    ManagedDatabaseDataCredential.data_access_requested_by_id.isnot(None),
                )
                .all()
            )
        finally:
            session.close()

        requester_ids = {row.data_access_requested_by_id for row in rows}
        usernames = self._usernames_by_id(requester_ids)

        capability = Capability.DATA_READ
        items = []
        for row in rows:
            database_id = row.managed_database_id
            # Capa 2: el mismo destino que la ruta de aprobar (``DataReadAtDb``).
            if not can_at(actor, capability, database(database_id)):
                continue
            is_own_request = row.data_access_requested_by_id == actor_id
            items.append(
                {
                    "key": f"{catalog.TYPE_DATA_ACCESS}:{database_id}",
                    "type": catalog.TYPE_DATA_ACCESS,
                    "title": f"Acceso a datos de «{row.name}»",
                    "summary": "Pedido para abrir la lectura de datos a agentes",
                    "requested_by": _person(
                        row.data_access_requested_by_id,
                        usernames.get(row.data_access_requested_by_id),
                    ),
                    "created_at": row.updated_at,
                    "expires_at": None,
                    "can_decide": not is_own_request,
                    "blocked_reason": catalog.BLOCKED_REASON_OWN_REQUEST
                    if is_own_request
                    else None,
                    "reinforced_confirmation": False,
                    "detail_path": None,
                    "actions": {
                        "approve": _action(
                            catalog.HTTP_POST,
                            f"/api/v1/managed-databases/{database_id}/data-access/approve",
                            capability,
                        ),
                        # Rechazar NO usa el DELETE (que también revoca un acceso ya aprobado):
                        # este endpoint solo procede si el pedido sigue pendiente.
                        "reject": _action(
                            catalog.HTTP_POST,
                            f"/api/v1/managed-databases/{database_id}/data-access/reject",
                            capability,
                        ),
                    },
                    "detail": {
                        "managed_database_id": database_id,
                        "database_name": row.name,
                        "environment_slug": row.slug,
                    },
                }
            )
        return items

    # -- migraciones destructivas --------------------------------------------------------------
    def _destructive_migrations(self, actor: Actor, *, refresh_verdicts: bool) -> list[dict]:
        session = self._db.get_declarative_base_session()
        try:
            databases_by_model = self._blocking_databases_by_model(session)
            if not databases_by_model:
                return []
            model_ids = list(databases_by_model)
            if refresh_verdicts:
                self._refresh_missing_or_stale_verdicts(session, model_ids)
            else:
                self._fill_missing_verdicts(session, model_ids)
            candidate_rows = self._destructive_candidate_rows(session, model_ids)
            approvals_by_migration = load_approval_rows(
                session, [row.migration_id for row in candidate_rows], DIRECTION_UP
            )

            # Una vez por consulta: no depende de la versión (ver el docstring del método).
            has_authority_everywhere = self._has_authority_over_every_protected_environment(
                session, actor
            )
            items = []
            for row in candidate_rows:
                affected = self._affected_for(databases_by_model[row.model_id], row.version)
                approvals = approvals_by_migration[row.migration_id]
                pending_database_ids = self._pending_database_ids_cheap(
                    session, row, affected, approvals
                )
                if not pending_database_ids:
                    continue
                if not has_authority_everywhere or not can_at(
                    actor, Capability.BLUEPRINTS_APPROVE_DESTRUCTIVE, model(row.model_id)
                ):
                    continue
                creator_person_id = author_person_id(
                    row.created_by_admin_id, row.created_by_actor_type
                )
                blocked_reason = self._four_eyes_block(
                    actor, creator_person_id, row.last_sql_editor_admin_id
                )
                items.append(
                    {
                        "key": f"{catalog.TYPE_DESTRUCTIVE_MIGRATION}:{row.migration_id}",
                        "type": catalog.TYPE_DESTRUCTIVE_MIGRATION,
                        "title": f"Migración destructiva {row.version} de «{row.model_name}»",
                        "summary": (
                            f"{row.name}. Bloqueada en {len(pending_database_ids)} base(s) de "
                            "entornos protegidos hasta que otra persona la apruebe."
                        ),
                        "requested_by": _person(creator_person_id, row.created_by_username),
                        "created_at": row.updated_at,
                        "expires_at": None,
                        "can_decide": blocked_reason is None,
                        "blocked_reason": blocked_reason,
                        "reinforced_confirmation": True,
                        "detail_path": (
                            f"/api/v1/pending-approvals/destructive-migrations/{row.migration_id}"
                        ),
                        "actions": {"approve": None, "reject": None},
                        "detail": {
                            "migration_id": row.migration_id,
                            "model_id": row.model_id,
                            "model_name": row.model_name,
                            "version": row.version,
                            "reasons_by_engine": row.reasons,
                            "pending_databases": len(pending_database_ids),
                        },
                    }
                )
            return items
        finally:
            session.close()

    @staticmethod
    def _blocking_databases_by_model(session) -> dict[int, list[dict]]:
        """
        Bases de blueprint en entornos que bloquean lo destructivo, por blueprint. Una base SIN
        entorno no bloquea (``ManagedMigrationController._env_policy_for``): no hay nada que
        aprobar para ella.
        """
        rows = (
            session.query(
                ManagedDatabase.id,
                ManagedDatabase.name,
                ManagedDatabase.model_id,
                ManagedDatabase.model_version,
                Environment.slug,
            )
            .join(Environment, Environment.id == ManagedDatabase.environment_id)
            .filter(
                Environment.blocks_destructive_migrations.is_(True),
                ManagedDatabase.model_id.isnot(None),
            )
            .all()
        )
        databases_by_model: dict[int, list[dict]] = {}
        for row in rows:
            databases_by_model.setdefault(row.model_id, []).append(
                {
                    "id": row.id,
                    "name": row.name,
                    "environment_slug": row.slug,
                    "cached_version": row.model_version,
                }
            )
        return databases_by_model

    @staticmethod
    def _affected_for(databases: list[dict], version: str) -> list[dict]:
        """
        Las bases a las que esta versión todavía no llegó, según la versión cacheada del
        inventario (``managed_databases.model_version``; no se abre la base del cliente). Sin
        versión cacheada se asume que falta: es lo conservador (muestra de más, nunca de menos).
        """
        target = version_sort_key(version)
        affected = []
        for database_row in databases:
            cached_version = database_row["cached_version"]
            already_there = (
                cached_version is not None
                and cached_version.isdigit()
                and version_sort_key(cached_version) >= target
            )
            if not already_there:
                affected.append(database_row)
        return affected

    @staticmethod
    def _affected_databases(session, model_id: int, version: str) -> list[dict]:
        databases = PendingApprovalController._blocking_databases_by_model(session).get(
            model_id, []
        )
        return PendingApprovalController._affected_for(databases, version)

    @staticmethod
    def _pending_database_ids(
        affected: list[dict], approvals: list, current_hash: str
    ) -> list[int]:
        """Las bases afectadas que NO están cubiertas por una aprobación vigente con la huella de hoy."""
        pending_ids = []
        for database_row in affected:
            status, _ = classify_approval(approvals, current_hash, database_row["id"])
            if status != APPROVAL_STATUS_APPROVED:
                pending_ids.append(database_row["id"])
        return pending_ids

    def _pending_database_ids_cheap(
        self, session, row, affected: list[dict], approvals: list
    ) -> list[int]:
        """
        Igual que ``_pending_database_ids`` pero sin cargar el SQL cuando no hace falta: sin ninguna
        aprobación VIGENTE no hay nada contra qué comparar la huella, así que todas las bases
        afectadas están pendientes. El SQL solo se carga si hay una vigente que comparar.
        """
        has_live_approval = any(
            approval.live_key is not None and approval.revoked_at is None for approval in approvals
        )
        if not has_live_approval:
            return [database_row["id"] for database_row in affected]
        spec_row = ManagedMigrationController._load_specs(
            session, row.model_id, only_ids=[row.migration_id]
        )[0]
        return self._pending_database_ids(
            affected, approvals, approval_hash(spec_row, DIRECTION_UP)
        )

    @staticmethod
    def _destructive_candidate_rows(session, model_ids: list[int]) -> list:
        """Veredictos ``up`` destructivos de esos blueprints, con la autoría y el nombre."""
        rows = (
            session.query(
                ModelMigrationDestructiveVerdict.model_migration_id.label("migration_id"),
                ModelMigrationDestructiveVerdict.reasons_by_engine.label("reasons_json"),
                ModelMigration.model_id.label("model_id"),
                ModelMigration.version.label("version"),
                ModelMigration.name.label("name"),
                ModelMigration.updated_at.label("updated_at"),
                ModelMigration.created_by_admin_id.label("created_by_admin_id"),
                ModelMigration.created_by_username.label("created_by_username"),
                ModelMigration.created_by_actor_type.label("created_by_actor_type"),
                ModelMigration.last_sql_editor_admin_id.label("last_sql_editor_admin_id"),
                DatabaseModel.name.label("model_name"),
            )
            .join(
                ModelMigration,
                ModelMigration.id == ModelMigrationDestructiveVerdict.model_migration_id,
            )
            .join(DatabaseModel, DatabaseModel.id == ModelMigration.model_id)
            .filter(
                ModelMigrationDestructiveVerdict.direction == DIRECTION_UP,
                ModelMigration.model_id.in_(model_ids),
            )
            .all()
        )
        candidates = []
        for row in rows:
            reasons = decode_reasons(row.reasons_json)
            # ``{}`` (o un JSON dañado) = no destructiva: no es un pendiente.
            if not reasons or not any(reasons.values()):
                continue
            candidates.append(_CandidateRow(row, {e: list(r) for e, r in reasons.items()}))
        return candidates

    @staticmethod
    def _fill_missing_verdicts(session, model_ids: list[int]) -> None:
        """
        Versiones sin veredicto ``up`` (nunca analizadas): sin fila serían invisibles en el
        contador aunque fueran destructivas. Detectarlas es una consulta; se analiza solo lo que
        falta, hasta ``VERDICT_BACKFILL_LIMIT`` por consulta, y queda guardado. Dato derivado: si
        falla, se registra y se sigue con lo guardado.
        """
        missing = (
            session.query(ModelMigration.id, ModelMigration.model_id)
            .outerjoin(
                ModelMigrationDestructiveVerdict,
                (ModelMigrationDestructiveVerdict.model_migration_id == ModelMigration.id)
                & (ModelMigrationDestructiveVerdict.direction == DIRECTION_UP),
            )
            .filter(
                ModelMigration.model_id.in_(model_ids),
                ModelMigrationDestructiveVerdict.id.is_(None),
            )
            .limit(catalog.VERDICT_BACKFILL_LIMIT)
            .all()
        )
        if not missing:
            return
        missing_ids_by_model: dict[int, list[int]] = {}
        for migration_id, model_id in missing:
            missing_ids_by_model.setdefault(model_id, []).append(migration_id)
        try:
            for model_id, migration_ids in missing_ids_by_model.items():
                specs = ManagedMigrationController._load_specs(
                    session, model_id, only_ids=migration_ids
                )
                DestructiveApprovalController().refresh_verdicts(session, specs)
            session.commit()
        except Exception:  # noqa: BLE001 — dato derivado: ver docstring
            session.rollback()
            logger.exception("No se pudieron completar los veredictos faltantes de la bandeja")

    @staticmethod
    def _refresh_missing_or_stale_verdicts(session, model_ids: list[int]) -> None:
        """
        Deja al día el veredicto ``up`` de las versiones sin fila (nunca analizadas) o con la huella
        vieja (el SQL cambió y el refresco best-effort de la edición falló o no corrió). El
        veredicto es la entrada del descubrimiento: sin esto una versión editada para incluir un
        ``DROP`` seguiría invisible, y una que dejó de ser destructiva seguiría listada.

        Solo se compara la huella (barata); se parsea con sqlglot únicamente lo que cambió, hasta
        ``VERDICT_BACKFILL_LIMIT`` por consulta. Es un dato derivado: si falla, se registra y la
        bandeja sigue con lo guardado.
        """
        try:
            for model_id in model_ids:
                specs = ManagedMigrationController._load_specs(session, model_id)
                stored_rows = load_verdict_rows(session, [spec_row.id for spec_row in specs])
                outdated_specs = [
                    spec_row
                    for spec_row in specs
                    if stored_reasons_if_current(stored_rows, spec_row, DIRECTION_UP) is None
                ][: catalog.VERDICT_BACKFILL_LIMIT]
                if outdated_specs:
                    DestructiveApprovalController().refresh_verdicts(session, outdated_specs)
            session.commit()
        except Exception:  # noqa: BLE001 — dato derivado: ver docstring
            session.rollback()
            logger.exception("No se pudieron actualizar los veredictos de la bandeja")

    # ------------------------------------------------------------------ #
    # Utilidades                                                          #
    # ------------------------------------------------------------------ #
    def _usernames_by_id(self, user_ids: set[int]) -> dict[int, str | None]:
        """Los nombres de usuario de esos IDs en UNA consulta (evita una por solicitante)."""
        if not user_ids:
            return {}
        session = self._db.get_declarative_base_session()
        try:
            rows = session.query(User.id, User.username).filter(User.id.in_(user_ids)).all()
        finally:
            session.close()
        return {row.id: row.username for row in rows}

    @staticmethod
    def _ref(user_ref: dict | None) -> dict | None:
        if not user_ref:
            return None
        return {"id": user_ref.get("id"), "username": user_ref.get("username")}

    @staticmethod
    def _has_authority_over_every_protected_environment(session, actor: Actor) -> bool:
        """
        Lo mismo que ``DestructiveApprovalController._assert_authority_over_every_protected_environment``
        (la aprobación por blueprint cubre también bases futuras), pero devolviendo un booleano: así
        la bandeja no ofrece aprobar a quien el endpoint rechazaría con 403.
        """
        blocking_environment_ids = [
            environment_id
            for (environment_id,) in session.query(Environment.id)
            .filter(Environment.blocks_destructive_migrations.is_(True))
            .all()
        ]
        return all(
            can_at_point(
                actor,
                Capability.BLUEPRINTS_APPROVE_DESTRUCTIVE,
                ScopePoint(environment_id=environment_id, server_id=None),
            )
            for environment_id in blocking_environment_ids
        )

    @staticmethod
    def _four_eyes_block(
        actor: Actor, creator_person_id: int | None, editor_person_id: int | None
    ) -> str | None:
        """La regla de cuatro ojos del endpoint de aprobar, sin levantar: solo el motivo."""
        approver_person_id = person_id(actor)
        if approver_person_id is None:
            return None
        if approver_person_id in (creator_person_id, editor_person_id):
            return CODE_SELF_APPROVAL
        return None

    @staticmethod
    def _forbidden() -> AppHttpException:
        return AppHttpException(
            message="No tienes permiso para esta operación.",
            status_code=403,
            public_context={"code": CODE_FORBIDDEN},
        )

    @staticmethod
    def _not_found() -> AppHttpException:
        return AppHttpException(
            message="La versión ya no tiene nada pendiente de aprobar.",
            status_code=404,
            public_context={"code": CODE_NOT_FOUND},
        )


class _CandidateRow:
    """Una fila de veredicto con sus motivos ya decodificados (acceso por atributo)."""

    def __init__(self, row, reasons: dict[str, list[str]]) -> None:
        self._row = row
        self.reasons = reasons

    def __getattr__(self, name: str):
        return getattr(self._row, name)
