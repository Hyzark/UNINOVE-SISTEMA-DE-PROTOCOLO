import sqlite3
import re
import unicodedata
from uuid import uuid4
from database import create_connection
from config import TIPO_GERENTE


def _garantir_coluna_nivel_acesso(conn):
    colunas = {coluna[1] for coluna in conn.execute("PRAGMA table_info(processos)").fetchall()}
    if "nivel_acesso" not in colunas:
        conn.execute("ALTER TABLE processos ADD COLUMN nivel_acesso TEXT NOT NULL DEFAULT 'restrito'")
    if "setor_criacao_id" not in colunas:
        conn.execute("ALTER TABLE processos ADD COLUMN setor_criacao_id INTEGER REFERENCES setores(id)")
    if "sobrestado_ate" not in colunas:
        conn.execute("ALTER TABLE processos ADD COLUMN sobrestado_ate TEXT")
    if "situacao_antes_sobrestamento" not in colunas:
        conn.execute("ALTER TABLE processos ADD COLUMN situacao_antes_sobrestamento TEXT")
    if "sobrestado_por_id" not in colunas:
        conn.execute("ALTER TABLE processos ADD COLUMN sobrestado_por_id INTEGER REFERENCES usuarios(id)")
    conn.execute("UPDATE processos SET setor_criacao_id = setor_responsavel_id WHERE setor_criacao_id IS NULL")
    conn.execute("UPDATE processos SET situacao = 'Em andamento' WHERE situacao = 'Processo relacionado'")
    conn.execute("UPDATE processos SET situacao_antes_sobrestamento = 'Em andamento' WHERE situacao_antes_sobrestamento = 'Processo relacionado'")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS processos_acessos_exclusivos ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, processo_id INTEGER NOT NULL, usuario_id INTEGER NOT NULL, "
        "concedido_por_id INTEGER NOT NULL, criado_em TEXT NOT NULL DEFAULT (datetime('now')), "
        "UNIQUE(processo_id, usuario_id), FOREIGN KEY(processo_id) REFERENCES processos(id), "
        "FOREIGN KEY(usuario_id) REFERENCES usuarios(id), FOREIGN KEY(concedido_por_id) REFERENCES usuarios(id))"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS ix_acessos_exclusivos_usuario "
        "ON processos_acessos_exclusivos(usuario_id, processo_id)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS processos_anexados ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, processo_principal_id INTEGER NOT NULL, "
        "processo_anexado_id INTEGER NOT NULL UNIQUE, mesa_id INTEGER NOT NULL, usuario_id INTEGER NOT NULL, "
        "criado_em TEXT NOT NULL DEFAULT (datetime('now')), "
        "CHECK(processo_principal_id != processo_anexado_id), "
        "FOREIGN KEY(processo_principal_id) REFERENCES processos(id), "
        "FOREIGN KEY(processo_anexado_id) REFERENCES processos(id), "
        "FOREIGN KEY(mesa_id) REFERENCES mesas(id), FOREIGN KEY(usuario_id) REFERENCES usuarios(id))"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS ix_processos_anexados_principal "
        "ON processos_anexados(processo_principal_id, mesa_id)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS processos_relacionados ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, processo_id INTEGER NOT NULL, "
        "processo_rel_id INTEGER NOT NULL, tipo_relacao TEXT NOT NULL DEFAULT 'relacionado', "
        "criado_por_id INTEGER NOT NULL, criado_em TEXT NOT NULL DEFAULT (datetime('now')), "
        "UNIQUE(processo_id, processo_rel_id), "
        "FOREIGN KEY(processo_id) REFERENCES processos(id), "
        "FOREIGN KEY(processo_rel_id) REFERENCES processos(id), "
        "FOREIGN KEY(criado_por_id) REFERENCES usuarios(id))"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS ix_processos_relacionados_base "
        "ON processos_relacionados(processo_id, processo_rel_id)"
    )
    conn.commit()


def _garantir_tabela_historico(conn):
    conn.execute(
        "CREATE TABLE IF NOT EXISTS processo_historico ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "processo_id INTEGER NOT NULL, usuario_id INTEGER NOT NULL, "
        "acao TEXT NOT NULL, descricao TEXT, criado_em TEXT NOT NULL DEFAULT (datetime('now')), "
        "FOREIGN KEY (processo_id) REFERENCES processos(id), "
        "FOREIGN KEY (usuario_id) REFERENCES usuarios(id))"
    )
    colunas = {coluna[1] for coluna in conn.execute("PRAGMA table_info(historico)").fetchall()}
    if "processo_id" not in colunas:
        conn.execute("ALTER TABLE historico ADD COLUMN processo_id INTEGER REFERENCES processos(id)")
    conn.commit()


def _finalizar_sobrestamentos_expirados(conn, processo_id=None, mesa_id=None, disponibilizado_usuario_id=None):
    _garantir_tabela_historico(conn)
    filtros = [
        "p.situacao = 'Sobrestado'",
        "p.sobrestado_ate IS NOT NULL",
        "datetime(p.sobrestado_ate) <= datetime('now')"
    ]
    parametros = []
    if processo_id is not None:
        filtros.append("p.id = ?")
        parametros.append(processo_id)
    if mesa_id is not None:
        filtros.append("p.mesa_atual_id = ?")
        parametros.append(mesa_id)
    if disponibilizado_usuario_id is not None:
        filtros.append(
            "EXISTS(SELECT 1 FROM processos_acessos_exclusivos acesso "
            "WHERE acesso.processo_id = p.id AND acesso.usuario_id = ?)"
        )
        parametros.append(disponibilizado_usuario_id)
    conn.execute("BEGIN IMMEDIATE")
    try:
        vencidos = conn.execute(
            "SELECT p.id, p.numero, COALESCE(NULLIF(p.situacao_antes_sobrestamento, ''), 'Em análise'), "
            "COALESCE(p.sobrestado_por_id, p.criado_por_id) "
            "FROM processos p WHERE " + " AND ".join(filtros),
            parametros
        ).fetchall()
        for processo_id_vencido, numero, situacao_anterior, usuario_id in vencidos:
            conn.execute(
                "UPDATE processos SET situacao = ?, sobrestado_ate = NULL, "
                "situacao_antes_sobrestamento = NULL, sobrestado_por_id = NULL, "
                "atualizado_em = datetime('now') WHERE id = ? AND situacao = 'Sobrestado'",
                (situacao_anterior, processo_id_vencido)
            )
            conn.execute(
                "INSERT INTO processo_historico (processo_id, usuario_id, acao, descricao) "
                "VALUES (?, ?, 'Sobrestamento encerrado', ?)",
                (processo_id_vencido, usuario_id,
                 f"O sobrestamento do processo {numero} foi encerrado automaticamente no prazo previsto; o status retornou para '{situacao_anterior}'.")
            )
        conn.commit()
        return {row[0]: row[2] for row in vencidos}
    except Exception:
        conn.rollback()
        raise


def expirar_sobrestamentos_vencidos():
    conn = create_connection()
    try:
        _garantir_coluna_nivel_acesso(conn)
        return _finalizar_sobrestamentos_expirados(conn)
    finally:
        conn.close()


