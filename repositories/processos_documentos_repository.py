"""Acesso a anexos e documentos editoriais dos processos."""

import sqlite3

from database import create_connection, schema_ready


def _garantir_coluna_nivel_acesso(conn):
    from repositories.processos_repository import _garantir_coluna_nivel_acesso as garantir

    garantir(conn)


def _garantir_tabela_historico(conn):
    from repositories.processos_repository import _garantir_tabela_historico as garantir

    garantir(conn)


def criar_documento(processo_id, nome, caminho, tipo, tamanho, user_id):
    conn = create_connection()
    try:
        _garantir_tabela_historico(conn)
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO documentos (processo_id, nome, caminho_arquivo, tipo, tamanho_bytes, enviado_por_id) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (processo_id, nome, caminho, tipo, tamanho, user_id)
        )
        documento_id = cursor.lastrowid
        cursor.execute(
            "INSERT INTO historico (processo_id, usuario_id, acao, descricao) "
            "VALUES (?, ?, 'Documento anexado', ?)",
            (processo_id, user_id, f"Documento '{nome}' anexado.")
        )
        conn.commit()
        return documento_id
    except sqlite3.IntegrityError:
        conn.rollback()
        raise
    finally:
        conn.close()


def obter_documento(user_id, documento_id, mesa_id=None):
    conn = create_connection()
    try:
        _garantir_coluna_nivel_acesso(conn)
        _garantir_tabela_documentos_editoriais(conn)
        assinatura_existe = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'assinaturas_documentos_editoriais'"
        ).fetchone() is not None
        assinatura_sql = (
            "EXISTS(SELECT 1 FROM assinaturas_documentos_editoriais a "
            "WHERE a.documento_editorial_id = de.id AND a.confirmada = 1)"
            if assinatura_existe else "0"
        )
        return conn.execute(
            "SELECT d.id, d.nome, d.caminho_arquivo, d.tipo, d.tamanho_bytes, d.criado_em, u.nome, p.id, d.enviado_por_id, "
            "de.id, de.criado_por_id, " + assinatura_sql + " "
            "FROM documentos d JOIN processos p ON p.id = d.processo_id "
            "JOIN usuarios operador ON operador.id = ? "
            "JOIN usuarios u ON u.id = d.enviado_por_id "
            "LEFT JOIN documentos_editoriais de ON de.processo_id = d.processo_id AND (de.pdf_documento_id = d.id "
            "OR (de.pdf_documento_id IS NULL AND d.nome = de.nome || '.pdf' AND d.tipo = 'application/pdf')) "
            "LEFT JOIN mesas selecionada ON selecionada.id = ? AND selecionada.setor_id = operador.setor_id "
            "WHERE d.id = ? AND operador.ativo = 1 AND (p.nivel_acesso = 'publico' OR "
            "(p.nivel_acesso = 'restrito' AND (p.setor_criacao_id = operador.setor_id OR p.mesa_atual_id = selecionada.id)) OR "
            "(p.nivel_acesso = 'privado' AND p.mesa_atual_id = selecionada.id) OR "
            "EXISTS(SELECT 1 FROM processos_acessos_exclusivos acesso "
            "WHERE acesso.processo_id = p.id AND acesso.usuario_id = operador.id))",
            (user_id, mesa_id, documento_id)
        ).fetchone()
    finally:
        conn.close()


