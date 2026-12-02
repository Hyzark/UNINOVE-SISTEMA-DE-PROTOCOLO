import sqlite3

from database import create_connection


def _record(conn, user_id, sector_id, mesa_id, action, detail, process_id=None):
    conn.execute(
        "INSERT INTO marcadores_historico "
        "(usuario_id, setor_id, mesa_id, processo_id, acao, descricao) VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, sector_id, mesa_id, process_id, action, detail),
    )


def listar_marcadores(mesa_id):
    conn = create_connection()
    try:
        conn.commit()
        rows = conn.execute(
            "SELECT id, nome, icone, cor, descricao FROM marcadores "
            "WHERE mesa_id = ? ORDER BY nome COLLATE NOCASE", (mesa_id,)
        ).fetchall()
        return _markers(rows)
    finally:
        conn.close()


def salvar_marcador(user_id, sector_id, mesa_id, name, icon, color, description, marker_id=None):
    conn = create_connection()
    try:
        duplicate = conn.execute(
            "SELECT id FROM marcadores WHERE mesa_id = ? AND nome = ? COLLATE NOCASE "
            "AND id != COALESCE(?, -1)",
            (mesa_id, name, marker_id),
        ).fetchone()
        if duplicate:
            return None
        if marker_id is None:
            cursor = conn.execute(
                "INSERT INTO marcadores (mesa_id, nome, icone, cor, descricao) VALUES (?, ?, ?, ?, ?)",
                (mesa_id, name, icon, color, description),
            )
            marker_id = cursor.lastrowid
            action = "Marcador criado"
            detail = f"Marcador “{name}” criado."
        else:
            current = conn.execute(
                "SELECT nome FROM marcadores WHERE id = ? AND mesa_id = ?", (marker_id, mesa_id)
            ).fetchone()
            if current is None:
                return False
            conn.execute(
                "UPDATE marcadores SET nome = ?, icone = ?, cor = ?, descricao = ? "
                "WHERE id = ? AND mesa_id = ?",
                (name, icon, color, description, marker_id, mesa_id),
            )
            action = "Marcador editado"
            detail = f"Marcador “{current[0]}” atualizado para “{name}”."
        _record(conn, user_id, sector_id, mesa_id, action, detail)
        conn.commit()
        return marker_id
    except sqlite3.IntegrityError:
        conn.rollback()
        return None
    finally:
        conn.close()


def excluir_marcador(user_id, sector_id, mesa_id, marker_id):
    conn = create_connection()
    try:
        marker = conn.execute(
            "SELECT nome FROM marcadores WHERE id = ? AND mesa_id = ?", (marker_id, mesa_id)
        ).fetchone()
        if marker is None:
            return False
        linked = conn.execute(
            "SELECT p.id, p.numero FROM processo_marcadores pm "
            "JOIN processos p ON p.id = pm.processo_id "
            "WHERE pm.marcador_id = ? AND p.mesa_atual_id = ? AND p.setor_responsavel_id = ?",
            (marker_id, mesa_id, sector_id),
        ).fetchall()
        conn.execute("DELETE FROM processo_marcadores WHERE marcador_id = ?", (marker_id,))
        conn.execute("DELETE FROM marcadores WHERE id = ?", (marker_id,))
        _record(conn, user_id, sector_id, mesa_id, "Marcador excluído", f"Marcador “{marker[0]}” excluído.")
        for process_id, number in linked:
            _record(conn, user_id, sector_id, mesa_id, "Marcador removido", f"Marcador “{marker[0]}” removido do processo {number}.", process_id)
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def listar_processos_marcadores(user_id, mesa_id):
    conn = create_connection()
    try:
        conn.commit()
        rows = conn.execute(
            "SELECT p.id, p.numero, p.assunto, p.situacao FROM processos p "
            "JOIN usuarios u ON u.id = ? AND u.setor_id = p.setor_responsavel_id "
            "WHERE u.ativo = 1 AND p.mesa_atual_id = ? ORDER BY p.criado_em DESC, p.id DESC",
            (user_id, mesa_id)
        ).fetchall()
        result = []
        for process_id, number, subject, status in rows:
            markers = conn.execute(
                "SELECT m.id, m.nome, m.icone, m.cor, m.descricao "
                "FROM processo_marcadores pm JOIN marcadores m ON m.id = pm.marcador_id "
                "WHERE pm.processo_id = ? ORDER BY m.nome COLLATE NOCASE", (process_id,)
            ).fetchall()
            result.append({"id": process_id, "numero": number, "assunto": subject,
                           "situacao": status, "marcadores": _markers(markers)})
        return result
    finally:
        conn.close()


def listar_marcadores_dos_processos(process_ids):
    if not process_ids:
        return {}
    conn = create_connection()
    try:
        rows = conn.execute(
            f"SELECT pm.processo_id, m.id, m.nome, m.cor FROM processo_marcadores pm "
            f"JOIN marcadores m ON m.id = pm.marcador_id "
            f"JOIN processos p ON p.id = pm.processo_id AND m.mesa_id = p.mesa_atual_id "
            f"WHERE pm.processo_id IN ({','.join('?' for _ in process_ids)})",
            process_ids,
        ).fetchall()
        result = {}
        for process_id, marker_id, name, color in rows:
            result.setdefault(process_id, []).append({"id": marker_id, "nome": name, "cor": color})
        return result
    finally:
        conn.close()


