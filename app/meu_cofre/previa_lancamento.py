"""Consultas para repetir um lançamento e antever seu efeito, sem escrever no banco."""

import sqlite3
from datetime import date

from meu_cofre import cadastros, faturas, lancamentos


def repetiveis(conn: sqlite3.Connection, hoje: date, entrada: bool) -> list[dict]:
    """Só compras completas e movimentos simples em contas ativas. Nunca repetir uma parcela avulsa."""
    linhas = conn.execute(
        """
        SELECT l.descricao, l.conta_id, ct.nome AS conta, ct.final, l.metodo, c.nome AS categoria,
               c.id AS categoria_id, l.grupo_parcelas, l.parcela_total, ABS(l.valor_centavos) AS valor
        FROM lancamentos l JOIN contas ct ON ct.id = l.conta_id
        LEFT JOIN categorias c ON c.id = l.categoria_id AND c.ativa = 1
        WHERE l.data <= ? AND l.status = 'realizado' AND (l.valor_centavos > 0) = ? AND ct.ativa = 1
          AND l.transferencia_id IS NULL AND l.recorrente_id IS NULL
          AND (l.grupo_parcelas IS NULL OR l.parcela_atual = 1)
          AND l.valor_centavos <> 0 AND l.descricao <> ''
          AND ((ct.tipo = 'corrente' AND l.metodo IN ('pix', 'debito', 'boleto'))
               OR (ct.tipo = 'cartao' AND l.metodo = 'cartao')
               OR (ct.tipo = 'dinheiro' AND l.metodo = 'dinheiro'))
        ORDER BY l.id DESC
        """, (hoje.isoformat(), entrada),
    )
    recentes = []
    vistas = set()
    for linha in linhas:
        item = dict(linha)
        chave = lancamentos.normalizar(item["descricao"])
        if not chave or chave in vistas:
            continue
        if item["grupo_parcelas"]:
            n, total = conn.execute(
                "SELECT COUNT(*), -SUM(valor_centavos) FROM lancamentos WHERE grupo_parcelas = ?",
                (item["grupo_parcelas"],),
            ).fetchone()
            if n != item["parcela_total"] or total <= 0:
                continue
            item["valor"] = total
        recentes.append(item)
        vistas.add(chave)
        if len(recentes) == 4:
            break
    return recentes


def historico_categoria(conn: sqlite3.Connection, categoria_id: int, dia: date) -> tuple[int, int | None]:
    """Acumulado no mês escolhido e média dos três meses anteriores com movimento na categoria."""
    inicio = dia.replace(day=1)
    meses = dict(conn.execute(
        """SELECT substr(l.data, 1, 7), SUM(ABS(l.valor_centavos))
           FROM lancamentos l JOIN categorias c ON c.id = l.categoria_id
           WHERE l.categoria_id = ? AND l.data >= ? AND l.data < ? AND l.status = 'realizado'
             AND (l.valor_centavos > 0) = (c.tipo = 'receita') AND l.transferencia_id IS NULL
           GROUP BY substr(l.data, 1, 7)""",
        (categoria_id, lancamentos.somar_meses(inicio, -3).isoformat(), lancamentos.somar_meses(inicio, 1).isoformat()),
    ))
    atual = meses.pop(inicio.strftime("%Y-%m"), 0)
    return atual, round(sum(meses.values()) / len(meses)) if meses else None


def previa_fatura(conn: sqlite3.Connection, cartao_id: int, dia: date, valor: int, parcelas: int) -> tuple[int, dict[str, int]]:
    """Total da fatura e impacto por vencimento. Estorno entra com valor negativo."""
    cartao = cadastros.obter_conta(conn, cartao_id)
    regra = cartao["dia_fechamento"], cartao["dia_vencimento"]
    impacto = {}
    for i, parte in enumerate(lancamentos.dividir_em_parcelas(valor, parcelas)):
        ref = faturas.referencia_da_compra(lancamentos.somar_meses(dia, i), *regra)
        impacto[ref] = impacto.get(ref, 0) + parte
    inicio, fim = faturas.periodo(next(iter(impacto)), *regra)
    total = conn.execute(
        """SELECT -COALESCE(SUM(l.valor_centavos), 0) FROM lancamentos l
           LEFT JOIN categorias c ON c.id = l.categoria_id
           WHERE l.conta_id = ? AND l.data >= ? AND l.data < ?
             AND COALESCE(c.tipo, '') <> 'transferencia' AND COALESCE(l.metodo, '') <> 'transferencia'""",
        (cartao_id, inicio.isoformat(), fim.isoformat()),
    ).fetchone()[0]
    return total, impacto