def atualizar_documento(documento_id, processo_id, nome, caminho, tipo, tamanho, user_id,
                        permitir_edicao_terceiros=False):
    conn = create_connection()
    try:
        _garantir_tabela_historico(conn)
        cursor = conn.cursor()
        _garantir_tabela_documentos_editoriais(conn)
        assinatura_existe = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'assinaturas_documentos_editoriais'"
        ).fetchone() is not None
        assinatura_sql = (
            "EXISTS(SELECT 1 FROM assinaturas_documentos_editoriais a "
            "WHERE a.documento_editorial_id = de.id AND a.confirmada = 1)"
            if assinatura_existe else "0"
        )
        permissao = conn.execute(
            "SELECT d.enviado_por_id, de.criado_por_id, de.id, " + assinatura_sql + " "
            "FROM documentos d LEFT JOIN documentos_editoriais de ON de.pdf_documento_id = d.id "
            "WHERE d.id = ? AND d.processo_id = ?", (documento_id, processo_id)
        ).fetchone()
        if permissao is None:
            raise LookupError("Documento não encontrado neste processo.")
        autor_id = permissao[1] if permissao[2] is not None else permissao[0]
        if (autor_id != user_id and not permitir_edicao_terceiros) or permissao[3]:
            raise PermissionError("Documento assinado ou criado por outro usuário não pode ser editado.")
        cursor.execute(
            "UPDATE documentos SET nome = ?, caminho_arquivo = ?, tipo = ?, tamanho_bytes = ? "
            "WHERE id = ? AND processo_id = ?",
            (nome, caminho, tipo, tamanho, documento_id, processo_id)
        )
        if cursor.rowcount != 1:
            raise LookupError("Documento não encontrado neste processo.")
        cursor.execute("UPDATE processos SET atualizado_em = datetime('now') WHERE id = ?", (processo_id,))
        cursor.execute(
            "INSERT INTO historico (processo_id, usuario_id, acao, descricao) VALUES (?, ?, ?, ?)",
            (processo_id, user_id, "Documento atualizado", f"Documento '{nome}' atualizado.")
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def remover_documento(user_id, documento_id, permitir_edicao_terceiros=False):
    conn = create_connection()
    try:
        _garantir_tabela_historico(conn)
        _garantir_tabela_documentos_editoriais(conn)
        _garantir_coluna_nivel_acesso(conn)
        assinatura_existe = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'assinaturas_documentos_editoriais'"
        ).fetchone() is not None
        conn.execute("BEGIN")
        documento = conn.execute(
            "SELECT d.id, d.processo_id, d.nome, d.caminho_arquivo, d.enviado_por_id, "
            "de.id, de.criado_por_id "
            "FROM documentos d JOIN processos p ON p.id = d.processo_id "
            "JOIN usuarios operador ON operador.id = ? "
            "LEFT JOIN documentos_editoriais de ON de.processo_id = d.processo_id AND (de.pdf_documento_id = d.id "
            "OR (de.pdf_documento_id IS NULL AND d.nome = de.nome || '.pdf' AND d.tipo = 'application/pdf')) "
            "WHERE d.id = ? AND operador.ativo = 1 AND (p.setor_responsavel_id = operador.setor_id OR "
            "EXISTS(SELECT 1 FROM processos_acessos_exclusivos acesso "
            "WHERE acesso.processo_id = p.id AND acesso.usuario_id = operador.id)) "
            "ORDER BY de.id DESC LIMIT 1",
            (user_id, documento_id)
        ).fetchone()
        if documento is None:
            raise LookupError("Documento não encontrado no seu setor.")
        editorial_id = documento[5]
        if editorial_id is not None:
            autor_id = documento[6]
            assinatura = conn.execute(
                "SELECT 1 FROM assinaturas_documentos_editoriais WHERE documento_editorial_id = ? LIMIT 1",
                (editorial_id,)
            ).fetchone() if assinatura_existe else None
            if autor_id != user_id or assinatura:
                raise PermissionError("Este documento não pode ser removido por este usuário.")
            block_rows = conn.execute(
                "SELECT bd.id, bd.bloco_id, b.nome FROM bloco_assinatura_documentos bd "
                "JOIN blocos_assinatura b ON b.id = bd.bloco_id WHERE bd.documento_editorial_id = ?",
                (editorial_id,)
            ).fetchall() if conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'bloco_assinatura_documentos'"
            ).fetchone() else []
            for block_row in block_rows:
                if conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'bloco_assinatura_documento_marcadores'"
                ).fetchone():
                    conn.execute("DELETE FROM bloco_assinatura_documento_marcadores WHERE documento_bloco_id = ?", (block_row[0],))
                conn.execute("DELETE FROM bloco_assinatura_documentos WHERE id = ?", (block_row[0],))
                conn.execute(
                    "INSERT INTO processo_historico (processo_id, usuario_id, acao, descricao) "
                    "VALUES (?, ?, ?, ?)",
                    (documento[1], user_id, "Documento retirado do bloco",
                     f'O documento "{documento[2]}" foi retirado do bloco "{block_row[2]}" por exclusão do arquivo.')
                )
            conn.execute("DELETE FROM documentos_editoriais WHERE id = ?", (editorial_id,))
        elif documento[4] != user_id and not permitir_edicao_terceiros:
            raise PermissionError("Só é possível remover documentos criados por você.")
        conn.execute("DELETE FROM documentos WHERE id = ?", (documento_id,))
        conn.execute(
            "INSERT INTO historico (processo_id, usuario_id, acao, descricao) VALUES (?, ?, ?, ?)",
            (documento[1], user_id, "Documento removido", f'O documento "{documento[2]}" foi removido.')
        )
        conn.commit()
        return documento[1], documento[3], documento[2]
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _garantir_tabela_documentos_editoriais(conn):
    if schema_ready():
        return
    conn.execute(
        "CREATE TABLE IF NOT EXISTS documentos_editoriais ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, processo_id INTEGER NOT NULL, "
        "nome TEXT NOT NULL, conteudo_html TEXT NOT NULL, margem_horizontal REAL NOT NULL DEFAULT 0.0529166667, "
        "margem_vertical REAL NOT NULL DEFAULT 0.0529166667, tipo_documento TEXT NOT NULL DEFAULT 'Arquivo', "
        "criado_por_id INTEGER NOT NULL, "
        "atualizado_por_id INTEGER NOT NULL, criado_em TEXT NOT NULL DEFAULT (datetime('now')), "
        "atualizado_em TEXT NOT NULL DEFAULT (datetime('now')), "
        "FOREIGN KEY (processo_id) REFERENCES processos(id), "
        "FOREIGN KEY (criado_por_id) REFERENCES usuarios(id), "
        "FOREIGN KEY (atualizado_por_id) REFERENCES usuarios(id))"
    )
    colunas = {coluna[1] for coluna in conn.execute("PRAGMA table_info(documentos_editoriais)").fetchall()}
    if "pdf_documento_id" not in colunas:
        conn.execute("ALTER TABLE documentos_editoriais ADD COLUMN pdf_documento_id INTEGER REFERENCES documentos(id)")
    if "margem_horizontal" not in colunas:
        conn.execute("ALTER TABLE documentos_editoriais ADD COLUMN margem_horizontal REAL NOT NULL DEFAULT 0.0529166667")
    if "margem_vertical" not in colunas:
        conn.execute("ALTER TABLE documentos_editoriais ADD COLUMN margem_vertical REAL NOT NULL DEFAULT 0.0529166667")
    if "tipo_documento" not in colunas:
        conn.execute("ALTER TABLE documentos_editoriais ADD COLUMN tipo_documento TEXT NOT NULL DEFAULT 'Arquivo'")
        conn.execute(
            "UPDATE documentos_editoriais SET tipo_documento = CASE "
            "WHEN nome = 'Despacho' THEN 'Despacho' "
            "WHEN nome = 'Termo de encerramento' THEN 'Termo de encerramento' "
            "ELSE 'Arquivo' END"
        )
    conn.commit()


