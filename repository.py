"""Cria, de forma idempotente, o esquema SQLite usado pela aplicação.

Este arquivo define o esquema inicial completo. Atualizações para bancos que já
existem continuam sendo responsabilidade de ``migrations.py``.
"""

import sqlite3

from domain.process_status import StatusProcesso


DATABASE_PATH = "banco.db"


SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS schema_migrations (
        version     INTEGER PRIMARY KEY,
        applied_at  TEXT NOT NULL DEFAULT (datetime('now'))
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS setores (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        nome        TEXT NOT NULL UNIQUE,
        descricao   TEXT,
        ativo       INTEGER NOT NULL DEFAULT 1
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS mesas (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        nome      TEXT NOT NULL,
        setor_id  INTEGER NOT NULL,
        ativa     INTEGER NOT NULL DEFAULT 1,
        FOREIGN KEY (setor_id) REFERENCES setores(id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS usuarios (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        nome          TEXT NOT NULL,
        email         TEXT NOT NULL UNIQUE,
        senha         TEXT NOT NULL,
        cargo         TEXT,
        nivel_acesso  INTEGER NOT NULL DEFAULT 1,
        setor_id      INTEGER NOT NULL,
        ativo         INTEGER NOT NULL DEFAULT 1,
        primeiro_login_em TEXT,
        FOREIGN KEY (setor_id) REFERENCES setores(id)
    )
    """,
    f"""
    CREATE TABLE IF NOT EXISTS processos (
        id                           INTEGER PRIMARY KEY AUTOINCREMENT,
        numero                       TEXT NOT NULL UNIQUE,
        assunto                      TEXT NOT NULL,
        descricao                    TEXT,
        situacao                     TEXT NOT NULL DEFAULT '{StatusProcesso.EM_ANDAMENTO.value}',
        nivel_acesso                 TEXT NOT NULL DEFAULT 'restrito',
        setor_responsavel_id         INTEGER NOT NULL,
        setor_criacao_id             INTEGER,
        responsavel_id               INTEGER,
        mesa_atual_id                INTEGER,
        criado_por_id                INTEGER NOT NULL,
        criado_em                    TEXT NOT NULL DEFAULT (datetime('now')),
        atualizado_em                TEXT NOT NULL DEFAULT (datetime('now')),
        sobrestado_ate               TEXT,
        situacao_antes_sobrestamento TEXT,
        sobrestado_por_id            INTEGER,
        FOREIGN KEY (setor_responsavel_id) REFERENCES setores(id),
        FOREIGN KEY (setor_criacao_id) REFERENCES setores(id),
        FOREIGN KEY (responsavel_id) REFERENCES usuarios(id),
        FOREIGN KEY (mesa_atual_id) REFERENCES mesas(id),
        FOREIGN KEY (criado_por_id) REFERENCES usuarios(id),
        FOREIGN KEY (sobrestado_por_id) REFERENCES usuarios(id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS documentos (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        processo_id     INTEGER NOT NULL,
        nome            TEXT NOT NULL,
        caminho_arquivo TEXT NOT NULL,
        tipo            TEXT,
        tamanho_bytes   INTEGER,
        enviado_por_id  INTEGER NOT NULL,
        criado_em       TEXT NOT NULL DEFAULT (datetime('now')),
        FOREIGN KEY (processo_id) REFERENCES processos(id),
        FOREIGN KEY (enviado_por_id) REFERENCES usuarios(id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS documentos_editoriais (
        id                 INTEGER PRIMARY KEY AUTOINCREMENT,
        processo_id        INTEGER NOT NULL,
        nome               TEXT NOT NULL,
        conteudo_html      TEXT NOT NULL,
        margem_horizontal  REAL NOT NULL DEFAULT 0.0529166667,
        margem_vertical    REAL NOT NULL DEFAULT 0.0529166667,
        tipo_documento     TEXT NOT NULL DEFAULT 'Arquivo',
        criado_por_id      INTEGER NOT NULL,
        atualizado_por_id  INTEGER NOT NULL,
        criado_em          TEXT NOT NULL DEFAULT (datetime('now')),
        atualizado_em      TEXT NOT NULL DEFAULT (datetime('now')),
        pdf_documento_id   INTEGER,
        FOREIGN KEY (processo_id) REFERENCES processos(id),
        FOREIGN KEY (criado_por_id) REFERENCES usuarios(id),
        FOREIGN KEY (atualizado_por_id) REFERENCES usuarios(id),
        FOREIGN KEY (pdf_documento_id) REFERENCES documentos(id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS historico (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        processo_id INTEGER,
        usuario_id  INTEGER NOT NULL,
        acao        TEXT NOT NULL,
        descricao   TEXT,
        criado_em   TEXT NOT NULL DEFAULT (datetime('now')),
        FOREIGN KEY (processo_id) REFERENCES processos(id),
        FOREIGN KEY (usuario_id) REFERENCES usuarios(id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS processo_historico (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        processo_id INTEGER NOT NULL,
        usuario_id  INTEGER NOT NULL,
        acao        TEXT NOT NULL,
        descricao   TEXT,
        criado_em   TEXT NOT NULL DEFAULT (datetime('now')),
        FOREIGN KEY (processo_id) REFERENCES processos(id),
        FOREIGN KEY (usuario_id) REFERENCES usuarios(id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS processo_comentarios (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        processo_id INTEGER NOT NULL,
        mesa_id     INTEGER NOT NULL,
        usuario_id  INTEGER NOT NULL,
        texto       TEXT NOT NULL,
        criado_em   TEXT NOT NULL DEFAULT (datetime('now')),
        FOREIGN KEY (processo_id) REFERENCES processos(id),
        FOREIGN KEY (mesa_id) REFERENCES mesas(id),
        FOREIGN KEY (usuario_id) REFERENCES usuarios(id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS tramitacoes (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        processo_id     INTEGER NOT NULL,
        mesa_origem_id  INTEGER,
        mesa_destino_id INTEGER NOT NULL,
        usuario_id      INTEGER NOT NULL,
        observacao      TEXT,
        criado_em       TEXT NOT NULL DEFAULT (datetime('now')),
        FOREIGN KEY (processo_id) REFERENCES processos(id),
        FOREIGN KEY (mesa_origem_id) REFERENCES mesas(id),
        FOREIGN KEY (mesa_destino_id) REFERENCES mesas(id),
        FOREIGN KEY (usuario_id) REFERENCES usuarios(id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS processos_acessos_exclusivos (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        processo_id     INTEGER NOT NULL,
        usuario_id      INTEGER NOT NULL,
        concedido_por_id INTEGER NOT NULL,
        criado_em       TEXT NOT NULL DEFAULT (datetime('now')),
        UNIQUE (processo_id, usuario_id),
        FOREIGN KEY (processo_id) REFERENCES processos(id),
        FOREIGN KEY (usuario_id) REFERENCES usuarios(id),
        FOREIGN KEY (concedido_por_id) REFERENCES usuarios(id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS processos_anexados (
        id                   INTEGER PRIMARY KEY AUTOINCREMENT,
        processo_principal_id INTEGER NOT NULL,
        processo_anexado_id  INTEGER NOT NULL UNIQUE,
        mesa_id               INTEGER NOT NULL,
        usuario_id            INTEGER NOT NULL,
        criado_em             TEXT NOT NULL DEFAULT (datetime('now')),
        CHECK (processo_principal_id != processo_anexado_id),
        FOREIGN KEY (processo_principal_id) REFERENCES processos(id),
        FOREIGN KEY (processo_anexado_id) REFERENCES processos(id),
        FOREIGN KEY (mesa_id) REFERENCES mesas(id),
        FOREIGN KEY (usuario_id) REFERENCES usuarios(id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS processos_relacionados (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        processo_id     INTEGER NOT NULL,
        processo_rel_id INTEGER NOT NULL,
        tipo_relacao    TEXT NOT NULL DEFAULT 'relacionado',
        criado_por_id   INTEGER NOT NULL,
        criado_em       TEXT NOT NULL DEFAULT (datetime('now')),
        UNIQUE (processo_id, processo_rel_id),
        FOREIGN KEY (processo_id) REFERENCES processos(id),
        FOREIGN KEY (processo_rel_id) REFERENCES processos(id),
        FOREIGN KEY (criado_por_id) REFERENCES usuarios(id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS marcadores (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        mesa_id   INTEGER NOT NULL,
        nome      TEXT NOT NULL,
        cor       TEXT NOT NULL DEFAULT '#888888',
        icone     TEXT NOT NULL DEFAULT '📌',
        descricao TEXT NOT NULL DEFAULT '',
        UNIQUE (mesa_id, nome),
        FOREIGN KEY (mesa_id) REFERENCES mesas(id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS processo_marcadores (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        processo_id INTEGER NOT NULL,
        marcador_id INTEGER NOT NULL,
        UNIQUE (processo_id, marcador_id),
        FOREIGN KEY (processo_id) REFERENCES processos(id) ON DELETE CASCADE,
        FOREIGN KEY (marcador_id) REFERENCES marcadores(id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS marcadores_historico (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        usuario_id  INTEGER NOT NULL,
        setor_id    INTEGER NOT NULL,
        mesa_id     INTEGER,
        processo_id INTEGER,
        acao        TEXT NOT NULL,
        descricao   TEXT NOT NULL,
        criado_em   TEXT NOT NULL DEFAULT (datetime('now')),
        FOREIGN KEY (usuario_id) REFERENCES usuarios(id),
        FOREIGN KEY (setor_id) REFERENCES setores(id),
        FOREIGN KEY (mesa_id) REFERENCES mesas(id),
        FOREIGN KEY (processo_id) REFERENCES processos(id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS blocos_assinatura (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        mesa_id      INTEGER NOT NULL,
        nome         TEXT NOT NULL,
        descricao    TEXT NOT NULL DEFAULT '',
        gerente_id   INTEGER,
        criado_por_id INTEGER NOT NULL,
        criado_em    TEXT NOT NULL DEFAULT (datetime('now')),
        UNIQUE (mesa_id, nome COLLATE NOCASE),
        FOREIGN KEY (mesa_id) REFERENCES mesas(id),
        FOREIGN KEY (gerente_id) REFERENCES usuarios(id),
        FOREIGN KEY (criado_por_id) REFERENCES usuarios(id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS bloco_assinatura_documentos (
        id                    INTEGER PRIMARY KEY AUTOINCREMENT,
        bloco_id              INTEGER NOT NULL,
        processo_id           INTEGER NOT NULL,
        documento_editorial_id INTEGER NOT NULL,
        usuario_id            INTEGER NOT NULL,
        criado_em              TEXT NOT NULL DEFAULT (datetime('now')),
        UNIQUE (bloco_id, documento_editorial_id),
        FOREIGN KEY (bloco_id) REFERENCES blocos_assinatura(id),
        FOREIGN KEY (processo_id) REFERENCES processos(id),
        FOREIGN KEY (documento_editorial_id) REFERENCES documentos_editoriais(id),
        FOREIGN KEY (usuario_id) REFERENCES usuarios(id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS marcadores_bloco_assinatura (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        bloco_id     INTEGER NOT NULL,
        nome         TEXT NOT NULL,
        cor          TEXT NOT NULL DEFAULT '#888888',
        criado_por_id INTEGER NOT NULL,
        criado_em    TEXT NOT NULL DEFAULT (datetime('now')),
        UNIQUE (bloco_id, nome COLLATE NOCASE),
        FOREIGN KEY (bloco_id) REFERENCES blocos_assinatura(id),
        FOREIGN KEY (criado_por_id) REFERENCES usuarios(id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS bloco_assinatura_documento_marcadores (
        documento_bloco_id INTEGER NOT NULL,
        marcador_id        INTEGER NOT NULL,
        PRIMARY KEY (documento_bloco_id, marcador_id),
        FOREIGN KEY (documento_bloco_id) REFERENCES bloco_assinatura_documentos(id),
        FOREIGN KEY (marcador_id) REFERENCES marcadores_bloco_assinatura(id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS assinaturas_documentos_editoriais (
        documento_editorial_id INTEGER PRIMARY KEY,
        bloco_id               INTEGER NOT NULL,
        processo_id            INTEGER NOT NULL,
        gerente_id             INTEGER NOT NULL,
        gerente_nome           TEXT,
        assinada_em            TEXT NOT NULL,
        codigo_verificacao     TEXT,
        confirmada             INTEGER NOT NULL DEFAULT 0,
        FOREIGN KEY (documento_editorial_id) REFERENCES documentos_editoriais(id),
        FOREIGN KEY (bloco_id) REFERENCES blocos_assinatura(id),
        FOREIGN KEY (processo_id) REFERENCES processos(id),
        FOREIGN KEY (gerente_id) REFERENCES usuarios(id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS codigos_assinatura_usados (
        codigo    TEXT PRIMARY KEY,
        criado_em TEXT NOT NULL DEFAULT (datetime('now'))
    )
    """,
)


INDEXES = (
    "CREATE INDEX IF NOT EXISTS ix_acessos_exclusivos_usuario "
    "ON processos_acessos_exclusivos(usuario_id, processo_id)",
    "CREATE INDEX IF NOT EXISTS ix_processos_anexados_principal "
    "ON processos_anexados(processo_principal_id, mesa_id)",
    "CREATE INDEX IF NOT EXISTS ix_processos_relacionados_base "
    "ON processos_relacionados(processo_id, processo_rel_id)",
    "CREATE INDEX IF NOT EXISTS ix_marcadores_mesa ON marcadores(mesa_id)",
    "CREATE UNIQUE INDEX IF NOT EXISTS ux_assinaturas_codigo_verificacao "
    "ON assinaturas_documentos_editoriais(codigo_verificacao) "
    "WHERE codigo_verificacao IS NOT NULL",
    "CREATE UNIQUE INDEX IF NOT EXISTS ux_bloco_assinatura_documento_unico "
    "ON bloco_assinatura_documentos(documento_editorial_id)",
)


def criar_esquema(conn):
    """Cria tabelas, chaves estrangeiras e índices sem apagar dados existentes."""
    conn.execute("PRAGMA foreign_keys = ON")
    for statement in SCHEMA:
        conn.execute(statement)
    for statement in INDEXES:
        conn.execute(statement)
    conn.commit()


def main():
    connection = sqlite3.connect(DATABASE_PATH)
    try:
        criar_esquema(connection)
        tabelas_esperadas = {
            "schema_migrations",
            "setores",
            "mesas",
            "usuarios",
            "processos",
            "documentos",
            "documentos_editoriais",
            "historico",
            "processo_historico",
            "processo_comentarios",
            "tramitacoes",
            "processos_acessos_exclusivos",
            "processos_anexados",
            "processos_relacionados",
            "marcadores",
            "processo_marcadores",
            "marcadores_historico",
            "blocos_assinatura",
            "bloco_assinatura_documentos",
            "marcadores_bloco_assinatura",
            "bloco_assinatura_documento_marcadores",
            "assinaturas_documentos_editoriais",
            "codigos_assinatura_usados",
        }
        tabelas_existentes = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        ausentes = tabelas_esperadas - tabelas_existentes
        if ausentes:
            raise RuntimeError("Tabelas não criadas: " + ", ".join(sorted(ausentes)))

        print(f"Esquema criado/verificado: {len(tabelas_esperadas)} tabelas.")
        for tabela in sorted(tabelas_esperadas):
            print(f"  - {tabela}")
    finally:
        connection.close()


if __name__ == "__main__":
    main()