def sobrestar_processo(user_id, processo_id, mesa_id, prazo_utc):
    conn = create_connection()
    try:
        _garantir_coluna_nivel_acesso(conn)
        _garantir_tabela_historico(conn)
        conn.execute("BEGIN IMMEDIATE")
        dados = conn.execute(
            "SELECT p.numero, p.situacao, u.nome FROM processos p "
            "JOIN mesas m ON m.id = p.mesa_atual_id AND m.id = ? AND m.ativa = 1 "
            "JOIN usuarios u ON u.id = ? AND u.setor_id = m.setor_id AND u.ativo = 1 "
            "WHERE p.id = ?",
            (mesa_id, user_id, processo_id)
        ).fetchone()
        if dados is None:
            conn.rollback()
            return None
        numero, situacao_atual, nome_usuario = dados
        if situacao_atual == "Sobrestado":
            conn.rollback()
            return {"erro": "Este processo já está sobrestado."}
        cursor = conn.execute(
            "UPDATE processos SET situacao = 'Sobrestado', situacao_antes_sobrestamento = ?, "
            "sobrestado_ate = ?, sobrestado_por_id = ?, atualizado_em = datetime('now') "
            "WHERE id = ? AND mesa_atual_id = ? AND situacao != 'Sobrestado'",
            (situacao_atual, prazo_utc, user_id, processo_id, mesa_id)
        )
        if cursor.rowcount != 1:
            conn.rollback()
            return {"erro": "Não foi possível sobrestar este processo nesta mesa."}
        conn.execute(
            "INSERT INTO processo_historico (processo_id, usuario_id, acao, descricao) "
            "VALUES (?, ?, 'Processo sobrestado', ?)",
            (processo_id, user_id,
             f"Processo {numero} sobrestado por {nome_usuario} até {prazo_utc}.")
        )
        conn.commit()
        return {"numero": numero, "sobrestado_ate": prazo_utc}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def remover_sobrestamento(user_id, processo_id, mesa_id):
    conn = create_connection()
    try:
        _garantir_coluna_nivel_acesso(conn)
        _garantir_tabela_historico(conn)
        conn.execute("BEGIN IMMEDIATE")
        dados = conn.execute(
            "SELECT p.numero, p.situacao_antes_sobrestamento, u.nome "
            "FROM processos p "
            "JOIN mesas m ON m.id = p.mesa_atual_id AND m.id = ? AND m.ativa = 1 "
            "JOIN usuarios u ON u.id = ? AND u.setor_id = m.setor_id AND u.ativo = 1 "
            "WHERE p.id = ? AND p.situacao = 'Sobrestado'",
            (mesa_id, user_id, processo_id)
        ).fetchone()
        if dados is None:
            conn.rollback()
            return None
        numero, situacao_anterior, nome_usuario = dados
        situacao_anterior = situacao_anterior or "Em análise"
        cursor = conn.execute(
            "UPDATE processos SET situacao = ?, situacao_antes_sobrestamento = NULL, "
            "sobrestado_ate = NULL, sobrestado_por_id = NULL, atualizado_em = datetime('now') "
            "WHERE id = ? AND mesa_atual_id = ? AND situacao = 'Sobrestado'",
            (situacao_anterior, processo_id, mesa_id)
        )
        if cursor.rowcount != 1:
            conn.rollback()
            return None
        conn.execute(
            "INSERT INTO processo_historico (processo_id, usuario_id, acao, descricao) "
            "VALUES (?, ?, 'Sobrestamento removido', ?)",
            (processo_id, user_id,
             f"{nome_usuario} removeu o sobrestamento do processo {numero}; o status voltou para '{situacao_anterior}'.")
        )
        conn.commit()
        return {"numero": numero, "situacao": situacao_anterior}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def concluir_processo(user_id, processo_id, mesa_id):
    conn = create_connection()
    try:
        _garantir_coluna_nivel_acesso(conn)
        _garantir_tabela_historico(conn)
        conn.execute("BEGIN IMMEDIATE")
        dados = conn.execute(
            "SELECT p.numero, u.nome FROM processos p "
            "JOIN mesas m ON m.id = p.mesa_atual_id AND m.id = ? AND m.ativa = 1 "
            "JOIN usuarios u ON u.id = ? AND u.setor_id = m.setor_id AND u.ativo = 1 "
            "WHERE p.id = ? AND p.situacao != 'Concluído' AND p.situacao != 'Sobrestado'",
            (mesa_id, user_id, processo_id)
        ).fetchone()
        if dados is None:
            conn.rollback()
            return None
        assinatura_em_andamento = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'assinaturas_documentos_editoriais'"
        ).fetchone()
        if assinatura_em_andamento and conn.execute(
            "SELECT 1 FROM assinaturas_documentos_editoriais "
            "WHERE processo_id = ? AND confirmada = 0 LIMIT 1",
            (processo_id,)
        ).fetchone():
            conn.rollback()
            return {"erro": "Há uma assinatura em andamento. Aguarde a conclusão da assinatura antes de concluir o processo."}
        numero, nome_usuario = dados
        cursor = conn.execute(
            "UPDATE processos SET situacao = 'Concluído', atualizado_em = datetime('now') "
            "WHERE id = ? AND mesa_atual_id = ? AND situacao NOT IN ('Concluído', 'Sobrestado')",
            (processo_id, mesa_id)
        )
        if cursor.rowcount != 1:
            conn.rollback()
            return None
        conn.execute(
            "INSERT INTO processo_historico (processo_id, usuario_id, acao, descricao) "
            "VALUES (?, ?, 'Processo concluído', ?)",
            (processo_id, user_id, f"Processo {numero} concluído por {nome_usuario}.")
        )
        conn.commit()
        return {"numero": numero}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def listar_mesas_usuario(user_id):
    conn = create_connection()
    try:
        return conn.execute(
            "SELECT m.id, m.nome, s.id, s.nome "
            "FROM usuarios u JOIN setores s ON s.id = u.setor_id "
            "JOIN mesas m ON m.setor_id = s.id "
            "WHERE u.id = ? AND u.ativo = 1 AND s.ativo = 1 AND m.ativa = 1 "
            "ORDER BY m.nome", (user_id,)
        ).fetchall()
    finally:
        conn.close()


def obter_mesa_do_usuario(user_id, mesa_id):
    conn = create_connection()
    try:
        return conn.execute(
            "SELECT m.id, m.nome, s.id, s.nome "
            "FROM usuarios u JOIN setores s ON s.id = u.setor_id "
            "JOIN mesas m ON m.setor_id = s.id "
            "WHERE u.id = ? AND m.id = ? AND u.ativo = 1 AND s.ativo = 1 AND m.ativa = 1",
            (user_id, mesa_id)
        ).fetchone()
    finally:
        conn.close()


