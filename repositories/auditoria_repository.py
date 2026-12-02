from database import create_connection


ACOES_CADASTRO = {
    "setores": "Setor criado",
    "usuarios": "Usuário cadastrado",
}


def registrar_evento_cadastro(conn, admin_id, acao, descricao):
    conn.execute(
        "INSERT INTO historico (processo_id, usuario_id, acao, descricao) VALUES (NULL, ?, ?, ?)",
        (admin_id, acao, descricao)
    )


def listar_historico_cadastros(tipo):
    acao = ACOES_CADASTRO[tipo]
    conn = create_connection()
    try:
        conn.commit()
        return conn.execute(
            "SELECT h.id, h.acao, h.descricao, h.criado_em, u.nome "
            "FROM historico h JOIN usuarios u ON u.id = h.usuario_id "
            "WHERE h.processo_id IS NULL AND h.acao = ? "
            "ORDER BY h.criado_em DESC, h.id DESC",
            (acao,)
        ).fetchall()
    finally:
        conn.close()
