from database import create_connection
from config import TIPO_GERENTE


def _garantir_tabelas(conn):
    conn.execute(
        "CREATE TABLE IF NOT EXISTS blocos_assinatura ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, mesa_id INTEGER NOT NULL, "
        "nome TEXT NOT NULL, descricao TEXT NOT NULL DEFAULT '', gerente_id INTEGER, "
        "criado_por_id INTEGER NOT NULL, criado_em TEXT NOT NULL DEFAULT (datetime('now')), "
        "UNIQUE(mesa_id, nome COLLATE NOCASE), "
        "FOREIGN KEY(mesa_id) REFERENCES mesas(id), "
        "FOREIGN KEY(gerente_id) REFERENCES usuarios(id), "
        "FOREIGN KEY(criado_por_id) REFERENCES usuarios(id))"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS bloco_assinatura_documentos ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, bloco_id INTEGER NOT NULL, processo_id INTEGER NOT NULL, "
        "documento_editorial_id INTEGER NOT NULL, usuario_id INTEGER NOT NULL, "
        "criado_em TEXT NOT NULL DEFAULT (datetime('now')), "
        "UNIQUE(bloco_id, documento_editorial_id), "
        "FOREIGN KEY(bloco_id) REFERENCES blocos_assinatura(id), "
        "FOREIGN KEY(processo_id) REFERENCES processos(id), "
        "FOREIGN KEY(documento_editorial_id) REFERENCES documentos_editoriais(id), "
        "FOREIGN KEY(usuario_id) REFERENCES usuarios(id))"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS marcadores_bloco_assinatura ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, bloco_id INTEGER NOT NULL, nome TEXT NOT NULL, "
        "cor TEXT NOT NULL DEFAULT '#888888', criado_por_id INTEGER NOT NULL, "
        "criado_em TEXT NOT NULL DEFAULT (datetime('now')), UNIQUE(bloco_id, nome COLLATE NOCASE), "
        "FOREIGN KEY(bloco_id) REFERENCES blocos_assinatura(id), "
        "FOREIGN KEY(criado_por_id) REFERENCES usuarios(id))"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS bloco_assinatura_documento_marcadores ("
        "documento_bloco_id INTEGER NOT NULL, marcador_id INTEGER NOT NULL, "
        "PRIMARY KEY(documento_bloco_id, marcador_id), "
        "FOREIGN KEY(documento_bloco_id) REFERENCES bloco_assinatura_documentos(id), "
        "FOREIGN KEY(marcador_id) REFERENCES marcadores_bloco_assinatura(id))"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS assinaturas_documentos_editoriais ("
        "documento_editorial_id INTEGER PRIMARY KEY, bloco_id INTEGER NOT NULL, "
        "processo_id INTEGER NOT NULL, gerente_id INTEGER NOT NULL, "
        "gerente_nome TEXT, assinada_em TEXT NOT NULL, codigo_verificacao TEXT, "
        "confirmada INTEGER NOT NULL DEFAULT 0, "
        "FOREIGN KEY(documento_editorial_id) REFERENCES documentos_editoriais(id), "
        "FOREIGN KEY(bloco_id) REFERENCES blocos_assinatura(id), "
        "FOREIGN KEY(processo_id) REFERENCES processos(id), "
        "FOREIGN KEY(gerente_id) REFERENCES usuarios(id))"
    )
    assinatura_columns = {column[1] for column in conn.execute(
        "PRAGMA table_info(assinaturas_documentos_editoriais)"
    ).fetchall()}
    if "gerente_nome" not in assinatura_columns:
        conn.execute("ALTER TABLE assinaturas_documentos_editoriais ADD COLUMN gerente_nome TEXT")
    if "codigo_verificacao" not in assinatura_columns:
        conn.execute("ALTER TABLE assinaturas_documentos_editoriais ADD COLUMN codigo_verificacao TEXT")
    if "confirmada" not in assinatura_columns:
        conn.execute(
            "ALTER TABLE assinaturas_documentos_editoriais "
            "ADD COLUMN confirmada INTEGER NOT NULL DEFAULT 1"
        )
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS ux_assinaturas_codigo_verificacao "
        "ON assinaturas_documentos_editoriais(codigo_verificacao) WHERE codigo_verificacao IS NOT NULL"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS codigos_assinatura_usados ("
        "codigo TEXT PRIMARY KEY, criado_em TEXT NOT NULL DEFAULT (datetime('now')))"
    )
    conn.execute(
        "INSERT OR IGNORE INTO codigos_assinatura_usados(codigo) "
        "SELECT codigo_verificacao FROM assinaturas_documentos_editoriais "
        "WHERE codigo_verificacao IS NOT NULL"
    )
    conn.execute(
        "DELETE FROM bloco_assinatura_documento_marcadores "
        "WHERE documento_bloco_id IN ("
        "SELECT id FROM bloco_assinatura_documentos WHERE id NOT IN ("
        "SELECT MIN(id) FROM bloco_assinatura_documentos GROUP BY documento_editorial_id))"
    )
    conn.execute(
        "DELETE FROM bloco_assinatura_documentos WHERE id NOT IN ("
        "SELECT MIN(id) FROM bloco_assinatura_documentos GROUP BY documento_editorial_id)"
    )
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS ux_bloco_assinatura_documento_unico "
        "ON bloco_assinatura_documentos(documento_editorial_id)"
    )


def _bloco_na_mesa(conn, block_id, mesa_id):
    return conn.execute(
        "SELECT id, nome, descricao, mesa_id FROM blocos_assinatura "
        "WHERE id = ? AND mesa_id = ?", (block_id, mesa_id)
    ).fetchone()


def listar_blocos_assinatura(mesa_id):
    conn = create_connection()
    try:
        _garantir_tabelas(conn)
        rows = conn.execute(
            "SELECT b.id, b.nome, b.descricao, b.criado_em, "
            "COALESCE(gerente.id, (SELECT g.id FROM usuarios g JOIN mesas gm ON gm.setor_id = g.setor_id "
            "WHERE gm.id = b.mesa_id AND g.nivel_acesso = ? AND g.ativo = 1 ORDER BY g.id LIMIT 1)), "
            "COALESCE(gerente.nome, (SELECT g.nome FROM usuarios g JOIN mesas gm ON gm.setor_id = g.setor_id "
            "WHERE gm.id = b.mesa_id AND g.nivel_acesso = ? AND g.ativo = 1 ORDER BY g.id LIMIT 1)), "
            "COALESCE(gerente.cargo, (SELECT g.cargo FROM usuarios g JOIN mesas gm ON gm.setor_id = g.setor_id "
            "WHERE gm.id = b.mesa_id AND g.nivel_acesso = ? AND g.ativo = 1 ORDER BY g.id LIMIT 1)), "
            "(SELECT COUNT(*) FROM bloco_assinatura_documentos bd WHERE bd.bloco_id = b.id) "
            "FROM blocos_assinatura b LEFT JOIN usuarios gerente "
            "ON gerente.id = b.gerente_id AND gerente.ativo = 1 "
            "WHERE b.mesa_id = ? ORDER BY b.id",
            (TIPO_GERENTE, TIPO_GERENTE, TIPO_GERENTE, mesa_id)
        ).fetchall()
        conn.commit()
        return [{"id": r[0], "nome": r[1], "descricao": r[2], "criado_em": r[3],
                 "gerente_id": r[4], "gerente_nome": r[5], "gerente_cargo": r[6],
                 "total_documentos": r[7]} for r in rows]
    finally:
        conn.close()


def criar_bloco_assinatura(user_id, mesa_id, nome, descricao):
    conn = create_connection()
    try:
        _garantir_tabelas(conn)
        gerente = conn.execute(
            "SELECT u.id FROM usuarios u JOIN mesas m ON m.setor_id = u.setor_id "
            "WHERE m.id = ? AND u.nivel_acesso = ? AND u.ativo = 1 ORDER BY u.id LIMIT 1",
            (mesa_id, TIPO_GERENTE)
        ).fetchone()
        cursor = conn.execute(
            "INSERT INTO blocos_assinatura (mesa_id, nome, descricao, gerente_id, criado_por_id) "
            "VALUES (?, ?, ?, ?, ?)",
            (mesa_id, nome, descricao, gerente[0] if gerente else None, user_id)
        )
        conn.commit()
        return cursor.lastrowid
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def obter_bloco_assinatura(mesa_id, block_id):
    conn = create_connection()
    try:
        _garantir_tabelas(conn)
        row = conn.execute(
            "SELECT b.id, b.nome, b.descricao, "
            "COALESCE(gerente.id, (SELECT g.id FROM usuarios g JOIN mesas gm ON gm.setor_id = g.setor_id "
            "WHERE gm.id = b.mesa_id AND g.nivel_acesso = ? AND g.ativo = 1 ORDER BY g.id LIMIT 1)), "
            "COALESCE(gerente.nome, (SELECT g.nome FROM usuarios g JOIN mesas gm ON gm.setor_id = g.setor_id "
            "WHERE gm.id = b.mesa_id AND g.nivel_acesso = ? AND g.ativo = 1 ORDER BY g.id LIMIT 1)), "
            "COALESCE(gerente.cargo, (SELECT g.cargo FROM usuarios g JOIN mesas gm ON gm.setor_id = g.setor_id "
            "WHERE gm.id = b.mesa_id AND g.nivel_acesso = ? AND g.ativo = 1 ORDER BY g.id LIMIT 1)) "
            "FROM blocos_assinatura b LEFT JOIN usuarios gerente "
            "ON gerente.id = b.gerente_id AND gerente.ativo = 1 "
            "WHERE b.id = ? AND b.mesa_id = ?",
            (TIPO_GERENTE, TIPO_GERENTE, TIPO_GERENTE, block_id, mesa_id)
        ).fetchone()
        conn.commit()
        if row is None:
            return None
        return {"id": row[0], "nome": row[1], "descricao": row[2],
                "gerente_id": row[3], "gerente_nome": row[4], "gerente_cargo": row[5]}
    finally:
        conn.close()


def listar_documentos_bloco(mesa_id, block_id):
    conn = create_connection()
    try:
        _garantir_tabelas(conn)
        if _bloco_na_mesa(conn, block_id, mesa_id) is None:
            return None
        rows = conn.execute(
            "SELECT bd.id, p.numero, d.nome, d.tipo_documento, bd.criado_em, u.nome, p.situacao, a.assinada_em, "
            "p.id, COALESCE(d.pdf_documento_id, (SELECT doc.id FROM documentos doc "
            "WHERE doc.processo_id = d.processo_id AND doc.nome = d.nome || '.pdf' "
            "AND doc.tipo = 'application/pdf' ORDER BY doc.id DESC LIMIT 1)) "
            "FROM bloco_assinatura_documentos bd "
            "JOIN blocos_assinatura b ON b.id = bd.bloco_id "
            "JOIN processos p ON p.id = bd.processo_id "
            "JOIN documentos_editoriais d ON d.id = bd.documento_editorial_id "
            "JOIN usuarios u ON u.id = bd.usuario_id "
            "LEFT JOIN assinaturas_documentos_editoriais a ON a.documento_editorial_id = d.id AND a.confirmada = 1 "
            "WHERE b.id = ? AND b.mesa_id = ? ORDER BY bd.id",
            (block_id, mesa_id)
        ).fetchall()
        documents = []
        for row in rows:
            markers = conn.execute(
                "SELECT m.id, m.nome, m.cor FROM bloco_assinatura_documento_marcadores bm "
                "JOIN marcadores_bloco_assinatura m ON m.id = bm.marcador_id "
                "WHERE bm.documento_bloco_id = ? ORDER BY m.nome COLLATE NOCASE", (row[0],)
            ).fetchall()
            documents.append({"id": row[0], "processo": row[1], "documento": row[2],
                              "tipo_documento": row[3], "data_inclusao": row[4],
                              "incluido_por": row[5], "situacao": row[6], "assinada_em": row[7],
                              "processo_id": row[8], "pdf_documento_id": row[9],
                              "marcadores": [{"id": m[0], "nome": m[1], "cor": m[2]} for m in markers]})
        conn.commit()
        return documents
    finally:
        conn.close()


def listar_documentos_para_bloco(mesa_id, processo_id):
    conn = create_connection()
    try:
        _garantir_tabelas(conn)
        rows = conn.execute(
            "SELECT d.id, d.nome, d.tipo_documento, bd.bloco_id, b.nome, a.assinada_em, bd.id "
            "FROM documentos_editoriais d JOIN processos p ON p.id = d.processo_id "
            "LEFT JOIN bloco_assinatura_documentos bd ON bd.documento_editorial_id = d.id "
            "LEFT JOIN blocos_assinatura b ON b.id = bd.bloco_id "
            "LEFT JOIN assinaturas_documentos_editoriais a ON a.documento_editorial_id = d.id AND a.confirmada = 1 "
            "WHERE d.processo_id = ? AND p.mesa_atual_id = ? "
            "AND d.tipo_documento IN ('Despacho', 'Termo de encerramento') "
            "ORDER BY d.id DESC", (processo_id, mesa_id)
        ).fetchall()
        conn.commit()
        return [{"id": row[0], "nome": row[1], "tipo_documento": row[2],
                 "bloco_id": row[3], "bloco_nome": row[4], "assinada_em": row[5],
                 "block_document_id": row[6]} for row in rows]
    finally:
        conn.close()


def adicionar_documentos_ao_bloco(user_id, mesa_id, block_id, editorial_document_ids, processo_id=None):
    conn = create_connection()
    try:
        _garantir_tabelas(conn)
        conn.execute("BEGIN IMMEDIATE")
        block = _bloco_na_mesa(conn, block_id, mesa_id)
        if block is None:
            return None
        document_ids = list(dict.fromkeys(editorial_document_ids))
        if not document_ids:
            return False
        documents = []
        for editorial_document_id in document_ids:
            document = conn.execute(
                "SELECT d.processo_id, d.tipo_documento, d.nome, p.situacao FROM documentos_editoriais d "
                "JOIN processos p ON p.id = d.processo_id "
                "WHERE d.id = ? AND p.mesa_atual_id = ? AND (? IS NULL OR p.id = ?)",
                (editorial_document_id, mesa_id, processo_id, processo_id)
            ).fetchone()
            if document is None or document[1] not in ("Despacho", "Termo de encerramento"):
                return False
            if document[3] == "Concluído":
                return {"concluido": document[0]}
            if conn.execute(
                "SELECT 1 FROM assinaturas_documentos_editoriais WHERE documento_editorial_id = ?",
                (editorial_document_id,)
            ).fetchone():
                return {"assinada": editorial_document_id}
            assigned = conn.execute(
                "SELECT b.id, b.nome FROM bloco_assinatura_documentos bd "
                "JOIN blocos_assinatura b ON b.id = bd.bloco_id "
                "WHERE bd.documento_editorial_id = ?", (editorial_document_id,)
            ).fetchone()
            if assigned:
                return {"indisponivel": editorial_document_id, "bloco_nome": assigned[1]}
            documents.append((editorial_document_id, document[0], document[1], document[2]))
        conn.executemany(
            "INSERT INTO bloco_assinatura_documentos "
            "(bloco_id, processo_id, documento_editorial_id, usuario_id) VALUES (?, ?, ?, ?)",
            [(block_id, process_id, editorial_document_id, user_id)
             for editorial_document_id, process_id, _, _ in documents]
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS processo_historico ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, processo_id INTEGER NOT NULL, "
            "usuario_id INTEGER NOT NULL, acao TEXT NOT NULL, descricao TEXT, "
            "criado_em TEXT NOT NULL DEFAULT (datetime('now')), "
            "FOREIGN KEY(processo_id) REFERENCES processos(id), "
            "FOREIGN KEY(usuario_id) REFERENCES usuarios(id))"
        )
        process_ids = list(dict.fromkeys(process_id for _, process_id, _, _ in documents))
        operator = conn.execute("SELECT nome FROM usuarios WHERE id = ?", (user_id,)).fetchone()
        operator_name = operator[0] if operator else "Usuário"
        for _, process_id, document_type, document_name in documents:
            conn.execute(
                "INSERT INTO processo_historico (processo_id, usuario_id, acao, descricao) VALUES (?, ?, ?, ?)",
                (process_id, user_id, "Documento enviado ao bloco",
                 f'O documento "{document_name}" foi enviado ao bloco "{block[1]}" por {operator_name}.')
            )
        for process_id in process_ids:
            previous_status = conn.execute(
                "SELECT p.situacao, u.nome FROM processos p JOIN usuarios u ON u.id = ? WHERE p.id = ?",
                (user_id, process_id)
            ).fetchone()
            if previous_status and previous_status[0] != "Aguardando assinatura":
                conn.execute(
                    "UPDATE processos SET situacao = 'Aguardando assinatura', atualizado_em = datetime('now') WHERE id = ?",
                    (process_id,)
                )
                conn.execute(
                    "INSERT INTO processo_historico (processo_id, usuario_id, acao, descricao) VALUES (?, ?, ?, ?)",
                    (process_id, user_id, "Situação atualizada",
                     f"Status alterado de '{previous_status[0]}' para 'Aguardando assinatura' por {previous_status[1]} ao incluir documento no bloco.")
                )
        conn.commit()
        return len(document_ids)
    except Exception as exc:
        conn.rollback()
        if "UNIQUE constraint failed" in str(exc):
            return "duplicado"
        raise
    finally:
        conn.close()


def adicionar_documento_ao_bloco(user_id, mesa_id, block_id, editorial_document_id):
    return adicionar_documentos_ao_bloco(user_id, mesa_id, block_id, [editorial_document_id])


def dados_documento_para_assinar(mesa_id, block_id, block_document_id):
    conn = create_connection()
    try:
        _garantir_tabelas(conn)
        row = conn.execute(
            "SELECT bd.processo_id, bd.documento_editorial_id, d.nome, d.tipo_documento, "
            "a.assinada_em, a.confirmada, a.codigo_verificacao, a.gerente_nome, p.situacao "
            "FROM bloco_assinatura_documentos bd "
            "JOIN processos p ON p.id = bd.processo_id "
            "JOIN blocos_assinatura b ON b.id = bd.bloco_id "
            "JOIN documentos_editoriais d ON d.id = bd.documento_editorial_id "
            "LEFT JOIN assinaturas_documentos_editoriais a ON a.documento_editorial_id = d.id "
            "WHERE bd.id = ? AND b.id = ? AND b.mesa_id = ?",
            (block_document_id, block_id, mesa_id)
        ).fetchone()
        conn.commit()
        if row is None:
            return None
        return {"processo_id": row[0], "documento_editorial_id": row[1], "nome": row[2],
                "tipo_documento": row[3], "assinada_em": row[4], "confirmada": row[5],
                "codigo_verificacao": row[6], "gerente_nome": row[7], "situacao": row[8]}
    finally:
        conn.close()


def reservar_assinatura_documento(mesa_id, block_id, block_document_id, user_id,
                                  gerente_nome, assinada_em, codigo):
    conn = create_connection()
    try:
        _garantir_tabelas(conn)
        conn.execute("BEGIN IMMEDIATE")
        entry = conn.execute(
            "SELECT bd.processo_id, bd.documento_editorial_id, p.situacao FROM bloco_assinatura_documentos bd "
            "JOIN processos p ON p.id = bd.processo_id "
            "JOIN blocos_assinatura b ON b.id = bd.bloco_id "
            "WHERE bd.id = ? AND b.id = ? AND b.mesa_id = ?",
            (block_document_id, block_id, mesa_id)
        ).fetchone()
        if entry is None:
            return None
        if entry[2] == "Concluído":
            conn.rollback()
            return "concluido"
        if conn.execute(
            "SELECT 1 FROM assinaturas_documentos_editoriais WHERE documento_editorial_id = ?",
            (entry[1],)
        ).fetchone():
            return "assinado"
        conn.execute(
            "INSERT INTO codigos_assinatura_usados(codigo) VALUES (?)", (codigo,)
        )
        conn.execute(
            "INSERT INTO assinaturas_documentos_editoriais "
            "(documento_editorial_id, bloco_id, processo_id, gerente_id, gerente_nome, "
            "assinada_em, codigo_verificacao, confirmada) VALUES (?, ?, ?, ?, ?, ?, ?, 0)",
            (entry[1], block_id, entry[0], user_id, gerente_nome, assinada_em, codigo)
        )
        conn.commit()
        return {"processo_id": entry[0], "documento_editorial_id": entry[1]}
    except Exception as exc:
        conn.rollback()
        if "codigos_assinatura_usados.codigo" in str(exc) or "UNIQUE constraint failed: codigos_assinatura_usados.codigo" in str(exc):
            return "codigo_duplicado"
        if "assinaturas_documentos_editoriais.documento_editorial_id" in str(exc):
            return "assinado"
        raise
    finally:
        conn.close()


def cancelar_reserva_assinatura(documento_editorial_id, codigo):
    conn = create_connection()
    try:
        _garantir_tabelas(conn)
        conn.execute(
            "DELETE FROM assinaturas_documentos_editoriais "
            "WHERE documento_editorial_id = ? AND codigo_verificacao = ? AND confirmada = 0",
            (documento_editorial_id, codigo)
        )
        conn.commit()
    finally:
        conn.close()


def finalizar_assinatura_documento(documento_editorial_id, codigo):
    conn = create_connection()
    try:
        _garantir_tabelas(conn)
        conn.execute("BEGIN IMMEDIATE")
        signature = conn.execute(
            "SELECT a.processo_id, a.gerente_id, a.gerente_nome, a.bloco_id, d.nome, b.nome, p.situacao "
            "FROM assinaturas_documentos_editoriais a "
            "JOIN documentos_editoriais d ON d.id = a.documento_editorial_id "
            "JOIN blocos_assinatura b ON b.id = a.bloco_id "
            "JOIN processos p ON p.id = a.processo_id "
            "WHERE a.documento_editorial_id = ? AND a.codigo_verificacao = ? AND a.confirmada = 0",
            (documento_editorial_id, codigo)
        ).fetchone()
        if signature is None:
            return False
        if signature[6] == "Concluído":
            conn.rollback()
            return False
        conn.execute(
            "UPDATE assinaturas_documentos_editoriais SET confirmada = 1 "
            "WHERE documento_editorial_id = ? AND codigo_verificacao = ?",
            (documento_editorial_id, codigo)
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS processo_historico ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, processo_id INTEGER NOT NULL, "
            "usuario_id INTEGER NOT NULL, acao TEXT NOT NULL, descricao TEXT, "
            "criado_em TEXT NOT NULL DEFAULT (datetime('now')), "
            "FOREIGN KEY(processo_id) REFERENCES processos(id), "
            "FOREIGN KEY(usuario_id) REFERENCES usuarios(id))"
        )
        documentos_no_bloco = conn.execute(
            "SELECT id FROM bloco_assinatura_documentos "
            "WHERE bloco_id = ? AND documento_editorial_id = ?",
            (signature[3], documento_editorial_id)
        ).fetchall()
        conn.executemany(
            "DELETE FROM bloco_assinatura_documento_marcadores WHERE documento_bloco_id = ?",
            [(row[0],) for row in documentos_no_bloco]
        )
        conn.execute(
            "DELETE FROM bloco_assinatura_documentos "
            "WHERE bloco_id = ? AND documento_editorial_id = ?",
            (signature[3], documento_editorial_id)
        )
        conn.execute(
            "INSERT INTO processo_historico (processo_id, usuario_id, acao, descricao) "
            "VALUES (?, ?, 'Documento assinado', ?) ",
            (signature[0], signature[1],
             f'Documento "{signature[4]}" assinado eletronicamente por {signature[2]} e removido do bloco "{signature[5]}".')
        )
        pendentes = conn.execute(
            "SELECT COUNT(*) FROM bloco_assinatura_documentos bd "
            "LEFT JOIN assinaturas_documentos_editoriais a ON a.documento_editorial_id = bd.documento_editorial_id "
            "AND a.confirmada = 1 WHERE bd.processo_id = ? AND a.documento_editorial_id IS NULL", (signature[0],)
        ).fetchone()[0]
        novo_status = "Assinado" if pendentes == 0 else "Aguardando assinatura"
        atual = conn.execute(
            "SELECT p.situacao, u.nome FROM processos p JOIN usuarios u ON u.id = ? WHERE p.id = ?",
            (signature[1], signature[0])
        ).fetchone()
        if atual and atual[0] != novo_status:
            conn.execute(
                "UPDATE processos SET situacao = ?, atualizado_em = datetime('now') WHERE id = ?",
                (novo_status, signature[0])
            )
            conn.execute(
                "INSERT INTO processo_historico (processo_id, usuario_id, acao, descricao) VALUES (?, ?, ?, ?)",
                (signature[0], signature[1], "Situação atualizada",
                 f"Status alterado de '{atual[0]}' para '{novo_status}' após assinatura eletrônica por {signature[2]}.")
            )
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def verificar_codigo_assinatura(codigo):
    conn = create_connection()
    try:
        _garantir_tabelas(conn)
        row = conn.execute(
            "SELECT a.gerente_nome, a.assinada_em, d.tipo_documento, b.nome, p.numero "
            "FROM assinaturas_documentos_editoriais a "
            "JOIN documentos_editoriais d ON d.id = a.documento_editorial_id "
            "JOIN blocos_assinatura b ON b.id = a.bloco_id "
            "JOIN processos p ON p.id = a.processo_id "
            "WHERE a.codigo_verificacao = ? AND a.confirmada = 1",
            (codigo,)
        ).fetchone()
        conn.commit()
        if row is None:
            return None
        return {"nome": row[0], "assinada_em": row[1], "tipo_documento": row[2],
                "bloco": row[3], "processo": row[4]}
    finally:
        conn.close()


def remover_documento_do_bloco(user_id, mesa_id, block_id, block_document_id, processo_id=None):
    conn = create_connection()
    try:
        _garantir_tabelas(conn)
        conn.execute("BEGIN IMMEDIATE")
        block = _bloco_na_mesa(conn, block_id, mesa_id)
        if block is None:
            return None
        entry = conn.execute(
            "SELECT bd.id, bd.processo_id, d.nome, d.tipo_documento, u.nome, p.situacao "
            "FROM bloco_assinatura_documentos bd "
            "JOIN processos p ON p.id = bd.processo_id "
            "JOIN documentos_editoriais d ON d.id = bd.documento_editorial_id "
            "JOIN usuarios u ON u.id = ? "
            "WHERE bd.id = ? AND bd.bloco_id = ? AND (? IS NULL OR bd.processo_id = ?)",
            (user_id, block_document_id, block_id, processo_id, processo_id)
        ).fetchone()
        if entry is None:
            return False
        if entry[5] == "Concluído":
            conn.rollback()
            return "concluido"
        conn.execute(
            "CREATE TABLE IF NOT EXISTS processo_historico ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, processo_id INTEGER NOT NULL, "
            "usuario_id INTEGER NOT NULL, acao TEXT NOT NULL, descricao TEXT, "
            "criado_em TEXT NOT NULL DEFAULT (datetime('now')), "
            "FOREIGN KEY(processo_id) REFERENCES processos(id), "
            "FOREIGN KEY(usuario_id) REFERENCES usuarios(id))"
        )
        conn.execute(
            "INSERT INTO processo_historico (processo_id, usuario_id, acao, descricao) VALUES (?, ?, ?, ?)",
            (entry[1], user_id, "Documento retirado do bloco",
             f'O documento "{entry[2]}" (tipo {entry[3]}) foi retirado do bloco "{block[1]}" por {entry[4]}.')
        )
        conn.execute(
            "DELETE FROM bloco_assinatura_documento_marcadores WHERE documento_bloco_id = ?",
            (block_document_id,)
        )
        conn.execute(
            "DELETE FROM bloco_assinatura_documentos WHERE id = ? AND bloco_id = ?",
            (block_document_id, block_id)
        )
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def listar_marcadores_bloco(mesa_id, block_id):
    conn = create_connection()
    try:
        _garantir_tabelas(conn)
        if _bloco_na_mesa(conn, block_id, mesa_id) is None:
            return None
        rows = conn.execute(
            "SELECT id, nome, cor FROM marcadores_bloco_assinatura "
            "WHERE bloco_id = ? ORDER BY nome COLLATE NOCASE", (block_id,)
        ).fetchall()
        conn.commit()
        return [{"id": row[0], "nome": row[1], "cor": row[2]} for row in rows]
    finally:
        conn.close()


def criar_marcador_bloco(user_id, mesa_id, block_id, nome, cor):
    conn = create_connection()
    try:
        _garantir_tabelas(conn)
        if _bloco_na_mesa(conn, block_id, mesa_id) is None:
            return None
        cursor = conn.execute(
            "INSERT INTO marcadores_bloco_assinatura (bloco_id, nome, cor, criado_por_id) "
            "VALUES (?, ?, ?, ?)", (block_id, nome, cor, user_id)
        )
        conn.commit()
        return cursor.lastrowid
    except Exception as exc:
        conn.rollback()
        if "UNIQUE constraint failed" in str(exc):
            return False
        raise
    finally:
        conn.close()


def excluir_marcador_bloco(mesa_id, block_id, marker_id):
    conn = create_connection()
    try:
        _garantir_tabelas(conn)
        if _bloco_na_mesa(conn, block_id, mesa_id) is None:
            return None
        marker = conn.execute(
            "SELECT id FROM marcadores_bloco_assinatura WHERE id = ? AND bloco_id = ?",
            (marker_id, block_id)
        ).fetchone()
        if marker is None:
            return False
        conn.execute("DELETE FROM bloco_assinatura_documento_marcadores WHERE marcador_id = ?", (marker_id,))
        conn.execute("DELETE FROM marcadores_bloco_assinatura WHERE id = ?", (marker_id,))
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def definir_marcadores_documento_bloco(mesa_id, block_id, block_document_id, marker_ids):
    conn = create_connection()
    try:
        _garantir_tabelas(conn)
        if _bloco_na_mesa(conn, block_id, mesa_id) is None:
            return None
        entry = conn.execute(
            "SELECT id FROM bloco_assinatura_documentos WHERE id = ? AND bloco_id = ?",
            (block_document_id, block_id)
        ).fetchone()
        if entry is None:
            return None
        unique_ids = list(dict.fromkeys(marker_ids))
        if unique_ids:
            placeholders = ",".join("?" for _ in unique_ids)
            count = conn.execute(
                f"SELECT COUNT(*) FROM marcadores_bloco_assinatura WHERE bloco_id = ? AND id IN ({placeholders})",
                [block_id, *unique_ids]
            ).fetchone()[0]
            if count != len(unique_ids):
                return False
        conn.execute("DELETE FROM bloco_assinatura_documento_marcadores WHERE documento_bloco_id = ?", (block_document_id,))
        conn.executemany(
            "INSERT INTO bloco_assinatura_documento_marcadores (documento_bloco_id, marcador_id) VALUES (?, ?)",
            [(block_document_id, marker_id) for marker_id in unique_ids]
        )
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