def listar_setores_destino_tramitacao(processo_id, user_id, mesa_origem_id, termo):
    conn = create_connection()
    try:
        rows = conn.execute(
            "SELECT s.id, s.nome, COUNT(CASE WHEN m.id != ? THEN 1 END) "
            "FROM setores s JOIN mesas m ON m.setor_id = s.id AND m.ativa = 1 "
            "JOIN usuarios operador ON operador.id = ? AND operador.ativo = 1 "
            "JOIN mesas origem ON origem.id = ? AND origem.setor_id = operador.setor_id AND origem.ativa = 1 "
            "JOIN processos p ON p.id = ? AND p.mesa_atual_id = origem.id "
            "WHERE s.ativo = 1 AND instr(lower(s.nome), lower(?)) > 0 "
            "GROUP BY s.id, s.nome HAVING COUNT(CASE WHEN m.id != ? THEN 1 END) > 0 "
            "ORDER BY s.nome COLLATE NOCASE LIMIT 30",
            (mesa_origem_id, user_id, mesa_origem_id, processo_id, termo.strip(), mesa_origem_id)
        ).fetchall()
        return rows
    finally:
        conn.close()


def listar_mesas_destino_tramitacao(processo_id, user_id, mesa_origem_id, setor_destino_id):
    conn = create_connection()
    try:
        return conn.execute(
            "SELECT m.id, m.nome FROM mesas m "
            "JOIN setores s ON s.id = m.setor_id AND s.ativo = 1 "
            "JOIN usuarios operador ON operador.id = ? AND operador.ativo = 1 "
            "JOIN mesas origem ON origem.id = ? AND origem.setor_id = operador.setor_id AND origem.ativa = 1 "
            "JOIN processos p ON p.id = ? AND p.mesa_atual_id = origem.id "
            "WHERE m.setor_id = ? AND m.ativa = 1 AND m.id != ? ORDER BY m.nome COLLATE NOCASE",
            (user_id, mesa_origem_id, processo_id, setor_destino_id, mesa_origem_id)
        ).fetchall()
    finally:
        conn.close()


def tramitar_processo(user_id, processo_id, mesa_origem_id, mesa_destino_id):
    conn = create_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        dados = conn.execute(
            "SELECT p.numero, usuario.nome, origem.id, origem.nome, origem.setor_id, "
            "setor_origem.nome, destino.id, destino.nome, destino.setor_id, setor_destino.nome "
            "FROM processos p "
            "JOIN usuarios usuario ON usuario.id = ? AND usuario.ativo = 1 "
            "JOIN mesas origem ON origem.id = p.mesa_atual_id AND origem.id = ? "
            "AND origem.setor_id = usuario.setor_id AND origem.ativa = 1 "
            "JOIN setores setor_origem ON setor_origem.id = origem.setor_id "
            "JOIN mesas destino ON destino.id = ? AND destino.ativa = 1 "
            "JOIN setores setor_destino ON setor_destino.id = destino.setor_id AND setor_destino.ativo = 1 "
            "WHERE p.id = ?",
            (user_id, mesa_origem_id, mesa_destino_id, processo_id)
        ).fetchone()
        if dados is None:
            conn.rollback()
            return None
        if dados[2] == dados[6]:
            conn.rollback()
            return {"erro": "A mesa de destino deve ser diferente da mesa atual."}
        numero, nome_usuario, _, mesa_origem, setor_origem_id, setor_origem, _, mesa_destino, setor_destino_id, setor_destino = dados
        vinculos = conn.execute(
            "SELECT v.id, v.processo_principal_id, principal.numero, "
            "v.processo_anexado_id, anexado.numero "
            "FROM processos_anexados v "
            "JOIN processos principal ON principal.id = v.processo_principal_id "
            "JOIN processos anexado ON anexado.id = v.processo_anexado_id "
            "WHERE v.mesa_id = ? AND (v.processo_principal_id = ? OR v.processo_anexado_id = ?)",
            (mesa_origem_id, processo_id, processo_id)
        ).fetchall()
        for vinculo_id, principal_id, principal_numero, anexado_id, anexado_numero in vinculos:
            conn.execute("DELETE FROM processos_anexados WHERE id = ?", (vinculo_id,))
            descricao_vinculo = (
                f"O vínculo do processo {anexado_numero} ao processo {principal_numero} foi removido "
                f"automaticamente porque o processo {numero} foi tramitado por {nome_usuario}."
            )
            for historico_processo_id in {principal_id, anexado_id}:
                conn.execute(
                    "INSERT INTO processo_historico (processo_id, usuario_id, acao, descricao) "
                    "VALUES (?, ?, 'Vínculo de processo removido', ?)",
                    (historico_processo_id, user_id, descricao_vinculo)
                )
                conn.execute(
                    "UPDATE processos SET atualizado_em = datetime('now') WHERE id = ?",
                    (historico_processo_id,)
                )
        observacao = (
            f"Processo {numero} tramitado por {nome_usuario} da mesa '{mesa_origem}' "
            f"(setor {setor_origem}) para a mesa '{mesa_destino}' (setor {setor_destino})."
        )
        cursor = conn.execute(
            "UPDATE processos SET mesa_atual_id = ?, setor_responsavel_id = ?, situacao = 'Tramitado', "
            "atualizado_em = datetime('now') WHERE id = ? AND mesa_atual_id = ?",
            (mesa_destino_id, setor_destino_id, processo_id, mesa_origem_id)
        )
        if cursor.rowcount != 1:
            conn.rollback()
            return None
        conn.execute(
            "INSERT INTO tramitacoes "
            "(processo_id, mesa_origem_id, mesa_destino_id, usuario_id, observacao) VALUES (?, ?, ?, ?, ?)",
            (processo_id, mesa_origem_id, mesa_destino_id, user_id, observacao)
        )
        conn.commit()
        return {"numero": numero, "mesa_origem": mesa_origem, "mesa_destino": mesa_destino,
                "setor_origem_id": setor_origem_id, "setor_destino_id": setor_destino_id,
                "vinculos_desfeitos": len(vinculos)}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def criar_processo(assunto, descricao, mesa_id, setor_id, user_id, nivel_acesso="restrito"):
    conn = create_connection()
    try:
        _garantir_coluna_nivel_acesso(conn)
        _garantir_tabela_historico(conn)
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO processos (numero, assunto, descricao, situacao, nivel_acesso, setor_responsavel_id, setor_criacao_id, "
            "responsavel_id, mesa_atual_id, criado_por_id) "
            "VALUES (?, ?, ?, 'Em andamento', ?, ?, ?, ?, ?, ?)",
            (f"TEMP-{uuid4().hex}", assunto, descricao, nivel_acesso, setor_id, setor_id, user_id, mesa_id, user_id)
        )
        processo_id = cursor.lastrowid
        numero = f"PROC-{processo_id:06d}"
        cursor.execute("UPDATE processos SET numero = ? WHERE id = ?", (numero, processo_id))
        mesa_nome = cursor.execute("SELECT nome FROM mesas WHERE id = ?", (mesa_id,)).fetchone()
        descricao_criacao = f"Processo {numero} criado na mesa '{mesa_nome[0]}'." if mesa_nome else f"Processo {numero} criado."
        cursor.execute(
            "INSERT INTO processo_historico (processo_id, usuario_id, acao, descricao) "
            "VALUES (?, ?, 'Criação', ?)",
            (processo_id, user_id, descricao_criacao)
        )
        conn.commit()
        return processo_id, numero
    except sqlite3.IntegrityError:
        conn.rollback()
        raise
    finally:
        conn.close()


