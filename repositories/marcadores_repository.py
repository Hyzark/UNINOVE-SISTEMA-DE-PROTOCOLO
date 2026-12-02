import sqlite3
import threading

from database import create_connection, schema_ready

_SCHEMA_LOCK = threading.Lock()

def _garantir_tabelas(conn):
    if schema_ready():
        return
    with _SCHEMA_LOCK:
        _garantir_tabelas_sem_lock(conn)


def _garantir_tabelas_sem_lock(conn):
    conn.execute(
        "CREATE TABLE IF NOT EXISTS marcadores ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, mesa_id INTEGER NOT NULL, "
        "nome TEXT NOT NULL, cor TEXT NOT NULL DEFAULT '#888888', "
        "UNIQUE(mesa_id, nome), "
        "FOREIGN KEY(mesa_id) REFERENCES mesas(id))"
    )
    columns = {column[1] for column in conn.execute("PRAGMA table_info(marcadores)")}
    if "icone" not in columns:
        conn.execute("ALTER TABLE marcadores ADD COLUMN icone TEXT NOT NULL DEFAULT '📌'")
    if "descricao" not in columns:
        conn.execute("ALTER TABLE marcadores ADD COLUMN descricao TEXT NOT NULL DEFAULT ''")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS processo_marcadores ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, processo_id INTEGER NOT NULL, "
        "marcador_id INTEGER NOT NULL, UNIQUE(processo_id, marcador_id), "
        "FOREIGN KEY(processo_id) REFERENCES processos(id) ON DELETE CASCADE, "
        "FOREIGN KEY(marcador_id) REFERENCES marcadores(id) ON DELETE CASCADE)"
    )
    conn.execute(
        "CREATE TABLE IF NOT EXISTS marcadores_historico ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, usuario_id INTEGER NOT NULL, "
        "setor_id INTEGER NOT NULL, mesa_id INTEGER, processo_id INTEGER, acao TEXT NOT NULL, "
        "descricao TEXT NOT NULL, criado_em TEXT NOT NULL DEFAULT (datetime('now')), "
        "FOREIGN KEY(usuario_id) REFERENCES usuarios(id), "
        "FOREIGN KEY(mesa_id) REFERENCES mesas(id), "
        "FOREIGN KEY(processo_id) REFERENCES processos(id))"
    )

    if "mesa_id" not in {column[1] for column in conn.execute("PRAGMA table_info(marcadores)")}:
        _migrar_marcadores_por_mesa(conn)
    if "mesa_id" not in {column[1] for column in conn.execute("PRAGMA table_info(marcadores_historico)")}:
        _migrar_historico_por_mesa(conn)


def _migrar_marcadores_por_mesa(conn):
    conn.commit()
    conn.execute("PRAGMA foreign_keys = OFF")
    try:
        conn.execute("BEGIN IMMEDIATE")
        if "mesa_id" in {column[1] for column in conn.execute("PRAGMA table_info(marcadores)")}:
            conn.rollback()
            return
        mesas = conn.execute("SELECT id, setor_id FROM mesas ORDER BY id").fetchall()
        if not mesas:
            conn.rollback()
            return
        markers = conn.execute("SELECT id, nome, cor, icone, descricao FROM marcadores ORDER BY id").fetchall()
        links = conn.execute(
            "SELECT pm.id, pm.processo_id, pm.marcador_id, p.mesa_atual_id, p.setor_responsavel_id "
            "FROM processo_marcadores pm JOIN processos p ON p.id = pm.processo_id ORDER BY pm.id"
        ).fetchall()
        legacy_events = conn.execute(
            "SELECT setor_id, processo_id, acao, descricao FROM marcadores_historico"
        ).fetchall()
        process_mesas = dict(conn.execute("SELECT id, mesa_atual_id FROM processos").fetchall())
        mesas_by_sector = {}
        for mesa_id, sector_id in mesas:
            mesas_by_sector.setdefault(sector_id, []).append(mesa_id)

        targets = {marker[0]: set() for marker in markers}
        link_mesas = {}
        for link_id, process_id, marker_id, mesa_id, sector_id in links:
            if mesa_id is None:
                sector_mesas = mesas_by_sector.get(sector_id, [])
                mesa_id = sector_mesas[0] if sector_mesas else mesas[0][0]
            link_mesas[link_id] = mesa_id
            targets.setdefault(marker_id, set()).add(mesa_id)
        for marker_id, name, _, _, _ in markers:
            marker_prefix = f"Marcador “{name}”"
            for _, process_id, action, detail in legacy_events:
                if action not in ("Marcador aplicado", "Marcador removido") or marker_prefix not in (detail or ""):
                    continue
                linked_mesa = process_mesas.get(process_id) if process_id is not None else None
                if linked_mesa is not None:
                    targets[marker_id].add(linked_mesa)
            if targets[marker_id]:
                continue
            for sector_id, process_id, _, detail in legacy_events:
                if marker_prefix in (detail or ""):
                    process_mesa = process_mesas.get(process_id) if process_id is not None else None
                    sector_mesas = mesas_by_sector.get(sector_id, [])
                    if process_mesa is not None:
                        targets[marker_id].add(process_mesa)
                    elif sector_mesas:
                        targets[marker_id].add(sector_mesas[0])
            if not targets[marker_id]:
                targets[marker_id].add(mesas[0][0])

        conn.execute(
            "CREATE TABLE marcadores_por_mesa_new ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, mesa_id INTEGER NOT NULL, "
            "nome TEXT NOT NULL, cor TEXT NOT NULL DEFAULT '#888888', "
            "icone TEXT NOT NULL DEFAULT '📌', descricao TEXT NOT NULL DEFAULT '', "
            "UNIQUE(mesa_id, nome), "
            "FOREIGN KEY(mesa_id) REFERENCES mesas(id))"
        )
        marker_map = {}
        next_marker_id = max((marker[0] for marker in markers), default=0) + 1
        for marker_id, name, color, icon, description in markers:
            for index, mesa_id in enumerate(sorted(targets[marker_id])):
                new_id = marker_id if index == 0 else next_marker_id
                if index:
                    next_marker_id += 1
                conn.execute(
                    "INSERT INTO marcadores_por_mesa_new "
                    "(id, mesa_id, nome, cor, icone, descricao) VALUES (?, ?, ?, ?, ?, ?)",
                    (new_id, mesa_id, name, color, icon, description),
                )
                marker_map[(marker_id, mesa_id)] = new_id

        conn.execute(
            "CREATE TABLE processo_marcadores_por_mesa_new ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, processo_id INTEGER NOT NULL, "
            "marcador_id INTEGER NOT NULL, UNIQUE(processo_id, marcador_id), "
            "FOREIGN KEY(processo_id) REFERENCES processos(id) ON DELETE CASCADE, "
            "FOREIGN KEY(marcador_id) REFERENCES marcadores(id) ON DELETE CASCADE)"
        )
        for link_id, process_id, marker_id, _, _ in links:
            new_marker_id = marker_map.get((marker_id, link_mesas[link_id]))
            if new_marker_id is not None:
                conn.execute(
                    "INSERT INTO processo_marcadores_por_mesa_new "
                    "(id, processo_id, marcador_id) VALUES (?, ?, ?)",
                    (link_id, process_id, new_marker_id),
                )

        conn.execute("DROP TABLE processo_marcadores")
        conn.execute("DROP TABLE marcadores")
        conn.execute("ALTER TABLE marcadores_por_mesa_new RENAME TO marcadores")
        conn.execute("ALTER TABLE processo_marcadores_por_mesa_new RENAME TO processo_marcadores")
        conn.execute("CREATE INDEX IF NOT EXISTS ix_marcadores_mesa ON marcadores(mesa_id)")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.execute("PRAGMA foreign_keys = ON")


