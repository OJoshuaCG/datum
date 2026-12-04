"""
Lista las operaciones en segundo plano que el reaper del gateway marcaría como ABANDONADAS
(``pending``/``running`` sin avance durante más de ``OPERATIONS_ABANDONED_AFTER_HOURS`` horas).

SOLO LECTURA, a propósito: no existe un modo que escriba. El cierre real lo hace el gateway en
marcha (al arrancar y cada ``OPERATIONS_REAPER_INTERVAL_MINUTES``), que es el único que sabe qué
workers siguen vivos en su proceso. Este script NO ve esos workers, así que su lista es un
SUPERCONJUNTO de lo que el gateway cerraría. ``--dry-run`` se acepta por claridad y es el
comportamiento por defecto y único.

Imprime solo ids internos, tipo, estado y antigüedad (nada personal). Lee la BD de metadatos del
gateway del ``.env`` del entorno; no abre conexión a ningún servidor de bases de terceros.

Uso (desde la raíz del repo):

    .venv/bin/python scripts/reap_abandoned_operations.py
    .venv/bin/python scripts/reap_abandoned_operations.py --dry-run
"""

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPOSITORY_ROOT))

from app.core.database import Database  # noqa: E402
from app.models.clone_batch import CloneBatch  # noqa: E402
from app.models.clone_job import CloneJob  # noqa: E402
from app.models.collation_conversion_job import CollationConversionJob  # noqa: E402
from app.models.export_job import ExportJob  # noqa: E402
from app.models.migration_apply_job import MigrationApplyJob  # noqa: E402
from app.services import abandoned_operations  # noqa: E402
from app.services import operations_catalog as catalog  # noqa: E402

MODEL_BY_KIND = {
    catalog.KIND_APPLY_ALL: MigrationApplyJob,
    catalog.KIND_CLONE_BATCH: CloneBatch,
    catalog.KIND_CLONE: CloneJob,
    catalog.KIND_EXPORT: ExportJob,
    catalog.KIND_COLLATION: CollationConversionJob,
}


def build_report(session, now: datetime | None = None) -> list[dict]:
    """Una fila por operación que se cerraría: tipo, id, estado, último avance y horas sin avance."""
    now = now or datetime.now(UTC).replace(tzinfo=None)
    report: list[dict] = []
    candidates = abandoned_operations.find_abandoned(session, now)
    for kind, ids in candidates.items():
        if not ids:
            continue
        model = MODEL_BY_KIND[kind]
        rows = (
            session.query(model.id, model.status, model.updated_at)
            .filter(model.id.in_(ids))
            .order_by(model.id)
            .all()
        )
        for row in rows:
            hours_without_progress = (now - row.updated_at).total_seconds() / 3600
            report.append(
                {
                    "kind": kind,
                    "id": row.id,
                    "status": row.status,
                    "last_progress_at": row.updated_at,
                    "hours_without_progress": round(hours_without_progress, 1),
                }
            )
    return report


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Es el único modo: solo lista, nunca escribe (se acepta por claridad).",
    )
    return parser.parse_args()


def main() -> int:
    parse_arguments()
    if catalog.ABANDONED_AFTER is None:
        print("OPERATIONS_ABANDONED_AFTER_HOURS <= 0: el reaper está desactivado; no hay nada que listar.")
        return 0
    session = Database().get_declarative_base_session()
    try:
        report = build_report(session)
    finally:
        session.close()
    print(f"Umbral: {catalog.ABANDONED_AFTER_HOURS} h sin avance. Modo: DRY-RUN (solo lectura).")
    for entry in report:
        print(
            f"{entry['kind']:<12} id={entry['id']:<8} status={entry['status']:<8} "
            f"último avance={entry['last_progress_at']:%Y-%m-%d %H:%M} "
            f"({entry['hours_without_progress']} h)"
        )
    print(f"Se marcarían como interrupted: {len(report)} operación(es). No se modificó nada.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