def listar_processos_da_mesa(user_id, mesa_id, concluidos=False):
    conn = create_connection()
    try:
        _garantir_coluna_nivel_acesso(conn)
        _finalizar_sobrestamentos_expirados(conn, mesa_id=mesa_id)
        filtro_conclusao = "p.situacao = 'Concluído'" if concluidos else "p.situacao != 'Concluído'"
        return conn.execute(
            "SELECT p.id, p.numero, p.assunto, p.situacao, p.criado_em, u.nome, p.atualizado_em, p.nivel_acesso, p.mesa_atual_id, p.sobrestado_ate "
            "FROM processos p JOIN usuarios u ON u.id = p.criado_por_id "
            "JOIN usuarios operador ON operador.id = ? "
            "JOIN mesas selecionada ON selecionada.id = ? AND selecionada.setor_id = operador.setor_id "
            "WHERE operador.ativo = 1 AND selecionada.ativa = 1 "
            "AND p.mesa_atual_id = selecionada.id "
            f"AND {filtro_conclusao} "
            "AND NOT EXISTS(SELECT 1 FROM processos_anexados vinculo "
            "WHERE vinculo.processo_anexado_id = p.id) AND ("
            "p.nivel_acesso = 'publico' OR "
            "(p.nivel_acesso = 'restrito' AND (p.setor_criacao_id = operador.setor_id OR p.mesa_atual_id = selecionada.id)) OR "
            "(p.nivel_acesso = 'privado' AND p.mesa_atual_id = selecionada.id) OR "
            "EXISTS(SELECT 1 FROM processos_acessos_exclusivos acesso "
            "WHERE acesso.processo_id = p.id AND acesso.usuario_id = operador.id)) "
            "ORDER BY p.criado_em DESC, p.id DESC",
            (user_id, mesa_id)
        ).fetchall()
    finally:
        conn.close()


def listar_processos_anexaveis(user_id, processo_id, mesa_id):
    conn = create_connection()
    try:
        _garantir_coluna_nivel_acesso(conn)
        return conn.execute(
            "WITH RECURSIVE ancestrais(id) AS ("
            "SELECT ? UNION SELECT v.processo_principal_id FROM processos_anexados v "
            "JOIN ancestrais a ON v.processo_anexado_id = a.id) "
            "SELECT p.id, p.numero, p.assunto FROM processos p "
            "JOIN processos atual ON atual.id = ? AND atual.mesa_atual_id = ? "
            "JOIN usuarios u ON u.id = ? AND u.ativo = 1 "
            "JOIN mesas m ON m.id = ? AND m.setor_id = u.setor_id AND m.ativa = 1 "
            "WHERE p.mesa_atual_id = m.id AND p.id != atual.id "
            "AND p.id NOT IN (SELECT id FROM ancestrais) "
            "AND NOT EXISTS(SELECT 1 FROM processos_anexados v WHERE v.processo_anexado_id = p.id) "
            "ORDER BY p.numero COLLATE NOCASE",
            (processo_id, processo_id, mesa_id, user_id, mesa_id)
        ).fetchall()
    finally:
        conn.close()


def listar_processos_anexados(user_id, processo_id, mesa_id):
    conn = create_connection()
    try:
        _garantir_coluna_nivel_acesso(conn)
        return conn.execute(
            "SELECT filho.id, filho.numero FROM processos_anexados v "
            "JOIN processos pai ON pai.id = v.processo_principal_id AND pai.mesa_atual_id = v.mesa_id "
            "JOIN processos filho ON filho.id = v.processo_anexado_id AND filho.mesa_atual_id = v.mesa_id "
            "JOIN mesas m ON m.id = v.mesa_id AND m.id = ? AND m.ativa = 1 "
            "JOIN usuarios u ON u.id = ? AND u.setor_id = m.setor_id AND u.ativo = 1 "
            "WHERE v.processo_principal_id = ? ORDER BY filho.numero COLLATE NOCASE",
            (mesa_id, user_id, processo_id)
        ).fetchall()
    finally:
        conn.close()


def obter_vinculo_processo(user_id, processo_id, mesa_id):
    conn = create_connection()
    try:
        _garantir_coluna_nivel_acesso(conn)
        return conn.execute(
            "SELECT pai.id, pai.numero FROM processos_anexados v "
            "JOIN processos filho ON filho.id = v.processo_anexado_id AND filho.mesa_atual_id = v.mesa_id "
            "JOIN processos pai ON pai.id = v.processo_principal_id AND pai.mesa_atual_id = v.mesa_id "
            "JOIN mesas m ON m.id = v.mesa_id AND m.id = ? AND m.ativa = 1 "
            "JOIN usuarios u ON u.id = ? AND u.setor_id = m.setor_id AND u.ativo = 1 "
            "WHERE v.processo_anexado_id = ?",
            (mesa_id, user_id, processo_id)
        ).fetchone()
    finally:
        conn.close()


def listar_processos_relacionados(user_id, processo_id, mesa_id):
    conn = create_connection()
    try:
        _garantir_coluna_nivel_acesso(conn)
        return conn.execute(
            "SELECT outro.id, outro.numero FROM processos_relacionados rel "
            "JOIN processos base ON base.id = rel.processo_id "
            "JOIN processos relacionado ON relacionado.id = rel.processo_rel_id "
            "JOIN processos outro ON outro.id = CASE WHEN rel.processo_id = ? "
            "THEN relacionado.id ELSE base.id END "
            "JOIN usuarios operador ON operador.id = ? AND operador.ativo = 1 "
            "LEFT JOIN mesas selecionada ON selecionada.id = ? AND selecionada.setor_id = operador.setor_id "
            "WHERE rel.tipo_relacao = 'relacionado' AND "
            "(rel.processo_id = ? OR rel.processo_rel_id = ?) AND ("
            "outro.nivel_acesso = 'publico' OR "
            "(outro.nivel_acesso = 'restrito' AND (outro.setor_criacao_id = operador.setor_id OR outro.mesa_atual_id = selecionada.id)) OR "
            "(outro.nivel_acesso = 'privado' AND outro.mesa_atual_id = selecionada.id) OR "
            "EXISTS(SELECT 1 FROM processos_acessos_exclusivos acesso "
            "WHERE acesso.processo_id = outro.id AND acesso.usuario_id = operador.id)) "
            "ORDER BY outro.numero COLLATE NOCASE",
            (processo_id, user_id, mesa_id, processo_id, processo_id)
        ).fetchall()
    finally:
        conn.close()


def processo_relacionado_automaticamente(processo_id):
    conn = create_connection()
    try:
        _garantir_coluna_nivel_acesso(conn)
        return conn.execute(
            "SELECT 1 FROM processos_relacionados WHERE processo_rel_id = ? AND tipo_relacao = 'relacionado' LIMIT 1",
            (processo_id,)
        ).fetchone() is not None
    finally:
        conn.close()