def listar_documentos_editoriais(processo_id):
    conn = create_connection()
    try:
        _garantir_tabela_documentos_editoriais(conn)
        return conn.execute(
            "SELECT d.id, d.nome, d.criado_em, d.atualizado_em, COALESCE(d.pdf_documento_id, "
            "(SELECT doc.id FROM documentos doc WHERE doc.processo_id = d.processo_id "
            "AND doc.nome = d.nome || '.pdf' AND doc.tipo = 'application/pdf' "
            "ORDER BY doc.id DESC LIMIT 1)) "
            "FROM documentos_editoriais d "
            "WHERE d.processo_id = ? ORDER BY d.atualizado_em DESC, d.id DESC", (processo_id,)
        ).fetchall()
    finally:
        conn.close()


def obter_documento_editorial(user_id, documento_id, mesa_id=None):
    conn = create_connection()
    try:
        _garantir_coluna_nivel_acesso(conn)
        _garantir_tabela_documentos_editoriais(conn)
        assinaturas_existentes = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'assinaturas_documentos_editoriais'"
        ).fetchone() is not None
        assinatura_sql = (
            "EXISTS(SELECT 1 FROM assinaturas_documentos_editoriais a "
            "WHERE a.documento_editorial_id = d.id AND a.confirmada = 1)"
            if assinaturas_existentes else "0"
        )
        return conn.execute(
            "SELECT d.id, d.processo_id, d.nome, d.conteudo_html, "
            "d.margem_horizontal, d.margem_vertical, d.tipo_documento, d.criado_por_id, "
            + assinatura_sql + " "
            "FROM documentos_editoriais d JOIN processos p ON p.id = d.processo_id "
            "JOIN usuarios u ON u.id = ? "
            "LEFT JOIN mesas selecionada ON selecionada.id = ? AND selecionada.setor_id = u.setor_id "
            "WHERE d.id = ? AND u.ativo = 1 AND (p.nivel_acesso = 'publico' OR "
            "(p.nivel_acesso = 'restrito' AND (p.setor_criacao_id = u.setor_id OR p.mesa_atual_id = selecionada.id)) OR "
            "(p.nivel_acesso = 'privado' AND p.mesa_atual_id = selecionada.id) OR "
            "EXISTS(SELECT 1 FROM processos_acessos_exclusivos acesso "
            "WHERE acesso.processo_id = p.id AND acesso.usuario_id = u.id))",
            (user_id, mesa_id, documento_id)
        ).fetchone()
    finally:
        conn.close()


def permissao_edicao_documento_editorial(user_id, documento_id, mesa_id=None):
    documento = obter_documento_editorial(user_id, documento_id, mesa_id)
    if documento is None:
        return None
    return documento[7] == user_id and not bool(documento[8])


