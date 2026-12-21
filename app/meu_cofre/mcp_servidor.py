"""Servidor MCP local (stdio): consultas só de leitura ao banco do meu-cofre, pra IA responder com as funções do app.

As consultas abrem o banco com `mode=ro`; as gravações (`_banco_rw`) só passam por `gravacao_ia`. Nenhuma migra: se o banco
não existe ou é de outra versão, falha pedindo pra abrir o app.
Dinheiro sai como {"centavos": int, "brl": "R$ 1.234,56"}; negativo = saída. Datas em ISO.
"""

import functools
import sqlite3
from contextlib import contextmanager
from datetime import date
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from meu_cofre import (
    cadastros, config, faturas as mod_faturas, gravacao_ia, importar_ofx, importar_pdf_caixa, investimentos, lancamentos as lanc,
    migracoes, relatorios, renda_variavel,
)

mcp = MCPServer("meu-cofre")


def _ferramenta(fn):
    """Registra `fn` no servidor. O SDK só mostra ao cliente a mensagem de `ToolError` (o resto vira um genérico
    "Error executing tool"), então os erros de validação do app viram `ToolError` com a mesma mensagem. Chamar `fn`
    direto continua levantando o erro original."""
    @functools.wraps(fn)
    def com_mensagem(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except (ValueError, RuntimeError) as e:
            raise ToolError(str(e)) from e

    mcp.tool()(com_mensagem)
    return fn


@contextmanager
def _conexao(escrita: bool):
    """Conexão sem criar nem migrar o banco: somente leitura, ou leitura e escrita (só pra `gravacao_ia`)."""
    caminho = config.caminho_banco()
    if not caminho.is_file():
        raise RuntimeError(f"Banco não encontrado em {caminho}. Abra o app do meu-cofre primeiro (ou ajuste MEU_COFRE_DB).")
    conn = sqlite3.connect(caminho if escrita else f"file:{caminho}?mode=ro", uri=not escrita)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        if (v := migracoes.versao(conn)) != migracoes.ULTIMA_VERSAO:
            raise RuntimeError(
                f"O banco é da versão {v} e este servidor espera a {migracoes.ULTIMA_VERSAO}: "
                "abra o app desta versão primeiro para migrar."
            )
        yield conn
    finally:
        conn.close()


def _banco():
    """Conexão somente leitura."""
    return _conexao(False)


def _banco_rw():
    """Conexão de escrita. Use só através de `gravacao_ia.gravar` / `desfazer`."""
    return _conexao(True)


def _din(centavos: int | None) -> dict | None:
    return None if centavos is None else {"centavos": centavos, "brl": lanc.formatar_brl(centavos)}


def _iso(d) -> str | None:
    return d.date().isoformat() if hasattr(d, "date") else (d.isoformat() if d else None)


def _mes(ano: int | None, mes: int | None, hoje: date) -> tuple[int, int]:
    return ano or hoje.year, mes or hoje.month


def _por_nome(linhas, nome: str) -> int | None:
    """Id da linha cujo nome bate, sem distinguir maiúsculas nem acentos ("salario" acha "Salário")."""
    alvo = lanc.normalizar(nome)
    return next((r["id"] for r in linhas if lanc.normalizar(r["nome"]) == alvo), None)


def _id_da_conta(conn: sqlite3.Connection, nome: str) -> int:
    if (id_ := _por_nome(conn.execute("SELECT id, nome FROM contas"), nome)) is None:
        raise ValueError(f"Conta '{nome}' não existe. Use a ferramenta `contas` pra ver os nomes.")
    return id_


def _id_da_categoria(conn: sqlite3.Connection, nome: str) -> int:
    if (id_ := _por_nome(conn.execute("SELECT id, nome FROM categorias WHERE ativa = 1"), nome)) is None:
        nomes = ", ".join(c["nome"] for c in lanc.listar_categorias(conn))
        raise ValueError(f"Categoria '{nome}' não existe. Categorias ativas: {nomes}.")
    return id_


@_ferramenta
def contas() -> list[dict]:
    """Contas ativas com tipo e saldo de hoje. Cartão de crédito mostra a dívida em aberto (positiva, parcelas futuras
    incluídas); as demais mostram o saldo (negativo = no vermelho)."""
    hoje = date.today()
    with _banco() as conn:
        df = cadastros.contas_df(conn)
        return [
            {
                "id": int(r.id), "nome": r.nome, "tipo": r.tipo, "banco": r.banco,
                **(
                    {"divida": _din(cadastros.divida_do_cartao(conn, int(r.id)))}
                    if r.tipo == "cartao"
                    else {"saldo": _din(cadastros.saldo_da_conta(conn, int(r.id), hoje))}
                ),
            }
            for r in df[df["ativa"]].itertuples()
        ]


@_ferramenta
def resumo_do_mes(ano: int | None = None, mes: int | None = None) -> dict:
    """Panorama do mês (padrão: o mês de hoje). `em_conta`, `devo` (limite usado nos cartões) e `livre_ate_fim_do_mes`
    são sempre os de hoje. `entradas`/`saidas` do mês excluem transferências (saídas em valor positivo); `sobra` =
    entradas - saídas. `projecao_fim_do_mes` é o saldo de conta previsto com o que já está lançado."""
    hoje = date.today()
    ano, mes = _mes(ano, mes, hoje)
    with _banco() as conn:
        r = relatorios.resumo_mes(conn, ano, mes)
        return {
            "mes": f"{ano:04d}-{mes:02d}",
            "em_conta": _din(relatorios.em_conta(conn, hoje)),
            "devo": _din(relatorios.devo(conn)),
            "livre_ate_fim_do_mes": _din(relatorios.livre_ate_fim_do_mes(conn, hoje)),
            "entradas": _din(r.entradas),
            "saidas": _din(r.saidas),
            "sobra": _din(r.sobra),
            "taxa_poupanca": r.taxa_poupanca,
            "projecao_fim_do_mes": _din(relatorios.projecao_fim_do_mes(conn, hoje)),
        }


@_ferramenta
def lancamentos(inicio: str, fim: str, conta: str | None = None, texto: str | None = None, limite: int = 500) -> dict:
    """Lançamentos entre `inicio` e `fim` (AAAA-MM-DD, inclusive), do mais recente ao mais antigo. `conta`: nome exato
    da conta (opcional). `texto`: trecho da descrição, sem distinguir maiúsculas nem acentos (opcional). Valor
    negativo = saída, positivo = entrada. Devolve `total` encontrado e até `limite` itens em `itens`."""
    with _banco() as conn:
        conta_id = _id_da_conta(conn, conta) if conta else None
        df = lanc.listar(conn, date.fromisoformat(inicio), date.fromisoformat(fim), conta_id)
    if texto:
        alvo = lanc.normalizar(texto)
        df = df[df["descricao"].map(lambda d: alvo in lanc.normalizar(d))]
    itens = [
        {
            "id": int(r.id), "data": _iso(r.data), "conta": r.conta, "descricao": r.descricao,
            "categoria": r.categoria, "valor": _din(int(r.valor_centavos)), "status": r.status,
            "conferido": bool(r.conferido), "origem": r.origem,
        }
        for r in df.head(limite).itertuples()
    ]
    return {"total": len(df), "itens": itens}


@_ferramenta
def gastos_por_categoria(ano: int, mes: int) -> list[dict]:
    """Gastos do mês por categoria, sem transferências, maior primeiro. `valor` é positivo (quanto saiu)."""
    with _banco() as conn:
        df = relatorios.gastos_por_categoria(conn, ano, mes)
    return [{"categoria": r.categoria, "natureza": r.natureza, "valor": _din(int(r.centavos))} for r in df.itertuples()]


@_ferramenta
def faturas() -> list[dict]:
    """Faturas de todos os cartões ativos (da mais antiga à mais nova, as futuras incluídas). `situacao`: aberta,
    fechada, parcial, paga ou futura. `total` positivo = a pagar; `restante` = o que falta pagar."""
    hoje = date.today()
    with _banco() as conn:
        saida = []
        for c in conn.execute("SELECT id, nome FROM contas WHERE tipo = 'cartao' AND ativa = 1 ORDER BY id"):
            for f in mod_faturas.faturas_do_cartao(conn, c["id"], hoje):
                saida.append({
                    "cartao": c["nome"], "referencia": f.referencia, "situacao": f.situacao, "paga": f.paga,
                    "inicio": _iso(f.inicio), "fechamento": _iso(f.fechamento), "vencimento": _iso(f.vencimento),
                    "total": _din(f.total_centavos), "pago": _din(f.pago_centavos), "restante": _din(f.restante_centavos),
                    "data_pagamento": _iso(f.data_pagamento),
                })
        return saida


@_ferramenta
def carteira() -> dict:
    """Investimentos de hoje: `patrimonio` (total guardado), `renda_fixa` (renda fixa, Tesouro e caixinhas das metas, com
    aplicado, valor atual e rendimento) e `renda_variavel` (ações e FIIs, com quantidade, custo, cotação, valor atual
    e resultado; `valor_atual` e `resultado` vêm vazios sem cotação)."""
    hoje = date.today()
    with _banco() as ro:
        # os cálculos de investimentos podem criar o ativo das caixinhas: roda numa cópia em memória, o arquivo não é tocado
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        ro.backup(conn)
    try:
        return {
            "patrimonio": {k: _din(v) for k, v in investimentos.patrimonio(conn, hoje).items()},
            "renda_fixa": [
                {
                    "nome": p.ativo.nome, "tipo": p.ativo.tipo, "instituicao": p.ativo.instituicao,
                    "taxa": p.ativo.descricao_taxa, "vencimento": _iso(p.ativo.vencimento),
                    "aplicado": _din(p.aplicado), "valor_atual": _din(p.valor_atual), "estimado": p.estimado,
                    "rendimento": _din(p.rendimento), "rendimento_pct": p.rendimento_pct,
                }
                for p in investimentos.listar(conn, hoje)
            ],
            "renda_variavel": [
                {
                    "ticker": p["ativo"].ticker, "nome": p["ativo"].nome, "tipo": p["ativo"].tipo,
                    "quantidade": p["quantidade"], "custo": _din(p["custo"]), "cotacao": _din(p["cotacao"]),
                    "cotacao_data": _iso(p["cotacao_data"]), "valor_atual": _din(p["valor_atual"]),
                    "resultado": _din(p["resultado"]), "resultado_pct": p["resultado_pct"],
                    "proventos_12m": _din(p["proventos_12m"]),
                }
                for p in renda_variavel.listar(conn, hoje)
            ],
        }
    finally:
        conn.close()


@_ferramenta
def a_categorizar() -> list[dict]:
    """Lançamentos sem categoria (fila do "A categorizar"), mais recentes primeiro. Transferências e investimentos
    ficam de fora. Valor negativo = saída."""
    with _banco() as conn:
        df = lanc.pendentes(conn)
    return [
        {"id": int(r.id), "data": _iso(r.data), "conta": r.conta, "descricao": r.descricao, "tipo": r.tipo, "valor": _din(int(r.valor_centavos))}
        for r in df.itertuples()
    ]


@_ferramenta
def operacoes_da_ia() -> list[dict]:
    """Últimas gravações feitas pela IA neste banco (mais recente primeiro), com data, ferramenta, resumo e se foi
    desfeita. Toda ferramenta que grava funciona em dois passos: chame sem `confirmar` pra ver a prévia (nada é
    gravado), mostre ao usuário e só chame de novo com `confirmar=True` depois que ele concordar."""
    with _banco() as conn:
        return gravacao_ia.operacoes(conn)


@_ferramenta
def desfazer_ultima_operacao_da_ia() -> dict:
    """Desfaz a última gravação da IA restaurando o backup feito antes dela. Só funciona se nada mudou no banco
    depois (nem pelo app); senão recusa e o usuário precisa corrigir pelo app. Peça a confirmação do usuário antes."""
    with _banco_rw() as conn:
        return gravacao_ia.desfazer(conn)


def _descrever_previa(conn: sqlite3.Connection, previa: importar_ofx.Previa) -> dict:
    """A prévia da importação em JSON: contagens e, sem as já importadas, cada transação com o que seria feito."""
    categorias = {r["id"]: r["nome"] for r in conn.execute("SELECT id, nome FROM categorias")}
    itens = []
    for pos, i in enumerate(previa.itens):
        if i.situacao == "ja":
            continue
        t = i.transacao
        item = {
            "posicao": pos, "situacao": i.situacao, "destino": i.destino, "data": _iso(t.data), "descricao": t.descricao,
            "valor": _din(t.valor_centavos), "categoria": categorias.get(i.categoria_id, "A categorizar"),
            "lancamento_id": i.lancamento_id,
        }
        if i.situacao == "duvida":
            item["candidatos"] = [
                {"id": m["id"], "data": _iso(m["data"]), "descricao": m["descricao"], "valor": _din(m["valor_centavos"])}
                for m in i.candidatos
            ]
        itens.append(item)
    return {
        "novas": len(previa.novas), "conciliadas": len(previa.conciliadas), "ja_importadas": len(previa.ja_importadas),
        "duvidas": len(previa.duvidas), "antes": len(previa.antes), "a_gravar": previa.a_gravar,
        "diferenca_saldo": _din(importar_ofx.diferenca_saldo(conn, previa)), "confiavel": previa.confiavel, "itens": itens,
    }


@_ferramenta
def importar_extrato(
    arquivo: str, conta: str | None = None, escolhas: dict[int, int | bool | None] | None = None,
    ajustar_saldo: bool = True, confirmar: bool = False,
) -> dict:
    """Importa um extrato bancário (OFX do Inter/Caixa ou PDF do "Extrato por período" da Caixa) com as mesmas regras
    do app. `arquivo`: caminho do arquivo. `conta`: nome da conta (se omitido, usa a conta corrente do banco do extrato).
    Funciona em dois passos: chame SEM `confirmar` pra ver a prévia (nada é gravado) e mostre ao usuário as novas, as
    dúvidas, as linhas "antes" e a `diferenca_saldo`; só depois que ele concordar, chame de novo com os MESMOS
    argumentos mais `confirmar=True`. Cada item da prévia tem `posicao`: a chave de `escolhas`. Dúvida (um lançamento
    manual que talvez seja a mesma transação): {posicao: id do lançamento manual a conciliar, ou null pra importar como
    nova}. Linha "antes" (anterior ao início de uso da conta, ignorada por padrão): {posicao: true} pra importar.
    `ajustar_saldo`: ajusta o saldo inicial da conta pra ela fechar com o saldo do extrato. Reimportar o mesmo arquivo
    não duplica. Desfaz com `desfazer_ultima_operacao_da_ia`."""
    escolhas = {int(k): v for k, v in (escolhas or {}).items()}  # as chaves JSON chegam como texto
    nome = Path(arquivo).name

    def aplicar(conn: sqlite3.Connection) -> dict:
        extrato = (importar_pdf_caixa if nome.lower().endswith(".pdf") else importar_ofx).ler(arquivo)
        if conta:
            conta_id = _id_da_conta(conn, conta)
        elif (conta_id := importar_ofx.conta_sugerida(conn, extrato)) is None:
            raise ValueError("Não achei a conta pelo banco do extrato: informe `conta` (veja os nomes na ferramenta `contas`).")
        previa = importar_ofx.prever(conn, extrato, conta_id, arquivo=nome)
        descricao = _descrever_previa(conn, previa)
        resultado = importar_ofx.confirmar(conn, previa, escolhas, ajustar_saldo)
        return {"conta": cadastros.obter_conta(conn, conta_id)["nome"], "previa": descricao, "resultado": resultado}

    def resumo(r: dict) -> str:
        return f"extrato {nome} em {r['conta']}: {r['resultado']['novas']} novas, {r['resultado']['conciliadas']} conciliadas"

    with _banco_rw() as conn:
        return gravacao_ia.gravar(conn, "importar_extrato", resumo, aplicar, confirmar)


def _linhas(conn: sqlite3.Connection, ids: list[int]) -> list[dict]:
    """Os lançamentos `ids` descritos pro modelo (valor negativo = saída)."""
    marcas = ",".join("?" * len(ids))
    return [
        {
            "id": r["id"], "data": r["data"], "conta": r["conta"], "descricao": r["descricao"],
            "categoria": r["categoria"] or "A categorizar", "valor": _din(r["valor_centavos"]),
            **({"parcela": f"{r['parcela_atual']}/{r['parcela_total']}"} if r["parcela_total"] else {}),
        }
        for r in conn.execute(
            f"""SELECT l.id, l.data, c.nome AS conta, l.descricao, cat.nome AS categoria, l.valor_centavos,
                       l.parcela_atual, l.parcela_total
                FROM lancamentos l JOIN contas c ON c.id = l.conta_id LEFT JOIN categorias cat ON cat.id = l.categoria_id
                WHERE l.id IN ({marcas}) ORDER BY l.id""",
            ids,
        )
    ]


@_ferramenta
def registrar_lancamento(
    valor: str, descricao: str, metodo: str, conta: str | None = None, categoria: str | None = None,
    entrada: bool = False, data: str | None = None, parcelas: int = 1, confirmar: bool = False,
) -> dict:
    """Registra uma despesa (ou receita, com `entrada=True`). `valor`: positivo, em reais ("12,50", "1.234,56", "35").
    `metodo`: pix, debito, cartao, dinheiro ou boleto. `conta`: nome da conta; obrigatória em pix, débito e boleto; no
    cartão escolhe qual cartão (padrão: o primeiro ativo); em dinheiro a carteira é automática. `categoria`: nome
    (se omitida, vem das regras e do histórico; sem pista fica em "A categorizar"). `data`: AAAA-MM-DD (padrão: hoje).
    `parcelas`: só vale no cartão. Funciona em dois passos: chame SEM `confirmar` pra ver a prévia (nada é gravado),
    mostre ao usuário e só depois que ele concordar chame de novo com os MESMOS argumentos mais `confirmar=True`.
    No resultado, valor negativo = saída. Pagar fatura de cartão NÃO é feito por aqui. Desfaz com
    `desfazer_ultima_operacao_da_ia`."""
    def aplicar(conn: sqlite3.Connection) -> list[dict]:
        if metodo in lanc.CONTA_POR_METODO:
            conta_id = _id_da_conta(conn, conta) if conta else 0  # o método escolhe (cartão: o 1º ativo, se 0)
            if conta and metodo == "cartao" and conn.execute("SELECT tipo FROM contas WHERE id = ?", (conta_id,)).fetchone()["tipo"] != "cartao":
                raise ValueError(f"'{conta}' não é um cartão. Use a ferramenta `contas` pra ver os cartões.")
        elif conta:
            conta_id = _id_da_conta(conn, conta)
        else:
            raise ValueError(f"Informe `conta` para o método '{metodo}' (veja os nomes na ferramenta `contas`).")
        categoria_id = (
            _id_da_categoria(conn, categoria) if categoria
            else lanc.sugerir_categoria(conn, descricao, "receita" if entrada else "despesa")
        )
        ids = lanc.registrar(
            conn, entrada=entrada, valor_centavos=lanc.para_centavos(valor), descricao=descricao, categoria_id=categoria_id,
            metodo=metodo, conta_id=conta_id, data=date.fromisoformat(data) if data else date.today(), parcelas=parcelas,
        )
        return _linhas(conn, ids)

    def resumo(linhas: list[dict]) -> str:
        total = sum(l["valor"]["centavos"] for l in linhas)
        txt = f"{linhas[0]['descricao']} {lanc.formatar_brl(abs(total))} em {linhas[0]['conta']}"
        return txt + (f" em {len(linhas)}x" if len(linhas) > 1 else "")

    with _banco_rw() as conn:
        return gravacao_ia.gravar(conn, "registrar_lancamento", resumo, aplicar, confirmar)


@_ferramenta
def registrar_transferencia(
    valor: str, origem: str, destino: str, data: str | None = None, descricao: str = "", confirmar: bool = False,
) -> dict:
    """Transfere dinheiro entre duas contas próprias, só contas correntes e a carteira (saque, depósito, entre bancos).
    Não é gasto nem receita. `valor`: positivo, em reais. `origem`/`destino`: nomes das contas. `data`: AAAA-MM-DD
    (padrão: hoje). Pagar fatura de cartão e investir NÃO são feitos por aqui. Funciona em dois passos: chame SEM
    `confirmar` pra ver a prévia (nada é gravado), mostre ao usuário e só depois que ele concordar chame de novo com os
    MESMOS argumentos mais `confirmar=True`. No resultado, valor negativo = saiu da conta. Desfaz com
    `desfazer_ultima_operacao_da_ia`."""
    centavos = lanc.para_centavos(valor)

    def aplicar(conn: sqlite3.Connection) -> list[dict]:
        tid = lanc.transferir(
            conn, origem_id=_id_da_conta(conn, origem), destino_id=_id_da_conta(conn, destino), valor_centavos=centavos,
            data=date.fromisoformat(data) if data else date.today(), descricao=descricao,
        )
        ids = [r["id"] for r in conn.execute("SELECT id FROM lancamentos WHERE transferencia_id = ?", (tid,))]
        return _linhas(conn, ids)

    resumo = f"transferência {lanc.formatar_brl(centavos)} de {origem} para {destino}"
    with _banco_rw() as conn:
        return gravacao_ia.gravar(conn, "registrar_transferencia", resumo, aplicar, confirmar)


@_ferramenta
def registrar_operacao_rv(
    ticker: str, operacao: str, quantidade: float | None = None, preco: str | None = None, taxas: str = "0",
    valor: str | None = None, data: str | None = None, conta: str | None = None, tipo: str | None = None,
    confirmar: bool = False,
) -> dict:
    """Registra uma operação de ação ou FII, igual ao app. `operacao`: compra, venda, dividendo, jcp ou rendimento.
    Compra e venda: `quantidade` (cotas), `preco` (por cota, em reais) e `taxas` (corretagem, em reais). Provento:
    `valor` recebido, em reais. `data`: AAAA-MM-DD (padrão: hoje). `conta`: nome da conta corrente de onde sai (compra)
    ou pra onde vai (venda, provento) o dinheiro; sem ela só a posição muda. Ticker que ainda não está na carteira só
    entra por compra, com `tipo` acao ou fii. Funciona em dois passos: chame SEM `confirmar` pra ver a prévia (nada é
    gravado), mostre ao usuário e só depois que ele concordar chame de novo com os MESMOS argumentos mais
    `confirmar=True`. Desfaz com `desfazer_ultima_operacao_da_ia`."""
    dia = date.fromisoformat(data) if data else date.today()
    ticker = ticker.strip().upper()
    negocio = operacao in ("compra", "venda")
    if not negocio and operacao not in renda_variavel.TIPOS_PROVENTO:
        raise ValueError("`operacao` precisa ser compra, venda, dividendo, jcp ou rendimento.")
    if negocio and (quantidade is None or preco is None):
        raise ValueError("Compra e venda precisam de `quantidade` e `preco`.")
    if not negocio and valor is None:
        raise ValueError("Provento precisa de `valor`.")

    def aplicar(conn: sqlite3.Connection) -> dict:
        linha = conn.execute("SELECT id FROM ativos WHERE ticker = ?", (ticker,)).fetchone()
        if linha:
            ativo_id = linha["id"]
        elif operacao != "compra":
            raise ValueError(f"{ticker} não está na carteira. Use a ferramenta `carteira` pra ver os tickers.")
        elif tipo not in investimentos.TIPOS_RV:
            raise ValueError(f"{ticker} ainda não está na carteira: informe `tipo` (acao ou fii) pra cadastrar.")
        else:
            ativo_id = investimentos.criar(conn, date.today(), nome=ticker, tipo=tipo, ticker=ticker)
        conta_id = _id_da_conta(conn, conta) if conta else None
        if negocio:
            registrar = renda_variavel.comprar if operacao == "compra" else renda_variavel.vender
            registrar(conn, ativo_id, dia, quantidade, lanc.para_centavos(preco), lanc.para_centavos(taxas), conta_id)
        else:
            renda_variavel.registrar_provento(conn, ativo_id, operacao, dia, lanc.para_centavos(valor), conta_id)
        p = renda_variavel.posicao(conn, ativo_id, max(dia, date.today()))
        return {
            "ticker": ticker, "operacao": operacao, "data": dia.isoformat(), "conta": conta, "ativo_novo": linha is None,
            "posicao": {
                "quantidade": p["quantidade"], "custo": _din(p["custo"]),
                "preco_medio": None if p["preco_medio"] is None else _din(round(p["preco_medio"])),
                "realizado": _din(p["realizado"]), "proventos_total": _din(p["proventos_total"]),
            },
        }

    detalhe = f"{quantidade:g} x R$ {preco}" if negocio else f"R$ {valor}"
    with _banco_rw() as conn:
        return gravacao_ia.gravar(conn, "registrar_operacao_rv", f"{operacao} {ticker} {detalhe}", aplicar, confirmar)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
