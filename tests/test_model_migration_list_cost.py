"""
Costo del listado de versiones de un blueprint.

``GET /database-models/{id}/migrations`` pinta un resumen por versión, y ``ModelMigration`` trae
cinco columnas ``LONGTEXT`` de SQL (hasta 256 KB cada una) que ese resumen no usa. Lo que se
fija acá no es el tiempo —eso depende del motor— sino QUÉ se le pide a la base:

- La consulta del listado no trae ``up_sql``, ``up_sql_*`` ni ``down_sql``: las tres insignias
  ``has_*`` se calculan con ``IS NOT NULL`` en la base.
- Los hechos derivados del SQL (siembra, COLLATE forzado, destructiva) se memoizan por
  ``checksum``: la segunda lectura de la misma página no vuelve a leer SQL.
- El contenido NO cambia: el resumen sigue coincidiendo con el detalle de la misma versión.
"""

import re

import pytest
from sqlalchemy import event

from app.core.database import Database
from app.services.db_admin import migration_facts

SEED_SQL = "INSERT INTO users (id) VALUES (1)"
COLLATE_SQL = "CREATE TABLE t (n VARCHAR(10)) COLLATE utf8mb4_general_ci"
DROP_SQL = "DROP TABLE legacy"


@pytest.fixture()
def blueprint(admin_client):
    # La memoria por checksum es de proceso: se vacía para que cada test parta de cero.
    with migration_facts._by_checksum_lock:
        migration_facts._by_checksum.clear()
    model_id = admin_client.post(
        "/api/v1/database-models", json={"name": "WA", "slug": "wa"}
    ).json()["data"]["id"]
    for version, sql, extra in (
        ("0001", COLLATE_SQL, {"up_sql_mysql": "CREATE TABLE t (n VARCHAR(10))"}),
        ("0002", SEED_SQL, {"down_sql": "DELETE FROM users WHERE id = 1"}),
        ("0003", DROP_SQL, {}),
    ):
        r = admin_client.post(
            f"/api/v1/database-models/{model_id}/migrations",
            json={"version": version, "name": f"v{version}", "up_sql": sql, **extra},
        )
        assert r.status_code == 201, r.text
    return model_id


class _Queries:
    """Captura el SQL que se emite contra la BD del gateway mientras dura el ``with``."""

    def __init__(self):
        self.statements: list[str] = []

    def __enter__(self):
        self._engine = Database().get_declarative_base_session().get_bind()
        event.listen(self._engine, "before_cursor_execute", self._on)
        return self

    def __exit__(self, *exc):
        event.remove(self._engine, "before_cursor_execute", self._on)

    def _on(self, conn, cursor, statement, parameters, context, executemany):
        self.statements.append(statement)

    def selecting_sql_columns(self) -> list[str]:
        """Consultas a ``model_migrations`` que piden el CONTENIDO de alguna columna de SQL
        (no su ``IS NOT NULL``)."""
        found = []
        for st in self.statements:
            if "FROM model_migrations" not in st:
                continue
            select_list = st.split("FROM model_migrations", 1)[0]
            for column in ("up_sql", "up_sql_mysql", "up_sql_postgresql", "down_sql"):
                # Una columna "pedida" aparece como ``model_migrations.col`` sin ``IS NOT NULL``.
                for match in re.finditer(rf"model_migrations\.{column}\b(?! IS NOT NULL)", select_list):
                    found.append(f"{column}: {st[:120]}")
                    break
        return found


def _list(client, model_id):
    r = client.get(f"/api/v1/database-models/{model_id}/migrations?page=1&size=50")
    assert r.status_code == 200, r.text
    return {item["version"]: item for item in r.json()["data"]}


def test_la_primera_lectura_solo_pide_up_sql_para_calcular_hechos(admin_client, blueprint):
    with _Queries() as q:
        _list(admin_client, blueprint)
    pedidas = q.selecting_sql_columns()
    # El único SELECT que trae SQL es el de ``(id, up_sql)`` de las filas sin hechos conocidos.
    assert pedidas, "la primera lectura tiene que calcular los hechos"
    assert all(p.startswith("up_sql:") for p in pedidas), pedidas
    assert not any("up_sql_mysql" in p or "down_sql" in p for p in pedidas)


def test_la_segunda_lectura_no_pide_ninguna_columna_de_sql(admin_client, blueprint):
    _list(admin_client, blueprint)  # calienta la memoria por checksum
    with _Queries() as q:
        _list(admin_client, blueprint)
    assert q.selecting_sql_columns() == []


def test_el_resumen_sigue_diciendo_lo_mismo(admin_client, blueprint):
    items = _list(admin_client, blueprint)
    assert items["0001"]["has_mysql_override"] is True
    assert items["0001"]["has_postgresql_override"] is False
    assert items["0001"]["has_rollback"] is False
    assert items["0001"]["forced_collations"]
    assert items["0002"]["has_seed"] is True
    assert items["0002"]["has_rollback"] is True
    assert items["0003"]["destructive"] is True


def test_el_resumen_coincide_con_el_detalle_de_cada_version(admin_client, blueprint):
    items = _list(admin_client, blueprint)
    for version, summary in items.items():
        detail = admin_client.get(
            f"/api/v1/database-models/{blueprint}/migrations/{version}"
        ).json()["data"]
        for key in ("checksum", "has_seed", "forced_collations", "destructive", "kind", "reviewed"):
            assert summary[key] == detail[key], (version, key)
        # Las insignias ``has_*`` del resumen equivalen a la presencia del contenido en el detalle.
        assert summary["has_mysql_override"] == (detail["up_sql_mysql"] is not None), version
        assert summary["has_postgresql_override"] == (
            detail["up_sql_postgresql"] is not None
        ), version
        assert summary["has_rollback"] == (detail["down_sql"] is not None), version


def test_editar_el_sql_cambia_el_checksum_y_por_tanto_los_hechos(admin_client, blueprint):
    before = _list(admin_client, blueprint)["0003"]
    assert before["destructive"] is True
    r = admin_client.patch(
        f"/api/v1/database-models/{blueprint}/migrations/0003",
        json={"up_sql": "CREATE TABLE ok (id INT)"},
    )
    assert r.status_code == 200, r.text
    after = _list(admin_client, blueprint)["0003"]
    assert after["checksum"] != before["checksum"]
    assert after["destructive"] is False