def _migrar_historico_por_mesa(conn):
    conn.commit()
    conn.execute("PRAGMA foreign_keys = OFF")
    try:
        conn.execute("BEGIN IMMEDIATE")
        if "mesa_id" in {column[1] for column in conn.execute("PRAGMA table_info(marcadores_historico)")}:
            conn.rollback()
            return
        mesas = conn.execute("SELECT id, setor_id FROM mesas ORDER BY id").fetchall()
        mesas_by_sector = {}
        for mesa_id, sector_id in mesas:
            mesas_by_sector.setdefault(sector_id, []).append(mesa_id)
        history = conn.execute(
            "SELECT id, usuario_id, setor_id, processo_id, acao, descricao, criado_em "
            "FROM marcadores_historico ORDER BY id"
        ).fetchall()
        process_mesas = dict(conn.execute("SELECT id, mesa_atual_id FROM processos").fetchall())
        conn.execute(
            "CREATE TABLE marcadores_historico_por_mesa_new ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, usuario_id INTEGER NOT NULL, "
            "setor_id INTEGER NOT NULL, mesa_id INTEGER, processo_id INTEGER, "
            "acao TEXT NOT NULL, descricao TEXT NOT NULL, "
            "criado_em TEXT NOT NULL DEFAULT (datetime('now')), "
            "FOREIGN KEY(usuario_id) REFERENCES usuarios(id), "
            "FOREIGN KEY(mesa_id) REFERENCES mesas(id), "
            "FOREIGN KEY(processo_id) REFERENCES processos(id))"
        )
        next_id = max((event[0] for event in history), default=0) + 1
        for event_id, user_id, sector_id, process_id, action, detail, created_at in history:
            process_mesa = process_mesas.get(process_id) if process_id is not None else None
            sector_mesas = mesas_by_sector.get(sector_id, [])
            event_mesas = [process_mesa] if process_mesa is not None else sector_mesas[:1]
            if not event_mesas:
                event_mesas = [None]
            for index, mesa_id in enumerate(event_mesas):
                new_id = event_id if index == 0 else next_id
                if index:
                    next_id += 1
                conn.execute(
                    "INSERT INTO marcadores_historico_por_mesa_new "
                    "(id, usuario_id, setor_id, mesa_id, processo_id, acao, descricao, criado_em) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (new_id, user_id, sector_id, mesa_id, process_id, action, detail, created_at),
                )
        conn.execute("DROP TABLE marcadores_historico")
        conn.execute("ALTER TABLE marcadores_historico_por_mesa_new RENAME TO marcadores_historico")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.execute("PRAGMA foreign_keys = ON")


def _record(conn, user_id, sector_id, mesa_id, action, detail, process_id=None):
    conn.execute(
        "INSERT INTO marcadores_historico "
        "(usuario_id, setor_id, mesa_id, processo_id, acao, descricao) VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, sector_id, mesa_id, process_id, action, detail),
    )


def listar_marcadores(mesa_id):
    conn = create_connection()
    try:
        _garantir_tabelas(conn)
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
        _garantir_tabelas(conn)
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
        _garantir_tabelas(conn)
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
        _garantir_tabelas(conn)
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
        _garantir_tabelas(conn)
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
        _garantir_tabelas(conn)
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
        _garantir_tabelas(conn)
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
        _garantir_tabelas(conn)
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