def criar_processo_relacionado(user_id, processo_base_id, mesa_id, assunto, descricao, nivel_acesso):
    conn = create_connection()
    try:
        _garantir_coluna_nivel_acesso(conn)
        _garantir_tabela_historico(conn)
        conn.execute("BEGIN IMMEDIATE")
        base = conn.execute(
            "SELECT p.numero, u.nome, m.setor_id FROM processos p "
            "JOIN mesas m ON m.id = p.mesa_atual_id AND m.id = ? AND m.ativa = 1 "
            "JOIN usuarios u ON u.id = ? AND u.setor_id = m.setor_id AND u.ativo = 1 "
            "WHERE p.id = ?",
            (mesa_id, user_id, processo_base_id)
        ).fetchone()
        if base is None:
            conn.rollback()
            return None
        numero_base, nome_usuario, setor_id = base
        cursor = conn.execute(
            "INSERT INTO processos (numero, assunto, descricao, situacao, nivel_acesso, setor_responsavel_id, "
            "setor_criacao_id, responsavel_id, mesa_atual_id, criado_por_id) "
            "VALUES (?, ?, ?, 'Em andamento', ?, ?, ?, ?, ?, ?)",
            (f"TEMP-{uuid4().hex}", assunto, descricao, nivel_acesso, setor_id, setor_id,
             user_id, mesa_id, user_id)
        )
        relacionado_id = cursor.lastrowid
        numero_relacionado = f"PROC-{relacionado_id:06d}"
        conn.execute("UPDATE processos SET numero = ? WHERE id = ?", (numero_relacionado, relacionado_id))
        conn.execute(
            "INSERT INTO processos_relacionados "
            "(processo_id, processo_rel_id, tipo_relacao, criado_por_id) "
            "VALUES (?, ?, 'relacionado', ?)",
            (processo_base_id, relacionado_id, user_id)
        )
        eventos = (
            (processo_base_id, f"O processo relacionado {numero_relacionado} foi criado por {nome_usuario}."),
            (relacionado_id, f"Este processo foi criado como relacionado ao processo {numero_base} por {nome_usuario}."),
        )
        for id_processo, evento in eventos:
            conn.execute(
                "INSERT INTO processo_historico (processo_id, usuario_id, acao, descricao) "
                "VALUES (?, ?, 'Processo relacionado criado', ?)",
                (id_processo, user_id, evento)
            )
            conn.execute("UPDATE processos SET atualizado_em = datetime('now') WHERE id = ?", (id_processo,))
        conn.commit()
        return {"id": relacionado_id, "numero": numero_relacionado, "processo_base": numero_base}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def anexar_processo(user_id, processo_principal_id, processo_anexado_id, mesa_id):
    conn = create_connection()
    try:
        _garantir_coluna_nivel_acesso(conn)
        _garantir_tabela_historico(conn)
        conn.execute("BEGIN IMMEDIATE")
        processos = conn.execute(
            "SELECT pai.numero, filho.numero, usuario.nome "
            "FROM processos pai JOIN processos filho ON filho.id = ? "
            "JOIN usuarios usuario ON usuario.id = ? AND usuario.ativo = 1 "
            "JOIN mesas mesa ON mesa.id = ? AND mesa.setor_id = usuario.setor_id AND mesa.ativa = 1 "
            "WHERE pai.id = ? AND pai.mesa_atual_id = mesa.id AND filho.mesa_atual_id = mesa.id",
            (processo_anexado_id, user_id, mesa_id, processo_principal_id)
        ).fetchone()
        if processos is None:
            conn.rollback()
            return None
        ciclo = conn.execute(
            "WITH RECURSIVE ancestrais(id) AS ("
            "SELECT ? UNION SELECT v.processo_principal_id FROM processos_anexados v "
            "JOIN ancestrais a ON v.processo_anexado_id = a.id) "
            "SELECT 1 FROM ancestrais WHERE id = ? LIMIT 1",
            (processo_principal_id, processo_anexado_id)
        ).fetchone()
        if ciclo:
            conn.rollback()
            return {"erro": "Esse vínculo criaria um ciclo entre processos."}
        try:
            conn.execute(
                "INSERT INTO processos_anexados "
                "(processo_principal_id, processo_anexado_id, mesa_id, usuario_id) VALUES (?, ?, ?, ?)",
                (processo_principal_id, processo_anexado_id, mesa_id, user_id)
            )
        except sqlite3.IntegrityError:
            conn.rollback()
            return {"erro": "O processo escolhido já está vinculado a outro processo."}
        numero_pai, numero_filho, nome_usuario = processos
        for id_processo, descricao in (
            (processo_principal_id, f"O processo {numero_filho} foi anexado a este processo por {nome_usuario}."),
            (processo_anexado_id, f"Este processo foi anexado ao processo {numero_pai} por {nome_usuario}.")
        ):
            conn.execute(
                "INSERT INTO processo_historico (processo_id, usuario_id, acao, descricao) "
                "VALUES (?, ?, 'Processo anexado', ?)",
                (id_processo, user_id, descricao)
            )
            conn.execute("UPDATE processos SET atualizado_em = datetime('now') WHERE id = ?", (id_processo,))
        conn.commit()
        return {"processo_principal": numero_pai, "processo_anexado": numero_filho}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def desvincular_processo(user_id, processo_anexado_id, mesa_id):
    conn = create_connection()
    try:
        _garantir_coluna_nivel_acesso(conn)
        _garantir_tabela_historico(conn)
        conn.execute("BEGIN IMMEDIATE")
        vinculo = conn.execute(
            "SELECT v.id, v.processo_principal_id, pai.numero, filho.numero, usuario.nome "
            "FROM processos_anexados v "
            "JOIN processos pai ON pai.id = v.processo_principal_id AND pai.mesa_atual_id = v.mesa_id "
            "JOIN processos filho ON filho.id = v.processo_anexado_id AND filho.mesa_atual_id = v.mesa_id "
            "JOIN mesas mesa ON mesa.id = v.mesa_id AND mesa.id = ? AND mesa.ativa = 1 "
            "JOIN usuarios usuario ON usuario.id = ? AND usuario.setor_id = mesa.setor_id AND usuario.ativo = 1 "
            "WHERE v.processo_anexado_id = ?",
            (mesa_id, user_id, processo_anexado_id)
        ).fetchone()
        if vinculo is None:
            conn.rollback()
            return None
        vinculo_id, processo_principal_id, numero_pai, numero_filho, nome_usuario = vinculo
        conn.execute("DELETE FROM processos_anexados WHERE id = ?", (vinculo_id,))
        for id_processo, descricao in (
            (processo_principal_id, f"O processo {numero_filho} foi desvinculado deste processo por {nome_usuario}."),
            (processo_anexado_id, f"Este processo foi desvinculado do processo {numero_pai} por {nome_usuario}.")
        ):
            conn.execute(
                "INSERT INTO processo_historico (processo_id, usuario_id, acao, descricao) "
                "VALUES (?, ?, 'Processo desvinculado', ?)",
                (id_processo, user_id, descricao)
            )
            conn.execute("UPDATE processos SET atualizado_em = datetime('now') WHERE id = ?", (id_processo,))
        conn.commit()
        return {"processo_principal_id": processo_principal_id, "processo_principal": numero_pai,
                "processo_anexado": numero_filho}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def listar_processos_disponibilizados(user_id):
    conn = create_connection()
    try:
        _garantir_coluna_nivel_acesso(conn)
        _finalizar_sobrestamentos_expirados(conn, disponibilizado_usuario_id=user_id)
        return conn.execute(
            "SELECT p.id, p.numero, p.assunto, p.situacao, p.criado_em, p.atualizado_em, m.nome, p.sobrestado_ate "
            "FROM processos_acessos_exclusivos acesso "
            "JOIN processos p ON p.id = acesso.processo_id "
            "JOIN usuarios u ON u.id = acesso.usuario_id AND u.ativo = 1 "
            "LEFT JOIN mesas m ON m.id = p.mesa_atual_id "
            "WHERE acesso.usuario_id = ? "
            "AND NOT EXISTS(SELECT 1 FROM mesas mesa_destino "
            "WHERE mesa_destino.id = p.mesa_atual_id AND mesa_destino.setor_id = u.setor_id) "
            "ORDER BY p.atualizado_em DESC, p.id DESC",
            (user_id,)
        ).fetchall()
    finally:
        conn.close()


