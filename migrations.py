"""Migrações incrementais do esquema SQLite usado pela aplicação."""

from database import create_connection
from schema import criar_esquema


def _criar_esquema_inicial(conn):
    criar_esquema(conn)


def _migrar_primeiro_login(conn):
    colunas = {coluna[1] for coluna in conn.execute("PRAGMA table_info(usuarios)").fetchall()}
    if "primeiro_login_em" not in colunas:
        # Contas existentes recebem NULL para que a recomendação apareça no
        # primeiro login após esta atualização. Contas novas também começam em NULL.
        conn.execute("ALTER TABLE usuarios ADD COLUMN primeiro_login_em TEXT")


MIGRATIONS = ((1, _criar_esquema_inicial), (2, _migrar_primeiro_login))
LATEST_VERSION = max((version for version, _ in MIGRATIONS), default=0)


def run_migrations():
    conn = create_connection()
    try:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            "version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL DEFAULT (datetime('now')))"
        )
        current = conn.execute("SELECT COALESCE(MAX(version), 0) FROM schema_migrations").fetchone()[0]
        for version, upgrade in MIGRATIONS:
            if version <= current:
                continue
            upgrade(conn)
            conn.execute("INSERT INTO schema_migrations(version) VALUES (?)", (version,))
            conn.commit()
            current = version
        return current, LATEST_VERSION
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
