"""Migrações incrementais do esquema SQLite usado pela aplicação."""

from database import create_connection, set_schema_ready


def _migrar_esquema_legado(conn):
    # Reaproveita as conversões já existentes para preservar dados de versões antigas.
    from repositories.auditoria_repository import _garantir_historico_cadastros
    from repositories.blocos_assinatura_repository import _garantir_tabelas as garantir_blocos
    from repositories.marcadores_repository import _garantir_tabelas as garantir_marcadores
    from repositories.processos_repository import (
        _garantir_coluna_nivel_acesso,
        _garantir_tabela_documentos_editoriais,
        _garantir_tabela_historico,
        _garantir_tabela_comentarios,
    )

    _garantir_coluna_nivel_acesso(conn)
    _garantir_tabela_historico(conn)
    _garantir_tabela_comentarios(conn)
    _garantir_tabela_documentos_editoriais(conn)
    garantir_marcadores(conn)
    garantir_blocos(conn)
    _garantir_historico_cadastros(conn)


def _migrar_primeiro_login(conn):
    colunas = {coluna[1] for coluna in conn.execute("PRAGMA table_info(usuarios)").fetchall()}
    if "primeiro_login_em" not in colunas:
        # Contas existentes recebem NULL para que a recomendação apareça no
        # primeiro login após esta atualização. Contas novas também começam em NULL.
        conn.execute("ALTER TABLE usuarios ADD COLUMN primeiro_login_em TEXT")


MIGRATIONS = ((1, _migrar_esquema_legado), (2, _migrar_primeiro_login))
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
        set_schema_ready(True)
        return current, LATEST_VERSION
    except Exception:
        set_schema_ready(False)
        conn.rollback()
        raise
    finally:
        conn.close()