def buscar_processos_setor(user_id, termo, mesa_id=None):
    conn = create_connection()
    try:
        _garantir_coluna_nivel_acesso(conn)
        conn.create_function("normalizar_busca", 1, _normalizar_termo)
        return conn.execute(
            "SELECT p.id, p.numero, p.assunto, p.situacao, p.atualizado_em, m.nome, autor.nome "
            "FROM processos p "
            "JOIN usuarios operador ON operador.id = ? "
            "JOIN setores s ON s.id = p.setor_responsavel_id AND s.ativo = 1 "
            "LEFT JOIN mesas m ON m.id = p.mesa_atual_id "
            "JOIN usuarios autor ON autor.id = p.criado_por_id "
            "LEFT JOIN mesas selecionada ON selecionada.id = ? AND selecionada.setor_id = operador.setor_id "
            "WHERE operador.ativo = 1 AND (p.nivel_acesso = 'publico' OR "
            "(p.nivel_acesso = 'restrito' AND (p.setor_criacao_id = operador.setor_id OR p.mesa_atual_id = selecionada.id)) OR "
            "(p.nivel_acesso = 'privado' AND p.mesa_atual_id = selecionada.id) OR "
            "EXISTS(SELECT 1 FROM processos_acessos_exclusivos acesso "
            "WHERE acesso.processo_id = p.id AND acesso.usuario_id = operador.id)) "
            "AND (instr(normalizar_busca(p.numero), normalizar_busca(?)) > 0 "
            "OR instr(normalizar_busca(p.assunto), normalizar_busca(?)) > 0) "
            "ORDER BY p.atualizado_em DESC, p.id DESC",
            (user_id, mesa_id, termo, termo)
        ).fetchall()
    finally:
        conn.close()


def _normalizar_termo(valor):
    texto = unicodedata.normalize("NFD", str(valor or "")).casefold()
    return "".join(caractere for caractere in texto if unicodedata.category(caractere) != "Mn")


def obter_processo(user_id, processo_id, mesa_id=None):
    conn = create_connection()
    try:
        _garantir_coluna_nivel_acesso(conn)
        _garantir_tabela_historico(conn)
        processo = conn.execute(
            "SELECT p.id, p.numero, p.assunto, p.descricao, p.situacao, p.criado_em, "
            "p.atualizado_em, criador.id, criador.nome, s.nome, m.id, m.nome, p.nivel_acesso, "
            "(SELECT gerente.nome FROM usuarios gerente "
            "WHERE gerente.setor_id = p.setor_responsavel_id AND gerente.nivel_acesso = ? "
            "AND gerente.ativo = 1 ORDER BY gerente.id LIMIT 1), "
            "(SELECT gerente.cargo FROM usuarios gerente "
            "WHERE gerente.setor_id = p.setor_responsavel_id AND gerente.nivel_acesso = ? "
            "AND gerente.ativo = 1 ORDER BY gerente.id LIMIT 1), "
            "EXISTS(SELECT 1 FROM processos_acessos_exclusivos acesso "
            "WHERE acesso.processo_id = p.id AND acesso.usuario_id = operador.id), "
            "p.sobrestado_ate, p.situacao_antes_sobrestamento "
            "FROM processos p JOIN usuarios operador ON operador.id = ? "
            "JOIN usuarios criador ON criador.id = p.criado_por_id "
            "JOIN setores s ON s.id = p.setor_responsavel_id "
            "LEFT JOIN mesas m ON m.id = p.mesa_atual_id "
            "LEFT JOIN mesas selecionada ON selecionada.id = ? AND selecionada.setor_id = operador.setor_id "
            "WHERE p.id = ? AND (p.nivel_acesso = 'publico' OR "
            "(p.nivel_acesso = 'restrito' AND (p.setor_criacao_id = operador.setor_id OR p.mesa_atual_id = selecionada.id)) OR "
            "(p.nivel_acesso = 'privado' AND p.mesa_atual_id = selecionada.id) OR "
            "EXISTS(SELECT 1 FROM processos_acessos_exclusivos acesso "
            "WHERE acesso.processo_id = p.id AND acesso.usuario_id = operador.id)) "
            "AND operador.ativo = 1",
            (TIPO_GERENTE, TIPO_GERENTE, user_id, mesa_id, processo_id)
        ).fetchone()
        if processo is None:
            return None
        expirados = _finalizar_sobrestamentos_expirados(conn, processo_id=processo_id)
        if processo_id in expirados:
            processo = list(processo)
            processo[4] = expirados[processo_id]
            processo[16] = None
            processo[17] = None
            processo = tuple(processo)
        historico = conn.execute(
            "SELECT h.acao, h.descricao, h.criado_em, u.nome "
            "FROM processo_historico h JOIN usuarios u ON u.id = h.usuario_id "
            "WHERE h.processo_id = ? "
            "UNION ALL "
            "SELECT 'Tramitação', t.observacao, t.criado_em, u.nome "
            "FROM tramitacoes t JOIN usuarios u ON u.id = t.usuario_id "
            "WHERE t.processo_id = ? "
            "UNION ALL "
            "SELECT h.acao, h.descricao, h.criado_em, u.nome "
            "FROM historico h JOIN usuarios u ON u.id = h.usuario_id "
            "WHERE h.processo_id = ? "
            "ORDER BY 3 DESC",
            (processo_id, processo_id, processo_id)
        ).fetchall()
        nomes_mesas = dict(conn.execute("SELECT id, nome FROM mesas").fetchall())
        historico = [
            _normalizar_descricao_historico(evento, nomes_mesas)
            for evento in historico
        ]
        _garantir_tabela_documentos_editoriais(conn)
        documentos = conn.execute(
            "SELECT d.id, d.nome, d.tipo, d.tamanho_bytes, d.criado_em, u.nome, d.enviado_por_id, "
            "de.id, de.criado_por_id, "
            + ("EXISTS(SELECT 1 FROM assinaturas_documentos_editoriais a "
               "WHERE a.documento_editorial_id = de.id AND a.confirmada = 1) "
               if conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'assinaturas_documentos_editoriais'").fetchone()
               else "0 ")
            + "FROM documentos d JOIN usuarios u ON u.id = d.enviado_por_id "
            "LEFT JOIN documentos_editoriais de ON de.processo_id = d.processo_id AND (de.pdf_documento_id = d.id "
            "OR (de.pdf_documento_id IS NULL AND d.nome = de.nome || '.pdf' AND d.tipo = 'application/pdf')) "
            "WHERE d.processo_id = ? ORDER BY d.criado_em DESC, d.id DESC",
            (processo_id,)
        ).fetchall()
        documentos_editoriais = conn.execute(
            "SELECT d.id, d.nome, d.criado_em, d.atualizado_em, COALESCE(d.pdf_documento_id, "
            "(SELECT doc.id FROM documentos doc WHERE doc.processo_id = d.processo_id "
            "AND doc.nome = d.nome || '.pdf' AND doc.tipo = 'application/pdf' "
            "ORDER BY doc.id DESC LIMIT 1)), d.tipo_documento "
            ", d.criado_por_id, "
            + ("EXISTS(SELECT 1 FROM assinaturas_documentos_editoriais a "
               "WHERE a.documento_editorial_id = d.id AND a.confirmada = 1) "
               if conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'assinaturas_documentos_editoriais'").fetchone()
               else "0 ")
            + "AS assinada "
            "FROM documentos_editoriais d "
            "WHERE d.processo_id = ? ORDER BY d.atualizado_em DESC, d.id DESC", (processo_id,)
        ).fetchall()
        return processo, historico, documentos, documentos_editoriais
    finally:
        conn.close()


