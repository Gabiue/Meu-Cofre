"""Gravação segura pela IA (MCP): prévia sem persistir, backup + registro ao confirmar, e desfazer a última operação.

Prévia: `aplicar` roda numa CÓPIA EM MEMÓRIA do banco (`conn.backup`), que é descartada. Não dá pra confiar em
rollback na conexão real porque as funções do app chamam `conn.commit()` por conta própria.
"""

import hashlib
import sqlite3
from datetime import datetime

from meu_cofre import migracoes


def impressao(conn: sqlite3.Connection) -> str:
    """SHA-256 do conteúdo do banco (esquema + dados), sem a tabela `operacoes_ia`.

    shortcut: lê o dump inteiro (ok pro tamanho de um banco pessoal); a ordem das linhas segue o rowid, então é
    estável num banco sem mudanças. Mudou qualquer coisa fora do log, a impressão muda.
    """
    h = hashlib.sha256()
    for linha in conn.iterdump():
        if "operacoes_ia" in linha.split("(", 1)[0]:  # CREATE TABLE operacoes_ia (... / INSERT INTO "operacoes_ia" VALUES(...
            continue
        h.update(linha.encode())
    return h.hexdigest()


def _restaurar(conn: sqlite3.Connection, arquivo: str) -> None:
    conn.commit()
    origem = sqlite3.connect(arquivo)
    try:
        origem.backup(conn)
    finally:
        origem.close()


def gravar(conn: sqlite3.Connection, ferramenta: str, resumo, aplicar, confirmar: bool = False) -> dict:
    """`aplicar(conn)` faz as escritas com as funções do app e devolve algo serializável. `resumo` (pro registro) é um
    texto ou uma função que o monta a partir do que `aplicar` devolveu.

    Sem `confirmar`: só mostra o que aconteceria (nada é gravado). Com: backup, aplica, marca os lançamentos novos
    com `operacao_ia_id`, registra em `operacoes_ia`. Se `aplicar` falha, o banco volta ao estado do backup.
    """
    if not confirmar:
        copia = sqlite3.connect(":memory:")
        copia.row_factory = sqlite3.Row
        try:
            conn.backup(copia)
            return {"previa": True, "resultado": aplicar(copia)}
        finally:
            copia.close()

    conn.commit()
    backup = migracoes.fazer_backup(conn, migracoes.versao(conn), etiqueta="ia")
    if backup is None:
        raise RuntimeError("Gravação pela IA exige banco em arquivo (precisa do backup).")
    try:
        ultimo = conn.execute("SELECT COALESCE(MAX(id), 0) FROM lancamentos").fetchone()[0]
        resultado = aplicar(conn)
        # ids são crescentes (INTEGER PRIMARY KEY sem reaproveitar o maior), então "id > ultimo" = os novos
        cur = conn.execute("INSERT INTO operacoes_ia (criada_em, ferramenta, resumo, backup, impressao) VALUES (?, ?, ?, ?, '')",
                           (datetime.now().isoformat(timespec="seconds"), ferramenta, resumo(resultado) if callable(resumo) else resumo, str(backup)))
        conn.execute("UPDATE lancamentos SET operacao_ia_id = ? WHERE id > ?", (cur.lastrowid, ultimo))
        conn.execute("UPDATE operacoes_ia SET impressao = ? WHERE id = ?", (impressao(conn), cur.lastrowid))
        conn.commit()
    except BaseException:
        conn.rollback()
        _restaurar(conn, str(backup))  # as funções do app podem ter dado commit no meio
        backup.unlink(missing_ok=True)
        raise
    return {"operacao": cur.lastrowid, "resultado": resultado, "backup": str(backup)}


def desfazer(conn: sqlite3.Connection) -> dict:
    """Desfaz a última operação da IA restaurando o backup de antes dela, só se nada mudou no banco depois."""
    conn.commit()
    op = conn.execute("SELECT * FROM operacoes_ia WHERE desfeita = 0 ORDER BY id DESC LIMIT 1").fetchone()
    if op is None:
        raise RuntimeError("Não há operação da IA para desfazer.")
    if impressao(conn) != op["impressao"]:
        raise RuntimeError("O banco mudou depois da operação da IA; desfaça pelo app.")
    _restaurar(conn, op["backup"])
    # o backup é de antes da operação e não a tem: devolve a linha, agora como desfeita
    conn.execute(
        "INSERT INTO operacoes_ia (id, criada_em, ferramenta, resumo, backup, impressao, desfeita) VALUES (?, ?, ?, ?, ?, ?, 1)",
        (op["id"], op["criada_em"], op["ferramenta"], op["resumo"], op["backup"], op["impressao"]),
    )
    conn.commit()
    return {"desfeita": op["id"], "ferramenta": op["ferramenta"], "resumo": op["resumo"]}


def operacoes(conn: sqlite3.Connection, n: int = 20) -> list[dict]:
    linhas = conn.execute(
        "SELECT id, criada_em, ferramenta, resumo, desfeita FROM operacoes_ia ORDER BY id DESC LIMIT ?", (n,)
    ).fetchall()
    return [{**dict(r), "desfeita": bool(r["desfeita"])} for r in linhas]