def _markers(rows):
    return [{"id": row[0], "nome": row[1], "icone": row[2], "cor": row[3], "descricao": row[4]}
            for row in rows]


def atualizar_marcadores_processo(user_id, sector_id, process_id, marker_ids):
    conn = create_connection()
    try:
        process = conn.execute(
            "SELECT numero, mesa_atual_id FROM processos WHERE id = ? AND setor_responsavel_id = ?",
            (process_id, sector_id),
        ).fetchone()
        if process is None:
            return None
        mesa_id = process[1]
        if mesa_id is None:
            return None
        unique_ids = list(dict.fromkeys(marker_ids))
        valid = conn.execute(
            f"SELECT id, nome FROM marcadores WHERE mesa_id = ? AND id IN ({','.join('?' for _ in unique_ids)})"
            if unique_ids else "SELECT id, nome FROM marcadores WHERE mesa_id = ? AND 0",
            [mesa_id, *unique_ids]
        ).fetchall()
        if len(valid) != len(unique_ids):
            return False
        previous = {row[0] for row in conn.execute(
            "SELECT pm.marcador_id FROM processo_marcadores pm "
            "JOIN marcadores m ON m.id = pm.marcador_id AND m.mesa_id = ? "
            "WHERE pm.processo_id = ?", (mesa_id, process_id)
        )}
        selected = set(unique_ids)
        conn.execute(
            "DELETE FROM processo_marcadores WHERE processo_id = ? AND marcador_id IN "
            "(SELECT id FROM marcadores WHERE mesa_id = ?)", (process_id, mesa_id)
        )
        conn.executemany(
            "INSERT INTO processo_marcadores (processo_id, marcador_id) VALUES (?, ?)",
            [(process_id, marker_id) for marker_id in unique_ids],
        )
        marker_names = {row[0]: row[1] for row in valid}
        for marker_id in selected - previous:
            detail = f"Marcador “{marker_names[marker_id]}” aplicado ao processo {process[0]}."
            _record(conn, user_id, sector_id, mesa_id, "Marcador aplicado", detail, process_id)
        for marker_id in previous - selected:
            old = conn.execute("SELECT nome FROM marcadores WHERE id = ?", (marker_id,)).fetchone()
            detail = f"Marcador “{old[0] if old else 'removido'}” removido do processo {process[0]}."
            _record(conn, user_id, sector_id, mesa_id, "Marcador removido", detail, process_id)
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def listar_historico_marcadores(user_id, mesa_id):
    conn = create_connection()
    try:
        conn.commit()
        return conn.execute(
            "SELECT h.criado_em, h.acao, h.descricao, u.nome, p.numero "
            "FROM marcadores_historico h JOIN usuarios u ON u.id = h.usuario_id "
            "LEFT JOIN processos p ON p.id = h.processo_id "
            "JOIN usuarios atual ON atual.id = ? AND atual.setor_id = h.setor_id "
            "WHERE atual.ativo = 1 AND h.mesa_id = ? ORDER BY h.id DESC LIMIT 40",
            (user_id, mesa_id)
        ).fetchall()
    finally:
        conn.close()


def listar_marcadores_processo(user_id, process_id):
    conn = create_connection()
    try:
        process = conn.execute(
            "SELECT p.mesa_atual_id FROM processos p JOIN usuarios u "
            "ON u.id = ? AND u.setor_id = p.setor_responsavel_id "
            "WHERE p.id = ? AND u.ativo = 1", (user_id, process_id)
        ).fetchone()
        if not process:
            return None
        mesa_id = process[0]
        rows = conn.execute(
            "SELECT m.id, m.nome, m.cor FROM processo_marcadores pm "
            "JOIN marcadores m ON m.id = pm.marcador_id "
            "WHERE pm.processo_id = ? AND m.mesa_id = ? ORDER BY m.nome",
            (process_id, mesa_id),
        ).fetchall()
        options = conn.execute(
            "SELECT id, nome, icone, cor, descricao FROM marcadores "
            "WHERE mesa_id = ? ORDER BY nome COLLATE NOCASE", (mesa_id,)
        ).fetchall()
        history = conn.execute(
            "SELECT h.criado_em, h.acao, h.descricao, u.nome "
            "FROM marcadores_historico h JOIN usuarios u ON u.id = h.usuario_id "
            "WHERE h.processo_id = ? AND h.mesa_id = ? ORDER BY h.id DESC",
            (process_id, mesa_id),
        ).fetchall()
        conn.commit()
        return {
            "marcadores": [{"id": row[0], "nome": row[1], "cor": row[2]} for row in rows],
            "opcoes": _markers(options),
            "historico": [{"criado_em": row[0], "acao": row[1], "descricao": row[2], "usuario": row[3]} for row in history],
        }
    finally:
        conn.close()