def listar_comentarios_processo(user_id, processo_id, mesa_id):
    conn = create_connection()
    try:
        _garantir_coluna_nivel_acesso(conn)
        conn.execute(
            "CREATE TABLE IF NOT EXISTS processo_comentarios ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, processo_id INTEGER NOT NULL, mesa_id INTEGER NOT NULL, "
            "usuario_id INTEGER NOT NULL, texto TEXT NOT NULL, criado_em TEXT NOT NULL DEFAULT (datetime('now')), "
            "FOREIGN KEY(processo_id) REFERENCES processos(id), FOREIGN KEY(mesa_id) REFERENCES mesas(id), "
            "FOREIGN KEY(usuario_id) REFERENCES usuarios(id))"
        )
        mesa_atual = conn.execute(
            "SELECT p.mesa_atual_id FROM processos p "
            "JOIN mesas m ON m.id = p.mesa_atual_id AND m.id = ? AND m.ativa = 1 "
            "JOIN usuarios u ON u.id = ? AND u.setor_id = m.setor_id AND u.ativo = 1 "
            "WHERE p.id = ?",
            (mesa_id, user_id, processo_id)
        ).fetchone()
        if mesa_atual is None:
            return None
        return conn.execute(
            "SELECT c.id, c.texto, c.criado_em, u.nome FROM processo_comentarios c "
            "JOIN usuarios u ON u.id = c.usuario_id "
            "WHERE c.processo_id = ? AND c.mesa_id = ? ORDER BY c.criado_em, c.id",
            (processo_id, mesa_atual[0])
        ).fetchall()
    finally:
        conn.close()


def adicionar_comentario_processo(user_id, processo_id, mesa_id, texto):
    conn = create_connection()
    try:
        _garantir_coluna_nivel_acesso(conn)
        conn.execute(
            "CREATE TABLE IF NOT EXISTS processo_comentarios ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, processo_id INTEGER NOT NULL, mesa_id INTEGER NOT NULL, "
            "usuario_id INTEGER NOT NULL, texto TEXT NOT NULL, criado_em TEXT NOT NULL DEFAULT (datetime('now')), "
            "FOREIGN KEY(processo_id) REFERENCES processos(id), FOREIGN KEY(mesa_id) REFERENCES mesas(id), "
            "FOREIGN KEY(usuario_id) REFERENCES usuarios(id))"
        )
        mesa_atual = conn.execute(
            "SELECT p.mesa_atual_id FROM processos p "
            "JOIN mesas m ON m.id = p.mesa_atual_id AND m.id = ? AND m.ativa = 1 "
            "JOIN usuarios u ON u.id = ? AND u.setor_id = m.setor_id AND u.ativo = 1 "
            "WHERE p.id = ?",
            (mesa_id, user_id, processo_id)
        ).fetchone()
        if mesa_atual is None:
            return None
        cursor = conn.execute(
            "INSERT INTO processo_comentarios (processo_id, mesa_id, usuario_id, texto) VALUES (?, ?, ?, ?)",
            (processo_id, mesa_atual[0], user_id, texto)
        )
        conn.commit()
        return cursor.lastrowid
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def atualizar_situacao_processo(user_id, processo_id, situacao, mesa_id=None):
    conn = create_connection()
    try:
        _garantir_tabela_historico(conn)
        cursor = conn.cursor()
        cursor.execute(
            "SELECT p.situacao, operador.nome FROM processos p "
            "JOIN usuarios operador ON operador.id = ? "
            "LEFT JOIN mesas selecionada ON selecionada.id = ? AND selecionada.setor_id = operador.setor_id "
            "WHERE p.id = ? AND operador.ativo = 1 AND (p.mesa_atual_id = selecionada.id OR "
            "EXISTS(SELECT 1 FROM processos_acessos_exclusivos acesso "
            "WHERE acesso.processo_id = p.id AND acesso.usuario_id = operador.id))",
            (user_id, mesa_id, processo_id)
        )
        anterior = cursor.fetchone()
        if anterior is None:
            return False
        if anterior[0] == situacao:
            return True
        cursor.execute(
            "UPDATE processos SET situacao = ?, atualizado_em = datetime('now') WHERE id = ?",
            (situacao, processo_id)
        )
        cursor.execute(
            "INSERT INTO processo_historico (processo_id, usuario_id, acao, descricao) "
            "VALUES (?, ?, 'Situação atualizada', ?)",
            (processo_id, user_id,
             f"Status alterado de '{anterior[0]}' para '{situacao}' por {anterior[1]}.")
        )
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def atualizar_nivel_acesso_processo(user_id, processo_id, mesa_id, nivel_acesso):
    conn = create_connection()
    try:
        _garantir_coluna_nivel_acesso(conn)
        _garantir_tabela_historico(conn)
        cursor = conn.cursor()
        cursor.execute(
            "SELECT p.nivel_acesso, operador.nome FROM processos p "
            "JOIN usuarios operador ON operador.id = ? AND operador.ativo = 1 "
            "JOIN mesas mesa ON mesa.id = ? AND mesa.setor_id = operador.setor_id AND mesa.ativa = 1 "
            "WHERE p.id = ? AND p.mesa_atual_id = mesa.id",
            (user_id, mesa_id, processo_id)
        )
        atual = cursor.fetchone()
        if atual is None:
            return None
        nivel_anterior, nome_usuario = atual
        if nivel_anterior == nivel_acesso:
            return nivel_anterior, False
        rotulos = {"publico": "Público", "restrito": "Restrito", "privado": "Privado"}
        cursor.execute(
            "UPDATE processos SET nivel_acesso = ?, atualizado_em = datetime('now') WHERE id = ?",
            (nivel_acesso, processo_id)
        )
        cursor.execute(
            "INSERT INTO processo_historico (processo_id, usuario_id, acao, descricao) "
            "VALUES (?, ?, 'Privacidade atualizada', ?)",
            (processo_id, user_id,
             f"Nível de acesso alterado de '{rotulos.get(nivel_anterior, nivel_anterior)}' "
             f"para '{rotulos[nivel_acesso]}' por {nome_usuario}.")
        )
        conn.commit()
        return nivel_anterior, True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def listar_usuarios_para_acesso_exclusivo(processo_id, user_id, campo, termo):
    conn = create_connection()
    try:
        _garantir_coluna_nivel_acesso(conn)
        coluna = "u.email" if campo == "email" else "u.nome"
        return conn.execute(
            "SELECT u.id, u.nome, u.email, u.cargo, u.nivel_acesso, s.nome "
            "FROM usuarios u LEFT JOIN setores s ON s.id = u.setor_id "
            f"WHERE u.ativo = 1 AND u.id != ? AND instr(lower({coluna}), lower(?)) > 0 "
            "AND NOT EXISTS(SELECT 1 FROM processos_acessos_exclusivos acesso "
            "WHERE acesso.processo_id = ? AND acesso.usuario_id = u.id) "
            "ORDER BY u.nome COLLATE NOCASE LIMIT 30",
            (user_id, termo.strip(), processo_id)
        ).fetchall()
    finally:
        conn.close()


