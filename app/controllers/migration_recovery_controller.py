"""
Controller del diagnóstico de recuperación de una BD con migración fallida (SOLO LECTURA).

``GET /managed-databases/{db_id}/migrations/recovery`` junta en UNA respuesta lo que el operador
necesita para decidir cómo sacar una BD de cuarentena: qué falló y dónde, cuánto quedó aplicado,
las sentencias de esa versión, los últimos intentos, cómo están las demás BDs del blueprint y qué
acciones tienen sentido ahora.

Tres reglas de diseño, con el porqué completo en ``docs/development/decisiones-e-incidentes.md``:

- **No abre conexión a ningún motor.** Todo sale de la BD del gateway (inventario, historial,
  checkpoint y manifiesto). El motor destino puede ser justo lo que está fallando.
- **No decide reglas: las compone.** El saneado, el plan de reconciliación, el manifiesto usable,
  el freeze del SQL y la clasificación pura viven donde ya vivían; este módulo solo los junta
  (``ManagedMigrationController``, ``ModelMigrationController._policy_flags``,
  ``migration_recovery``). Duplicar cualquiera haría que la pantalla dijera algo distinto de lo
  que el endpoint de la acción va a hacer.
- **No ejecuta nada.** Las acciones encadenan endpoints que ya existen (reconcile-partial con
  ``dry_run``, edición de versión, stamp, apply); no hay endpoint compuesto.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func

from app.controllers.common import build_target, engine_value
from app.controllers.managed_migration_controller import ManagedMigrationController
from app.controllers.model_migration_controller import ModelMigrationController
from app.core.actor import Actor
from app.core.logger import get_logger
from app.core.remote_engine import database_connection, map_driver_error
from app.exceptions import AppHttpException
from app.models.database_migration_history import DatabaseMigrationHistory
from app.models.enums import EngineType, ProvisionStatus
from app.models.environment import Environment
from app.models.managed_database import ManagedDatabase
from app.models.model_migration import ModelMigration
from app.models.server import Server
from app.services import audit
from app.services import migration_recovery_catalog as recovery_codes
from app.services.db_admin import migration_progress
from app.services.db_admin import migration_recovery as recovery
from app.services.db_admin.migration_integrity import version_sort_key
from app.services.db_admin import statement_verification as verification
from app.services.db_admin.migrations import MigrationRunner, MigrationSpec

logger = get_logger(__name__)

# Alias de módulo: dentro de la clase, ``recovery`` es el MÉTODO homónimo, no el módulo puro.
_DATABASES_IN_DIAGNOSIS = recovery.DATABASES_IN_DIAGNOSIS


@dataclass(frozen=True)
class _StatementContext:
    """Datos planos para comprobar o mover las sentencias de UNA versión de UNA BD."""

    db_id: int
    db_name: str
    server_id: int
    target: Any
    engine: EngineType
    spec: MigrationSpec
    statements: list[str]
    pinned: bool
    up_sql: str
    quarantined: bool
    failed_version: str | None
    runner: MigrationRunner


class MigrationRecoveryController:
    def __init__(self):
        # Se reusa el controller de migraciones por sus lectores (contexto, specs, historial,
        # plan de reconciliación) y por su sesión: no se abre una conexión al gateway aparte.
        self.migrations = ManagedMigrationController()

    def recovery(self, db_id: int, *, include_databases: bool) -> dict:
        """
        Diagnóstico de recuperación de UNA BD. ``include_databases`` decide si
        ``blueprint_databases.items`` viaja (requiere ``databases.read``); el resumen viaja igual.

        Lecturas acotadas e independientes del tamaño del parque: contexto (BD, servidor,
        blueprint, entorno por PK), versiones del blueprint, último fallo, últimos
        ``ATTEMPTS_LIMIT`` intentos, checkpoints de esta BD, specs SOLO de las versiones en juego,
        el freeze de esa versión, las BDs del blueprint en una sola consulta con sus joins y la
        versión del motor por servidor en otra. Ninguna se repite por BD.
        """
        session = self.migrations._session()
        try:
            # La fila se conserva en ``md`` a propósito: el identity map guarda referencias
            # DÉBILES, y sin una referencia viva ``_load_context`` volvería a consultarla.
            md = self._reject_without_blueprint(session, db_id)
            md, server, model = self.migrations._load_context(session, db_id)
            engine = EngineType(engine_value(server))
            # Cuarentena = ``status=error``, venga o no de una migración (``state`` distingue cuál).
            quarantined = md.status == ProvisionStatus.error
            environment = session.get(Environment, md.environment_id) if md.environment_id else None
            names = self._version_names(session, model.id)
            latest = next(reversed(names), None)

            failed_event = ManagedMigrationController._latest_failed_event(session, db_id)
            state = recovery.recovery_state(md.status, failed_event is not None)
            # Un fallo viejo de una BD que ya se recuperó no es la causa de nada.
            failure_event = failed_event if state == "quarantined_by_migration" else None
            attempts = self._attempts(session, db_id)

            incomplete = migration_progress.incomplete_progress_for_database(db_id, "up")
            specs_by_id = self._specs_in_play(session, model.id, incomplete, failure_event)
            progress_row = (
                ManagedMigrationController._partial_row_to_reconcile(incomplete, specs_by_id)
                if incomplete
                else None
            )
            focus_spec = self._focus_spec(specs_by_id, failure_event, progress_row)
            sql_frozen = self._sql_frozen(session, focus_spec)

            databases = self._blueprint_databases(session, model.id)
            engine_versions = self._engine_versions_by_server(
                session, {server.id} | {row.server_id for row in databases}
            )
            identity = self._identity(
                md, server, engine, environment, model, names, engine_versions
            )
        finally:
            session.close()

        progress = self._progress(progress_row, specs_by_id, engine)
        manifest = self.migrations.runner.usable_manifest(focus_spec, engine) if focus_spec else ()
        statements, statements_truncated = self._statements(
            focus_spec, manifest, progress, failure_event, engine=engine
        )
        return {
            **identity,
            "state": state,
            "failure": self._failure(failure_event, progress, manifest),
            "progress": progress,
            "sql_frozen": sql_frozen,
            "statements": statements,
            "statements_truncated": statements_truncated,
            "attempts": attempts,
            "blueprint_databases": self._databases_payload(
                databases, names, latest, engine_versions, include_items=include_databases
            ),
            "actions": recovery.compute_actions(
                quarantined=quarantined,
                progress=progress,
                has_previous_version=identity["current_version"] is not None,
                engine_supported=engine in verification.SUPPORTED_ENGINES,
            ),
        }

    @staticmethod
    def _identity(md, server, engine, environment, model, names, engine_versions) -> dict:
        """
        Quién es la BD: inventario, servidor, entorno, blueprint y versión registrada. Se arma con
        la sesión abierta (son filas ORM) y solo lleva valores planos.
        """
        latest = next(reversed(names), None)
        return {
            "managed_database_id": md.id,
            "database_name": md.name,
            "environment": (
                {"id": environment.id, "slug": environment.slug, "name": environment.name}
                if environment is not None
                else None
            ),
            "server": {
                "id": server.id,
                "name": server.name,
                "host": server.host,
                "port": server.port,
                "engine": engine.value,
                "engine_version": engine_versions.get(server.id),
            },
            "blueprint": {
                "id": model.id,
                "slug": model.slug,
                "name": model.name,
                "latest_version": latest,
                "latest_version_name": names.get(latest) if latest else None,
            },
            "current_version": (
                {"version": md.model_version, "name": names.get(md.model_version)}
                if md.model_version
                else None
            ),
        }

    # ------------------------------------------------------------------ #
    # Lecturas (BD del gateway)                                          #
    # ------------------------------------------------------------------ #
    def verify(self, db_id: int, *, version: str, admin: "dict | Actor | None" = None) -> dict:
        """
        Comprueba, contra el esquema REAL de la BD, lo que cada sentencia de ``version`` crea.

        Es la única parte de la recuperación que abre conexión al motor, y por eso es una acción
        aparte y explícita: el GET de diagnóstico sigue sin tocarlo (el motor puede ser justo lo
        que está fallando). Solo lee ``INFORMATION_SCHEMA``, con la credencial del gateway y no la
        de los agentes: una BD «cerrada a agentes» se puede verificar igual, porque es el propio
        gateway quien la administra.

        Las sentencias salen de ``MigrationRunner.statement_lists``, la MISMA fuente que usa el
        checkpoint, así que el ``seq`` de cada resultado ES el índice del checkpoint. Con
        manifiesto es una fila por sentencia; sin él, el splitter. No es un manifiesto: el
        manifiesto se construye al adoptar un diff y las versiones escritas a mano no lo tienen.

        La sesión del gateway se cierra ANTES de conectar al motor remoto, para no retener una
        conexión del pool mientras se espera a un tercero.
        """
        ctx = self._statement_context(db_id, version)
        spec, engine, target = ctx.spec, ctx.engine, ctx.target
        db_pk, db_name, server_id, statements = ctx.db_id, ctx.db_name, ctx.server_id, ctx.statements

        progress = migration_progress.get_progress(db_pk, spec.id, "up")
        checkpoint = (
            progress.last_statement_index
            if progress is not None and progress.migration_checksum == spec.checksum
            else None
        )
        truncated = len(statements) > verification.MAX_STATEMENTS

        if engine in verification.SUPPORTED_ENGINES:
            results = self._read_schema(target, db_name, statements, engine)
        else:
            results = verification.verify_statements(statements, engine, None)

        audit.record(
            "migration.recovery_verify",
            admin=admin,
            target_type="managed_database",
            target_id=db_pk,
            server_id=server_id,
            touched_engine=True,
            detail=(
                f"verificación contra el esquema real de las {len(results)} sentencia(s) de la "
                f"versión {version}"
            ),
        )
        return self._verify_out(
            db_pk, db_name, version, engine, results, checkpoint=checkpoint, truncated=truncated
        )

    def databases_page(
        self, db_id: int, *, state: str | None, query: str | None, page: int, size: int
    ) -> tuple[list[dict], int]:
        """
        Página de las BDs del blueprint de ``db_id``, con filtro por estado, búsqueda por nombre y
        orden de relevancia (con error primero). ``(items, total)`` con el total YA filtrado.

        El estado de cada BD se deriva del inventario (no se abre conexión a ningún motor), así que
        se calcula en una pasada sobre una sola consulta y se filtra/pagina en memoria: es barato
        hasta miles de bases, y evita mandar al navegador la lista entera del blueprint.
        """
        session = self.migrations._session()
        try:
            md = self._reject_without_blueprint(session, db_id)
            md, server, model = self.migrations._load_context(session, db_id)
            names = self._version_names(session, model.id)
            latest = next(reversed(names), None)
            rows = self._blueprint_databases(session, model.id)
            engine_versions = self._engine_versions_by_server(
                session, {server.id} | {row.server_id for row in rows}
            )
        finally:
            session.close()
        every = self._databases_payload(
            rows, names, latest, engine_versions, include_items=True, limit=None
        )["items"]
        filtered = recovery.filter_databases(every, state=state, query=query)
        start = (page - 1) * size
        return filtered[start : start + size], len(filtered)

    # ------------------------------------------------------------------ #
    # Contexto común y acciones que cierran la recuperación                #
    # ------------------------------------------------------------------ #
    def _statement_context(self, db_id: int, version: str) -> "_StatementContext":
        """Todo lo que hace falta para comprobar o mover las sentencias de ``version``: datos planos,
        con la sesión del gateway YA cerrada (no se retiene una conexión del pool mientras se espera
        a un motor remoto)."""
        session = self.migrations._session()
        try:
            md = self._reject_without_blueprint(session, db_id)
            md, server, model = self.migrations._load_context(session, db_id)
            specs = self.migrations._load_specs(session, model.id, only_version=version)
            if not specs:
                raise AppHttpException(
                    message="La versión no existe en el blueprint de esta BD.",
                    status_code=404,
                    context={"managed_database_id": db_id, "version": version},
                )
            spec = specs[0]
            engine = EngineType(engine_value(server))
            runner = MigrationRunner()
            statements, _down, pinned = runner.statement_lists(spec, engine)
            failed_event = ManagedMigrationController._latest_failed_event(session, db_id)
            return _StatementContext(
                db_id=md.id,
                db_name=md.name,
                server_id=server.id,
                target=build_target(server),
                engine=engine,
                spec=spec,
                statements=statements,
                pinned=pinned,
                up_sql=runner.select_up_sql(spec, engine),
                quarantined=md.status == ProvisionStatus.error,
                failed_version=getattr(failed_event, "applied_version", None),
                runner=runner,
            )
        finally:
            session.close()

    @staticmethod
    def _confirm(*, version: str, confirm_version: str, **numbers: tuple[int, int]) -> None:
        """422 con código si la confirmación escrita no coincide con lo pedido."""
        if confirm_version != version or any(a != b for a, b in numbers.values()):
            raise AppHttpException(
                message="La confirmación no coincide con la versión o la sentencia pedida.",
                status_code=422,
                public_context={"code": recovery_codes.CODE_RECOVERY_CONFIRM_MISMATCH},
            )

    @staticmethod
    def _skip_refused(reason: str, message: str, **extra) -> AppHttpException:
        return AppHttpException(
            message=message,
            status_code=409,
            public_context={
                "code": recovery_codes.CODE_SKIP_NOT_ALLOWED,
                "reason": reason,
                **extra,
            },
        )

    def skip_statement(
        self,
        db_id: int,
        *,
        version: str,
        statement: int,
        confirm_version: str,
        confirm_statement: int,
        admin: "dict | Actor | None" = None,
    ) -> dict:
        """
        Da por hecha la sentencia ``statement`` de ``version``: avanza el checkpoint de la BD de
        ``statement - 1`` a ``statement`` SIN ejecutarla, porque su efecto YA está en el esquema real.

        **El servidor lo comprueba, no se fía de la palabra de quien lo pide**: dentro del lock lee
        el esquema y solo avanza si la sentencia está ``present_same`` (lo comparado coincide). Esto
        existe porque ``apply`` con ``force`` REINTENTA la sentencia que falló (no la salta), y una
        deriva (el objeto ya estaba) la hace fallar siempre en el mismo punto; ``stamp`` no sirve
        (borra TODOS los checkpoints) y editar el SQL compartido marca divergentes a las demás BDs.

        Reglas, calcadas de ``reconcile_partial`` y de ``_resolve_resume_offset``:
        solo MySQL/MariaDB; la versión debe ser la que falló (o tener avance); el checkpoint actual
        es EXACTAMENTE ``statement - 1`` y coincide en checksum y total; la versión es reanudable;
        no es la última sentencia (ahí el resume con ``last == total`` reejecutaría TODO: la salida
        es ``mark_applied``). La auditoría de intención va ANTES de mutar (fail-closed) y el
        checkpoint se relee con el advisory lock del apply tomado: ``record_statement`` no toma lock
        y competiría con un ``apply`` en curso. La BD sigue en cuarentena: se continúa con
        «Reintentar apply (force)», que retoma en ``statement + 1``.
        """
        self._confirm(
            version=version,
            confirm_version=confirm_version,
            statement=(statement, confirm_statement),
        )
        ctx = self._statement_context(db_id, version)
        total = len(ctx.statements)
        if ctx.engine not in verification.SUPPORTED_ENGINES:
            raise self._skip_refused(
                recovery_codes.SKIP_REASON_UNSUPPORTED_ENGINE,
                "La comprobación del esquema real solo existe para MySQL y MariaDB.",
            )
        if not 1 <= statement <= total:
            raise self._skip_refused(
                recovery_codes.SKIP_REASON_OUT_OF_RANGE,
                f"La versión tiene {total} sentencia(s): {statement} no existe.",
                total=total,
            )
        if statement == total:
            raise self._skip_refused(
                recovery_codes.SKIP_REASON_LAST_STATEMENT,
                "Es la última sentencia: no queda nada que retomar. Dar por aplicada la versión "
                "entera es la salida.",
            )
        if not migration_progress.is_resumable(
            ctx.up_sql,
            ctx.statements,
            kind=ctx.spec.kind,
            has_non_portable=ctx.spec.has_non_portable,
            manifest_pinned=ctx.pinned,
        ):
            raise self._skip_refused(
                recovery_codes.SKIP_REASON_NOT_RESUMABLE,
                "Esta versión no admite checkpoint por sentencia (estado de sesión, rutinas o "
                "datos), así que no se puede retomar a mitad.",
            )
        progress = migration_progress.get_progress(ctx.db_id, ctx.spec.id, "up")
        if progress is None and ctx.failed_version != version:
            raise self._skip_refused(
                recovery_codes.SKIP_REASON_NOT_FAILED_VERSION,
                "Esa no es la versión que falló en esta BD.",
            )

        audit.record_intent(
            "migration.recovery_skip_statement",
            admin=admin,
            target_type="managed_database",
            target_id=ctx.db_id,
            server_id=ctx.server_id,
            detail=(
                f"dar por hecha la sentencia {statement}/{total} de {version}: el esquema real "
                "ya tiene su efecto"
            ),
        )
        with ctx.runner.advisory_lock(ctx.target, engine=ctx.engine, lock_key=ctx.db_id):
            # Relectura BAJO el lock: lo leído antes pudo cambiar si un apply estaba corriendo.
            progress = migration_progress.get_progress(ctx.db_id, ctx.spec.id, "up")
            last = progress.last_statement_index if progress is not None else 0
            if last != statement - 1:
                raise self._skip_refused(
                    recovery_codes.SKIP_REASON_CHECKPOINT_MISMATCH,
                    f"El avance guardado está en la sentencia {last}: solo se puede dar por hecha "
                    f"la {last + 1}.",
                    expected_statement=last + 1,
                )
            if progress is not None and (
                progress.migration_checksum != ctx.spec.checksum or progress.total_statements != total
            ):
                raise self._skip_refused(
                    recovery_codes.SKIP_REASON_CHECKSUM_MISMATCH,
                    "El SQL de la versión cambió desde que se guardó el avance.",
                )
            checked = self._verify_one(ctx, statement)
            if checked.verification != recovery_codes.VERIFY_PRESENT_SAME:
                raise AppHttpException(
                    message=(
                        "La sentencia no está comprobada como presente en el esquema real, así "
                        "que no se da por hecha."
                    ),
                    status_code=409,
                    public_context={
                        "code": recovery_codes.CODE_SKIP_NOT_VERIFIED,
                        "statement": statement,
                        "verification": checked.verification,
                        "reason": checked.reason,
                        "differences": [
                            {"object": d.object, "field": d.field, "expected": d.expected, "actual": d.actual}
                            for d in checked.differences
                        ],
                    },
                )
            migration_progress.record_statement(
                ctx.db_id, ctx.spec.id, "up", statement, total, ctx.spec.checksum
            )
        audit.record(
            "migration.recovery_skip_statement",
            admin=admin,
            target_type="managed_database",
            target_id=ctx.db_id,
            server_id=ctx.server_id,
            touched_engine=True,
            detail=f"sentencia {statement}/{total} de {version} dada por hecha (verificada)",
        )
        return {
            "managed_database_id": ctx.db_id,
            "version": version,
            "statement": statement,
            "total_statements": total,
            "last_statement_index": statement,
            "remaining_statements": total - statement,
            "next_action": recovery_codes.ACTION_APPLY_FORCE,
        }

    def mark_applied(
        self,
        db_id: int,
        *,
        version: str,
        confirm_version: str,
        admin: "dict | Actor | None" = None,
    ) -> dict:
        """
        Da la versión ENTERA por aplicada (stamp con ``force`` a esa versión), pero SOLO si el
        esquema real tiene cada una de sus sentencias (``present_same`` en todas, sin truncar).

        Es lo que ``stamp`` no podía garantizar: un stamp a la versión que falló afirma que corrieron
        sentencias que quizá nunca corrieron. Acá el servidor lo comprueba antes. La comprobación y
        el stamp no son atómicos (``stamp`` toma su propio lock), pero lo comprobado es el esquema que
        la persona ya tenía a la vista, y una carrera exigiría que alguien lo cambie en ese instante.
        """
        self._confirm(version=version, confirm_version=confirm_version)
        ctx = self._statement_context(db_id, version)
        if ctx.engine not in verification.SUPPORTED_ENGINES:
            raise AppHttpException(
                message="La comprobación del esquema real solo existe para MySQL y MariaDB.",
                status_code=409,
                public_context={
                    "code": recovery_codes.CODE_MARK_APPLIED_NOT_VERIFIED,
                    "reason": recovery_codes.VERIFY_UNSUPPORTED_ENGINE,
                },
            )
        results = self._read_schema(ctx.target, ctx.db_name, ctx.statements, ctx.engine)
        out = self._verify_out(
            ctx.db_id, ctx.db_name, version, ctx.engine, results, checkpoint=None,
            truncated=len(ctx.statements) > verification.MAX_STATEMENTS,
        )
        if not out["all_present_same"]:
            raise AppHttpException(
                message=(
                    "No todas las sentencias están comprobadas como presentes en el esquema real, "
                    "así que la versión no se da por aplicada."
                ),
                status_code=409,
                public_context={
                    "code": recovery_codes.CODE_MARK_APPLIED_NOT_VERIFIED,
                    "summary": out["summary"],
                    "first_not_same": next(
                        (
                            s["seq"]
                            for s in out["statements"]
                            if s["verification"] != recovery_codes.VERIFY_PRESENT_SAME
                        ),
                        None,
                    ),
                },
            )
        audit.record_intent(
            "migration.recovery_mark_applied",
            admin=admin,
            target_type="managed_database",
            target_id=ctx.db_id,
            server_id=ctx.server_id,
            detail=f"dar por aplicada la versión {version}: las {len(results)} sentencias están en el esquema real",
        )
        status = self.migrations.stamp(db_id, version, force=True, admin=admin)
        return {"verification": out["summary"], "status": status}

    def _verify_one(self, ctx: "_StatementContext", seq: int) -> verification.StatementVerification:
        """Verifica SOLO la sentencia ``seq`` (1-based) con una conexión de solo lectura."""
        plan = verification.plan_statement(seq, ctx.statements[seq - 1])
        try:
            with database_connection(ctx.target, ctx.db_name) as conn:
                return verification.verify_plan(plan, verification.MySqlSchemaReader(conn))
        except AppHttpException:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.exception("No se pudo leer el esquema de la BD para verificar la sentencia.")
            raise map_driver_error(
                exc, op="recovery_verify", target=ctx.target, extra={"database": ctx.db_name}
            ) from exc


    @staticmethod
    def _read_schema(
        target, db_name: str, statements: list[str], engine: EngineType
    ) -> list[verification.StatementVerification]:
        """Abre UNA conexión de solo lectura y verifica. Nunca vuelca ``str(exc)`` del motor: el
        detalle va al log con el Request ID y el cliente recibe el error ya traducido."""
        try:
            with database_connection(target, db_name) as conn:
                try:
                    # Cinturón y tirantes: el lector solo ejecuta SELECT, y además la sesión
                    # queda en solo lectura si el motor lo admite.
                    conn.exec_driver_sql("SET SESSION TRANSACTION READ ONLY")
                except Exception:  # noqa: BLE001 — no es condición para leer
                    logger.warning("No se pudo fijar la sesión de verificación en solo lectura.")
                return verification.verify_statements(
                    statements, engine, verification.MySqlSchemaReader(conn)
                )
        except AppHttpException:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.exception("No se pudo leer el esquema de la BD para verificar sus sentencias.")
            raise map_driver_error(
                exc, op="recovery_verify", target=target, extra={"database": db_name}
            ) from exc

    @staticmethod
    def _verify_out(
        db_id: int,
        db_name: str,
        version: str,
        engine: EngineType,
        results: list[verification.StatementVerification],
        *,
        checkpoint: int | None,
        truncated: bool,
    ) -> dict:
        counts = {
            verdict: sum(1 for r in results if r.verification == verdict)
            for verdict in (
                recovery_codes.VERIFY_PRESENT_SAME,
                recovery_codes.VERIFY_PRESENT_DIFFERENT,
                recovery_codes.VERIFY_MISSING,
                recovery_codes.VERIFY_NOT_VERIFIABLE,
            )
        }
        return {
            "managed_database_id": db_id,
            "database_name": db_name,
            "version": version,
            "engine": engine,
            "verified_at": datetime.now(UTC),
            "truncated": truncated,
            "all_present_same": bool(results) and counts["present_same"] == len(results) and not truncated,
            # El DDL de MySQL/MariaDB no es transaccional: un intento previo pudo ejecutar MÁS
            # sentencias de las que alcanzó a registrar. Las que ya están presentes más allá de la
            # que toca según el avance guardado delatan ese atraso.
            "beyond_checkpoint": (
                []
                if checkpoint is None
                else [
                    r.seq
                    for r in results
                    if r.seq > checkpoint + 1 and r.verification == recovery_codes.VERIFY_PRESENT_SAME
                ]
            ),
            "summary": {"total": len(results), **counts},
            "statements": [
                {
                    "seq": r.seq,
                    "sql_preview": r.sql_preview,
                    "verification": r.verification,
                    "reason": r.reason,
                    "objects": r.objects,
                    "differences": [
                        {
                            "object": d.object,
                            "field": d.field,
                            "expected": d.expected,
                            "actual": d.actual,
                        }
                        for d in r.differences
                    ],
                    "compared": r.compared,
                    "not_compared": r.not_compared,
                    "checkpoint_applied": None if checkpoint is None else r.seq <= checkpoint,
                }
                for r in results
            ],
        }

    @staticmethod
    def _reject_without_blueprint(session, db_id: int) -> ManagedDatabase | None:
        """
        409 con código si la BD existe pero no tiene blueprint. Va ANTES de ``_load_context``,
        que para el mismo caso responde 422 sin código (ahí el request de aplicar es el inválido;
        acá el request es válido y lo que lo impide es el estado del recurso). La BD inexistente
        sigue siendo el 404 de ``_load_context``. Devuelve la fila para que quien llama la
        retenga: así la lectura de ``_load_context`` sale del identity map y no cuesta otra consulta.
        """
        md = session.get(ManagedDatabase, db_id)
        if md is not None and md.model_id is None:
            raise AppHttpException(
                message=("La BD no tiene un blueprint asignado: no hay migraciones que recuperar."),
                status_code=409,
                public_context={"code": recovery_codes.CODE_RECOVERY_NO_BLUEPRINT},
                context={"managed_database_id": db_id},
            )
        return md

    @staticmethod
    def _version_names(session, model_id: int) -> dict[str, str]:
        """``{versión: nombre}`` del blueprint en orden NUMÉRICO (el último es el head)."""
        rows = (
            session.query(ModelMigration.version, ModelMigration.name)
            .filter(ModelMigration.model_id == model_id)
            .all()
        )
        rows.sort(key=lambda row: version_sort_key(row.version))
        return {row.version: row.name for row in rows}

    @staticmethod
    def _attempts(session, db_id: int) -> list[dict]:
        """Últimos intentos de ESTA BD, más reciente primero, con el saneado de ``history()``."""
        rows = (
            ManagedMigrationController._history_query(session, db_id)
            .order_by(*ManagedMigrationController._HISTORY_ORDER)
            .limit(recovery.ATTEMPTS_LIMIT)
            .all()
        )
        return [
            recovery.attempt_from_event(ManagedMigrationController._public_event(*row))
            for row in rows
        ]

    @staticmethod
    def _specs_in_play(
        session, model_id: int, incomplete: list[dict], failure_event: dict | None
    ) -> dict[int, MigrationSpec]:
        """
        Solo las versiones que importan (la del fallo y las de los checkpoints), con su
        manifiesto: el SQL de las demás versiones del blueprint no se paga.
        """
        ids = {row["model_migration_id"] for row in incomplete}
        if failure_event and failure_event["model_migration_id"] is not None:
            ids.add(failure_event["model_migration_id"])
        if not ids:
            return {}
        specs = ManagedMigrationController._load_specs(session, model_id, only_ids=ids)
        return {spec.id: spec for spec in specs}

    @staticmethod
    def _focus_spec(
        specs_by_id: dict[int, MigrationSpec],
        failure_event: dict | None,
        progress_row: dict | None,
    ) -> MigrationSpec | None:
        """
        La versión cuyas sentencias se muestran: la que falló; sin fallo vigente, la del avance
        parcial. ``None`` si la versión ya no existe en el blueprint.
        """
        if failure_event is not None:
            return specs_by_id.get(failure_event["model_migration_id"])
        if progress_row is not None:
            return specs_by_id.get(progress_row["model_migration_id"])
        return None

    @staticmethod
    def _sql_frozen(session, spec: MigrationSpec | None) -> bool:
        """
        ¿Se puede editar el SQL de esa versión? Es la MISMA decisión que el listado de versiones
        (``_policy_flags``), no una copia: si la regla del freeze cambia, la pantalla la sigue.
        """
        if spec is None:
            return False
        row = session.get(ModelMigration, spec.id)
        if row is None:
            return False
        flags = ModelMigrationController._policy_flags(session, [row])
        return bool(flags.get(row.id, {}).get("sql_frozen"))

    @staticmethod
    def _blueprint_databases(session, model_id: int) -> list:
        """Las BDs del blueprint con su servidor y entorno: UNA consulta, sin N+1."""
        return (
            session.query(
                ManagedDatabase.id.label("id"),
                ManagedDatabase.name.label("name"),
                ManagedDatabase.status.label("status"),
                ManagedDatabase.model_version.label("version"),
                ManagedDatabase.server_id.label("server_id"),
                Server.name.label("server_name"),
                Server.engine.label("engine"),
                Environment.slug.label("environment_slug"),
            )
            .join(Server, Server.id == ManagedDatabase.server_id)
            .outerjoin(Environment, Environment.id == ManagedDatabase.environment_id)
            .filter(ManagedDatabase.model_id == model_id)
            .order_by(ManagedDatabase.id.asc())
            .all()
        )

    @staticmethod
    def _engine_versions_by_server(session, server_ids: set[int]) -> dict[int, str]:
        """
        Versión del motor por servidor: la del evento de migración MÁS RECIENTE que la registró
        (de cualquier BD de ese servidor). Es lo único que el gateway sabe sin abrir conexión;
        puede estar desactualizada si el motor se actualizó después. Una consulta en total.
        """
        if not server_ids:
            return {}
        latest = (
            session.query(
                ManagedDatabase.server_id.label("server_id"),
                func.max(DatabaseMigrationHistory.id).label("event_id"),
            )
            .join(
                ManagedDatabase,
                ManagedDatabase.id == DatabaseMigrationHistory.managed_database_id,
            )
            .filter(
                ManagedDatabase.server_id.in_(server_ids),
                DatabaseMigrationHistory.engine_version.isnot(None),
            )
            .group_by(ManagedDatabase.server_id)
            .subquery()
        )
        rows = (
            session.query(latest.c.server_id, DatabaseMigrationHistory.engine_version)
            .join(DatabaseMigrationHistory, DatabaseMigrationHistory.id == latest.c.event_id)
            .all()
        )
        return {row.server_id: row.engine_version for row in rows}

    # ------------------------------------------------------------------ #
    # Composición (sin I/O)                                              #
    # ------------------------------------------------------------------ #
    def _progress(
        self,
        progress_row: dict | None,
        specs_by_id: dict[int, MigrationSpec],
        engine: EngineType,
    ) -> dict | None:
        """
        El avance parcial con su veredicto de reconciliación, salido de ``_partial_entry`` (la
        misma entrada que ``/migrations/status``). Un checkpoint cuya versión ya no está en el
        blueprint no se muestra: el FK es CASCADE, así que solo pasa en una carrera con un borrado.
        """
        if progress_row is None:
            return None
        spec = specs_by_id.get(progress_row["model_migration_id"])
        if spec is None:
            return None
        entry = ManagedMigrationController._partial_entry(spec, engine, progress_row)
        return {
            "version": entry["version"],
            "applied_statements": entry["applied_statements"],
            "total_statements": entry["total_statements"],
            "manifest_available": bool(self.migrations.runner.usable_manifest(spec, engine)),
            "reconcilable": entry["reconcilable"],
            "reconcilable_with_force": entry["reconcilable_with_force"],
            "reason": entry["reason"],
            # Viaja hasta ``compute_actions`` y se descarta en el schema: no es parte del contrato.
            "reason_code": entry["reason_code"],
        }

    @staticmethod
    def _failure(failure_event: dict | None, progress: dict | None, manifest) -> dict | None:
        """``failure`` con el total de sentencias: del checkpoint si es de esa versión, si no del manifiesto."""
        if failure_event is None:
            return None
        if progress is not None and progress["version"] == failure_event["version"]:
            total = progress["total_statements"]
        else:
            total = len(manifest) or None
        return recovery.failure_from_event(failure_event, total_statements=total)

    @staticmethod
    def _statements(
        spec: MigrationSpec | None,
        manifest,
        progress: dict | None,
        failure_event: dict | None,
        *,
        engine: EngineType,
    ) -> tuple[list[dict], bool]:
        """
        Sentencias de la versión en foco y si la lista se recortó. El checkpoint solo cuenta si es
        de ESA versión.

        Con manifiesto, una fila por sentencia (con su tipo de objeto y reverso). Sin él, las
        sentencias numeradas de ``MigrationRunner.statement_lists`` —la misma fuente que el
        checkpoint—: no abre conexión y el SQL ya lo expone ``blueprints.read``. Hasta ahora una
        versión escrita a mano devolvía la lista vacía y el SQL que falló no se veía en el panel.
        """
        if spec is None:
            return [], False
        applied = (
            progress["applied_statements"]
            if progress is not None and progress["version"] == spec.version
            else None
        )
        failed = failure_event is not None and failure_event["version"] == spec.version
        if manifest:
            listed = recovery.build_statements(manifest, spec.kind, applied=applied, failed=failed)
            return listed, len(manifest) > recovery.MAX_STATEMENTS_LISTED
        sql_list, _down, _pinned = MigrationRunner().statement_lists(spec, engine)
        listed = recovery.build_statements_from_sql(
            sql_list, spec.kind, applied=applied, failed=failed
        )
        return listed, len(sql_list) > recovery.MAX_STATEMENTS_LISTED

    @staticmethod
    def _databases_payload(
        rows: list,
        names: dict[str, str],
        latest: str | None,
        engine_versions: dict[int, str],
        *,
        include_items: bool,
        limit: int | None = _DATABASES_IN_DIAGNOSIS,
    ) -> dict:
        """``blueprint_databases``: el resumen siempre; el detalle por BD solo con ``databases.read``."""
        items = [
            {
                "managed_database_id": row.id,
                "name": row.name,
                "environment_slug": row.environment_slug,
                "server_name": row.server_name,
                "engine": getattr(row.engine, "value", row.engine),
                "engine_version": engine_versions.get(row.server_id),
                "version": row.version,
                "version_name": names.get(row.version) if row.version else None,
                "state": recovery.database_state(row.status, row.version, latest),
            }
            for row in rows
        ]
        summary = recovery.summarize(item["state"] for item in items)
        # El diagnóstico trae SOLO las primeras por relevancia (con error primero): la lista completa,
        # paginada y filtrable, se pide aparte (``databases_page``). Sin tope, la respuesta crecía
        # con cada base del blueprint.
        ranked = recovery.filter_databases(items, state=None, query=None)
        shown = (ranked if limit is None else ranked[:limit]) if include_items else []
        return {
            "source": "inventory",
            "summary": summary,
            "items": shown,
            "items_truncated": include_items and len(ranked) > len(shown),
        }
