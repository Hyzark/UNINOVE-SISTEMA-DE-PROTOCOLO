from database import create_connection

def get_usuario_by_email(email):
    conn = create_connection()
    cursor = conn.cursor()
    
    cursor.execute(
    "SELECT id, nome, email, senha FROM usuarios WHERE Email = ? AND ativo = 1",
    (email,)
    )
    usuario = cursor.fetchone()
    
    conn.close()
    return usuario 

def get_usuario_by_id(user_id):
    conn = create_connection()
    cursor = conn.cursor()
    
    cursor.execute(
    "SELECT id, nome, email, nivel_acesso FROM usuarios WHERE id = ?",
    (user_id,)
    )
    usuario = cursor.fetchone()
    
    conn.close()
    return usuario 

def registrar_primeiro_login(user_id):
    conn = create_connection()
    try:
        cursor = conn.execute(
            "UPDATE usuarios SET primeiro_login_em = datetime('now') "
            "WHERE id = ? AND ativo = 1 AND primeiro_login_em IS NULL",
            (user_id,)
        )
        conn.commit()
        return cursor.rowcount == 1
    finally:
        conn.close()

def obter_hash_senha(user_id):
    conn = create_connection()
    try:
        row = conn.execute(
            "SELECT senha FROM usuarios WHERE id = ? AND ativo = 1", (user_id,)
        ).fetchone()
        return row[0] if row else None
    finally:
        conn.close()

def atualizar_hash_senha(user_id, hash_anterior, hash_novo):
    conn = create_connection()
    try:
        cursor = conn.execute(
            "UPDATE usuarios SET senha = ? WHERE id = ? AND senha = ? AND ativo = 1",
            (hash_novo, user_id, hash_anterior)
        )
        conn.commit()
        return cursor.rowcount == 1
    finally:
        conn.close()

def get_painel_usuario(user_id):
    conn = create_connection()
    try:
        usuario = conn.execute(
            "SELECT u.id, u.nome, u.email, u.nivel_acesso, s.id, s.nome "
            "FROM usuarios u LEFT JOIN setores s ON s.id = u.setor_id "
            "WHERE u.id = ? AND u.ativo = 1", (user_id,)
        ).fetchone()
        if usuario is None:
            return None
        mesas = []
        if usuario[3] in (1, 2, 3) and usuario[4] is not None:
            mesas = conn.execute(
                "SELECT id, nome FROM mesas WHERE setor_id = ? AND ativa = 1 ORDER BY nome",
                (usuario[4],)
            ).fetchall()
        return usuario, [{"id": mesa[0], "nome": mesa[1]} for mesa in mesas]
    finally:
        conn.close()