def listar_acessos_exclusivos(processo_id):
    conn = create_connection()
    try:
        _garantir_coluna_nivel_acesso(conn)
        rows = conn.execute(
            "SELECT u.id, u.nome, u.email, u.cargo, u.nivel_acesso, s.nome, a.criado_em "
            "FROM processos_acessos_exclusivos a JOIN usuarios u ON u.id = a.usuario_id "
            "LEFT JOIN setores s ON s.id = u.setor_id "
            "WHERE a.processo_id = ? ORDER BY u.nome COLLATE NOCASE", (processo_id,)
        ).fetchall()
        return [{"usuario_id": row[0], "nome": row[1], "email": row[2], "cargo": row[3],
                 "perfil": row[4], "setor": row[5], "criado_em": row[6]} for row in rows]
    finally:
        conn.close()


def conceder_acesso_exclusivo(user_id, processo_id, mesa_id, usuario_id):
    conn = create_connection()
    try:
        _garantir_coluna_nivel_acesso(conn)
        _garantir_tabela_historico(conn)
        conn.execute("BEGIN")
        mesa = conn.execute(
            "SELECT p.numero, usuario.nome, destinatario.nome, destinatario.email, destinatario.setor_id "
            "FROM processos p JOIN usuarios usuario ON usuario.id = ? AND usuario.ativo = 1 "
            "JOIN mesas m ON m.id = ? AND m.setor_id = usuario.setor_id AND m.ativa = 1 "
            "JOIN usuarios destinatario ON destinatario.id = ? AND destinatario.ativo = 1 "
            "WHERE p.id = ? AND p.mesa_atual_id = m.id",
            (user_id, mesa_id, usuario_id, processo_id)
        ).fetchone()
        if mesa is None or usuario_id == user_id:
            return None
        if conn.execute(
            "SELECT 1 FROM processos_acessos_exclusivos WHERE processo_id = ? AND usuario_id = ?",
            (processo_id, usuario_id)
        ).fetchone():
            conn.rollback()
            return {"criado": False, "usuario": mesa[2], "email": mesa[3]}
        conn.execute(
            "INSERT INTO processos_acessos_exclusivos (processo_id, usuario_id, concedido_por_id) "
            "VALUES (?, ?, ?)", (processo_id, usuario_id, user_id)
        )
        conn.execute("UPDATE processos SET atualizado_em = datetime('now') WHERE id = ?", (processo_id,))
        conn.execute(
            "INSERT INTO processo_historico (processo_id, usuario_id, acao, descricao) VALUES (?, ?, ?, ?)",
            (processo_id, user_id, "Acesso exclusivo concedido",
             f"Acesso para edição concedido a {mesa[2]} ({mesa[3]}) por {mesa[1]}.")
        )
        conn.commit()
        return {"criado": True, "usuario": mesa[2], "email": mesa[3]}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def revogar_acesso_exclusivo(user_id, processo_id, mesa_id, usuario_id):
    conn = create_connection()
    try:
        _garantir_coluna_nivel_acesso(conn)
        _garantir_tabela_historico(conn)
        conn.execute("BEGIN")
        processo = conn.execute(
            "SELECT usuario.nome, concedido.nome, concedido.email FROM processos p "
            "JOIN usuarios usuario ON usuario.id = ? AND usuario.ativo = 1 "
            "JOIN mesas m ON m.id = ? AND m.setor_id = usuario.setor_id AND m.ativa = 1 "
            "JOIN processos_acessos_exclusivos acesso ON acesso.processo_id = p.id AND acesso.usuario_id = ? "
            "JOIN usuarios concedido ON concedido.id = acesso.usuario_id "
            "WHERE p.id = ? AND p.mesa_atual_id = m.id",
            (user_id, mesa_id, usuario_id, processo_id)
        ).fetchone()
        if processo is None:
            conn.rollback()
            return None
        conn.execute(
            "DELETE FROM processos_acessos_exclusivos WHERE processo_id = ? AND usuario_id = ?",
            (processo_id, usuario_id)
        )
        conn.execute("UPDATE processos SET atualizado_em = datetime('now') WHERE id = ?", (processo_id,))
        conn.execute(
            "INSERT INTO processo_historico (processo_id, usuario_id, acao, descricao) VALUES (?, ?, ?, ?)",
            (processo_id, user_id, "Acesso exclusivo revogado",
             f"Acesso de {processo[1]} ({processo[2]}) revogado por {processo[0]}.")
        )
        conn.commit()
        return {"usuario": processo[1], "email": processo[2]}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _normalizar_descricao_historico(evento, nomes_mesas):
    acao, descricao, criado_em, usuario = evento
    texto = descricao or ""
    if acao == "Criação":
        match = re.search(r" criado na mesa (\d+)\.?$", texto)
        if match:
            nome_mesa = nomes_mesas.get(int(match.group(1)))
            texto = texto[:match.start()] + (f" criado na mesa '{nome_mesa}'." if nome_mesa else " criado.")
    elif acao in {"Documento digital criado", "Documento digital atualizado"}:
        match = re.match(r"'(.+)' salvo como PDF no anexo #\d+\.?$", texto)
        if match:
            texto = f"PDF do documento editorial '{match.group(1)}' gerado."
    return acao, texto, criado_em, usuario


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