def salvar_documento_editorial(user_id, processo_id, documento_id, nome, conteudo_html,
                               margem_horizontal, margem_vertical, tipo_documento,
                               caminho_pdf, tamanho_pdf, registrar_historico=True,
                               permitir_edicao_terceiros=False):
    conn = create_connection()
    try:
        _garantir_tabela_historico(conn)
        _garantir_tabela_documentos_editoriais(conn)
        cursor = conn.cursor()
        caminho_row = None
        if documento_id is None:
            cursor.execute(
                "INSERT INTO documentos_editoriais "
                "(processo_id, nome, conteudo_html, margem_horizontal, margem_vertical, tipo_documento, "
                "criado_por_id, atualizado_por_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (processo_id, nome, conteudo_html, margem_horizontal, margem_vertical, tipo_documento, user_id, user_id)
            )
            documento_id = cursor.lastrowid
            acao = "Documento digital criado"
            pdf_documento_id = None
        else:
            existente = cursor.execute(
                "SELECT pdf_documento_id, nome, criado_por_id FROM documentos_editoriais "
                "WHERE id = ? AND processo_id = ?", (documento_id, processo_id)
            ).fetchone()
            if existente is None:
                raise LookupError("Documento digital não encontrado neste processo.")
            pdf_documento_id, nome_anterior, criado_por_id = existente
            if registrar_historico:
                assinatura_existe = conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'assinaturas_documentos_editoriais'"
                ).fetchone() is not None
                assinado = conn.execute(
                    "SELECT 1 FROM assinaturas_documentos_editoriais "
                    "WHERE documento_editorial_id = ? AND confirmada = 1 LIMIT 1", (documento_id,)
                ).fetchone() if assinatura_existe else None
                if (criado_por_id != user_id and not permitir_edicao_terceiros) or assinado:
                    raise PermissionError("Documento assinado ou criado por outro usuário não pode ser editado.")
            if pdf_documento_id is None:
                pdf_anterior = cursor.execute(
                    "SELECT id FROM documentos WHERE processo_id = ? AND nome = ? "
                    "AND tipo = 'application/pdf' ORDER BY id DESC LIMIT 1",
                    (processo_id, f"{nome_anterior}.pdf")
                ).fetchone()
                if pdf_anterior:
                    pdf_documento_id = pdf_anterior[0]
            cursor.execute(
                "UPDATE documentos_editoriais SET nome = ?, conteudo_html = ?, "
                "margem_horizontal = ?, margem_vertical = ?, tipo_documento = ?, "
                "atualizado_por_id = ?, atualizado_em = datetime('now'), pdf_documento_id = ? "
                "WHERE id = ? AND processo_id = ?",
                (nome, conteudo_html, margem_horizontal, margem_vertical, tipo_documento,
                 user_id, pdf_documento_id, documento_id, processo_id)
            )
            if cursor.rowcount != 1:
                raise LookupError("Documento digital não encontrado neste processo.")
            acao = "Documento digital atualizado"
        cursor.execute("UPDATE processos SET atualizado_em = datetime('now') WHERE id = ?", (processo_id,))
        caminho_antigo = None
        if pdf_documento_id is not None:
            caminho_row = cursor.execute(
                "SELECT caminho_arquivo FROM documentos WHERE id = ? AND processo_id = ?",
                (pdf_documento_id, processo_id)
            ).fetchone()
            if caminho_row:
                caminho_antigo = caminho_row[0]
                cursor.execute(
                    "UPDATE documentos SET nome = ?, caminho_arquivo = ?, tipo = 'application/pdf', "
                    "tamanho_bytes = ?, enviado_por_id = ?, criado_em = datetime('now') WHERE id = ?",
                    (f"{nome}.pdf", caminho_pdf, tamanho_pdf, user_id, pdf_documento_id)
                )
        if not caminho_row:
            cursor.execute(
                "INSERT INTO documentos (processo_id, nome, caminho_arquivo, tipo, tamanho_bytes, enviado_por_id) "
                "VALUES (?, ?, ?, 'application/pdf', ?, ?)",
                (processo_id, f"{nome}.pdf", caminho_pdf, tamanho_pdf, user_id)
            )
            pdf_documento_id = cursor.lastrowid
            cursor.execute(
                "UPDATE documentos_editoriais SET pdf_documento_id = ? WHERE id = ?",
                (pdf_documento_id, documento_id)
            )
        if registrar_historico:
            cursor.execute(
                "INSERT INTO historico (processo_id, usuario_id, acao, descricao) VALUES (?, ?, ?, ?)",
                (processo_id, user_id, acao, f"PDF do documento editorial '{nome}' gerado.")
            )
        conn.commit()
        return documento_id, pdf_documento_id, caminho_antigo
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
