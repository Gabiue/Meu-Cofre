"""Aba "Investimentos" (docs/design/telas.md, F8 e F9): renda fixa, Tesouro Direto, ações e FIIs, patrimônio e previsão.

Topo: Patrimônio hoje (investimentos + caixinhas), Aporte do mês (contra a meta), Rendimento no ano (com "x% do CDI", só renda fixa e Tesouro) e a
Previsão 31/12 (dourado), com o selo das taxas do Banco Central e das cotações. Depois o gráfico do patrimônio no ano,
e a lista agrupada por tipo (as caixinhas das metas na renda fixa) com as ações Aportar, Resgatar, Atualizar saldo e
Editar; em ações e FIIs, Comprar, Vender, Provento e Editar. Os formulários abrem na própria linha. No fim, o cartão
Proventos (recebidos no ano e a estimativa dos próximos 12 meses). "Importar da B3" abre a janela de importação.
`alterado(mensagem)` avisa a janela principal; `ver_metas` pede a aba Metas (o dinheiro das caixinhas se move lá).

No tema Grandark o topo é a `Mira` (o olho e seis widgets) e o widget escolhido abre no `CartaoDetalhe`, ao lado da lista.
"""

import sqlite3
from collections.abc import Callable
from dataclasses import replace
from datetime import date

import pandas as pd
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QBoxLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from meu_cofre import cadastros, cotacoes, indicadores, investimentos, renda_variavel
from meu_cofre.investimentos import NOMES_TIPO, Posicao
from meu_cofre.lancamentos import formatar_brl, formatar_brl_inteiro
from meu_cofre.relatorios import top_com_outros
from meu_cofre.ui import logos, tema
from meu_cofre.ui.aba_metas import FormMovimento, _compacto, _rotulo, vestir_cartao
from meu_cofre.ui.componentes import (
    BlocoResposta,
    BotaoPrimario,
    BotaoSecundario,
    BotaoMenu,
    Cartao,
    GradeResponsiva,
    NumeroDestaque,
    Pilula,
    RotuloElidido,
    _repolir,
)
from meu_cofre.ui.cartao_acao import CartaoAcao, HistoricoAtivo, formatar_pct, formatar_quantidade
from meu_cofre.ui.dialogo_ativo import DialogoAtivo
from meu_cofre.ui.dialogo_cotacoes import DialogoCotacoes
from meu_cofre.ui.dialogo_importar_b3 import DialogoImportarB3
from meu_cofre.ui.dialogo_meta import reais
from meu_cofre.ui.dialogo_meta_aporte import DialogoMetaAporte
from meu_cofre.ui.graficos import EstadoVazio, PainelPatrimonio, PainelProventos, PainelRosca
from meu_cofre.ui.grandark import margem_lateral
from meu_cofre.ui.mira import CabecaInvestimento, CartaoDetalhe, DadosCarteira, Mira, TituloGrupo

LARGURA_MINIMA_NUMERO = 230  # cabe "R$ 123.456,78" em 30 px
LARGURA_LADO_A_LADO = 1100  # abaixo disso, a composição desce pra baixo da evolução
LARGURA_COLUNAS_COMPLETAS = 1000  # abaixo disso, a tabela esconde Quantidade e Preço atual
LARGURA_ROSCA_LADO_A_LADO = 640  # ao lado do gráfico a legenda fica embaixo; sozinha, ao lado
ORDEM_DOS_GRUPOS = ("renda_fixa", "tesouro", "acao", "fii")
ICONES_TIPO = {"renda_fixa": "building-bank", "tesouro": "building-bank", "acao": "chart-candle", "fii": "building"}


# --- Textos ----------------------------------------------------------------------------------------


def _seta(pct: float) -> str | None:
    """Ícone de uma rentabilidade: a direção, não um "ok" ou um alerta."""
    return "trending-up" if pct > 0 else "trending-down" if pct < 0 else None


def _pct(x: float, sinal: bool = False) -> str:
    """12.3456 -> "12,35%"; com `sinal`, "+12,35%"."""
    return f"{x:+.2f}%".replace(".", ",") if sinal else f"{x:.2f}%".replace(".", ",")


def _brl_com_sinal(centavos: int) -> str:
    return f"+{formatar_brl(centavos)}" if centavos > 0 else formatar_brl(centavos).replace("-", "−")


def _curto(dia: date) -> str:
    return f"{dia.day:02d}/{dia.month:02d}"


def texto_da_previsao(prev: dict) -> str:
    """"R$ 724 hoje + R$ 1.267 de aportes planejados + R$ 15 de rendimento" (reais cheios; o valor não quebra)."""

    def valor(centavos: int) -> str:
        return formatar_brl_inteiro(abs(centavos)).replace(" ", "\u00a0")

    rendimento = prev["rendimento_projetado"] + prev["rendimento_dos_aportes"]
    texto = f"{valor(prev['patrimonio_hoje'])} hoje"
    if prev["meta"] is not None:
        texto += f" + {valor(prev['aportes_planejados'])} de aportes planejados"
    texto += f" {'−' if rendimento < 0 else '+'} {valor(rendimento)} de rendimento"
    if prev["proventos_projetados"] > 0:
        texto += f" + {valor(prev['proventos_projetados'])} de proventos"
    return texto if prev["meta"] is not None else texto + " · sem meta de aporte"


def explicacao_da_previsao(prev: dict) -> str:
    if prev["meta"] is None:
        texto = (
            "Patrimônio guardado hoje (investimentos + caixinhas) + o rendimento até 31/12, com as taxas de hoje. "
            "Defina uma meta de aporte pra prever os aportes."
        )
    else:
        texto = (
            f"Patrimônio guardado hoje (investimentos + caixinhas) + o que falta da meta de {reais(prev['meta'])} neste mês "
            "+ a meta em cada mês seguinte + o rendimento até 31/12, com as taxas de hoje (os aportes futuros rendem como "
            "a carteira atual). Conta corrente e cartão não entram."
        )
    if prev["proventos_projetados"]:
        texto += " Ações e FIIs ficam com a cotação de hoje; só os proventos estimados pelo histórico são somados."
    return texto


def texto_do_aporte(p: investimentos.ProgressoAporte) -> str:
    """"de R$ 1.000 · faltam R$ 267,45" (ou "meta batida", "passou R$ 120", "sem meta · definir")."""
    if p.meta is None:
        return "sem meta · definir"
    situacao = {
        "faltando": f"faltam {reais(p.falta)}", "batida": "meta batida", "passou": f"passou {reais(p.aportado - p.meta)}",
    }[p.situacao]
    return f"de {reais(p.meta)} · {situacao}"


def texto_por_ativo(por_ativo: list[tuple[str, int]], limite: int = 3) -> str:
    """"Porquinho R$ 200 · FIRF R$ 250 · +2" (os `limite` primeiros; o resto vira "+N")."""
    partes = [f"{nome} {reais(v)}" for nome, v in por_ativo[:limite]]
    if len(por_ativo) > limite:
        partes.append(f"+{len(por_ativo) - limite}")
    return " · ".join(partes)


def texto_do_selo(conn: sqlite3.Connection, status: dict | None, atualizando: bool) -> str:
    """O que a aba diz sobre a origem das taxas."""
    ultima = indicadores.ultima_data(conn, "cdi")
    if atualizando:
        base = "atualizando as taxas do Banco Central…"
    elif status and status.get("sem_rede"):
        base = f"sem internet: taxas de {_curto(ultima)}" if ultima else "sem internet e sem taxas guardadas: o rendimento não é estimado"
    elif ultima:
        base = f"taxas do Banco Central de {_curto(ultima)}"
    else:
        base = "ainda sem taxas do Banco Central: o rendimento não é estimado"
    nota = " · histórico de preços e proventos: opcional, com token gratuito da brapi" if cotacoes.sem_fonte_de_historico(conn) else ""
    return f"{base}{texto_das_cotacoes(conn, status)}{nota} · valores brutos, antes do IR"


def texto_das_cotacoes(conn: sqlite3.Connection, status: dict | None) -> str:
    """" · cotações de 29/10" (vazio sem ações nem FIIs). Avisa quando a busca das cotações falhou."""
    tickers = cotacoes.tickers_ativos(conn)
    if not tickers:
        return ""
    datas = [d for d in (cotacoes.ultima(conn, t, date.max) for t in tickers) if d]
    ultima = max(d for _p, d in datas) if datas else None
    falhou = bool(status and status.get("cotacoes", {}).get("sem_rede"))
    if ultima is None:
        return " · sem cotações de ações e FIIs ainda" + (" (sem internet)" if falhou else "")
    return f" · cotações de {_curto(ultima)}" + (" (sem internet)" if falhou else "")


def nota_da_carteira(conn: sqlite3.Connection, status: dict | None, atualizando: bool, sem_cotacao: int) -> tuple[str, bool]:
    """Grandark: a origem dos números numa linha curta e se ela avisa de um dado que falta."""
    if sem_cotacao:
        um = sem_cotacao == 1
        return f"{sem_cotacao} {'investimento' if um else 'investimentos'} sem cotação, {'somado' if um else 'somados'} pelo custo", True
    if atualizando:
        return "Atualizando as taxas do Banco Central…", False
    ultima = indicadores.ultima_data(conn, "cdi")
    if ultima is None:
        return "Sem taxas do Banco Central: o rendimento não é estimado", True
    inicio = "Sem internet: taxas" if status and status.get("sem_rede") else "Taxas"
    return f"{inicio} de {_curto(ultima)}{texto_das_cotacoes(conn, status)} · antes do IR", False


def _ativo_de(p: Posicao | dict):
    """O `Ativo` de uma posição, seja de renda fixa (`Posicao`) ou de ação/FII (dict de `renda_variavel.posicao`)."""
    return p["ativo"] if isinstance(p, dict) else p.ativo


def _valor_do_grupo(p: Posicao | dict) -> int:
    """O valor que entra no subtotal do grupo (ação sem cotação ainda não tem valor)."""
    return (p["valor_atual"] or 0) if isinstance(p, dict) else p.valor_atual


def _valor_no_total(p: Posicao | dict) -> int:
    """O valor que entra no patrimônio: sem cotação, vale o custo (como em `renda_variavel.Carteira`)."""
    return p["custo"] if isinstance(p, dict) and p["valor_atual"] is None else _valor_do_grupo(p)


# --- Um investimento -------------------------------------------------------------------------------------


class FormAtivo(FormMovimento):
    """Aportar, resgatar ou atualizar o saldo: valor, conta e data (o saldo não pede conta)."""

    def preparar(self, *args, **kwargs) -> None:
        self.conta.setVisible(True)
        self.rotulo_conta.setVisible(True)
        self.layout().setColumnStretch(1, 1)
        super().preparar(*args, **kwargs)

    def preparar_saldo(self, titulo: str, valor_centavos: int, hoje: date) -> None:
        super().preparar(titulo, "", "Atualizar", valor_centavos, hoje, [(0, "")])
        self.conta.setVisible(False)
        self.rotulo_conta.setVisible(False)
        self.layout().setColumnStretch(1, 0)


class CartaoAtivo(QFrame):
    """Um investimento: nome, instituição, taxa, aplicado, valor atual, rendimento e as ações."""

    aportar = Signal(int)
    resgatar = Signal(int)
    atualizar_saldo = Signal(int)
    editar = Signal(int)
    encerrar = Signal(int)
    reativar = Signal(int)
    ver_metas = Signal()
    historico = Signal(int)
    movimento = Signal(int, str, int, int, date)  # id, "aportar" | "resgatar" | "saldo", centavos, conta, data

    def __init__(self, p: Posicao, parent: QWidget | None = None):
        super().__init__(parent)
        self.posicao = p
        a = p.ativo
        self.id_ativo = a.id
        self._tipo_form: str | None = None
        self.setObjectName("AtivoCard")
        encerrado = not a.ativo

        self.nome = RotuloElidido(a.nome, "AtivoNome")
        self.nome.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)  # as pílulas ficam coladas no nome
        self.nome.setProperty("encerrado", encerrado)
        self.instituicao = RotuloElidido(a.instituicao or "", "AtivoInstituicao")
        self.instituicao.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.instituicao.setVisible(bool(a.instituicao))
        self.pilula_taxa = Pilula(a.descricao_taxa)
        self.pilula_extra = Pilula("metas" if a.caixinhas else "encerrado" if encerrado else "")
        self.pilula_extra.setVisible(a.caixinhas or encerrado)
        self.vencimento = _rotulo(f"vence {a.vencimento:%d/%m/%Y}" if a.vencimento else "", "AtivoInstituicao")
        self.vencimento.setVisible(a.vencimento is not None)
        topo = QHBoxLayout()
        topo.setSpacing(tema.ESPACO)
        for w in (self.nome, self.instituicao, self.pilula_taxa, self.pilula_extra):
            topo.addWidget(w)
        topo.addStretch(1)
        topo.addWidget(self.vencimento)
        self._topo = topo  # o "⋯" entra no fim, em _montar_acoes

        self.aplicado = _rotulo(formatar_brl(p.aplicado), "AtivoValor")
        aproximado = "≈ " if p.estimado else ""
        self.valor_atual = _rotulo(f"{aproximado}{formatar_brl(p.valor_atual)}", "AtivoValor")
        self.apoio_valor = _rotulo(
            f"saldo real de {_curto(p.base_data)}" if p.base_data else ("estimado, taxas incompletas" if p.estimado else "estimado, bruto"),
            "ItemDetalhe",
        )
        self.rendimento = _rotulo(_brl_com_sinal(p.rendimento), "AtivoValor")
        self.rendimento.setProperty("tom", "positivo" if p.rendimento > 0 else "neutro")
        self.apoio_rendimento = _rotulo(_pct(p.rendimento_pct, sinal=True) if p.rendimento_pct is not None else "sem aportes", "ItemDetalhe")
        valores = QGridLayout()
        valores.setHorizontalSpacing(2 * tema.ESPACO)
        valores.setVerticalSpacing(2)
        for coluna, (titulo, valor, apoio) in enumerate(
            (("Aplicado", self.aplicado, None), ("Valor atual", self.valor_atual, self.apoio_valor), ("Rendimento", self.rendimento, self.apoio_rendimento))
        ):
            valores.addWidget(_rotulo(titulo, "NumeroRotulo"), 0, coluna)
            valores.addWidget(valor, 1, coluna)
            if apoio is not None:
                valores.addWidget(apoio, 2, coluna)
            valores.setColumnStretch(coluna, 1)

        self.nota = _rotulo("O dinheiro das metas rende aqui. Guardar e retirar: aba Metas.", "ItemDetalhe")
        self.nota.setVisible(a.caixinhas)

        self.form = FormAtivo()
        self.form.setVisible(False)
        self.form.cancelado.connect(self.fechar_form)
        self.form.confirmado.connect(self._confirmado)

        self.lista_historico = HistoricoAtivo()
        self.lista_historico.setVisible(False)

        self._montar_acoes(p)

        c = 2 * tema.ESPACO
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(c, c, c, c)
        coluna.setSpacing(tema.ESPACO)
        coluna.addLayout(topo)
        coluna.addLayout(valores)
        coluna.addWidget(self.nota)
        coluna.addWidget(self.form)
        coluna.addWidget(self.lista_historico)
        coluna.addLayout(self.fila_acoes)

    def _montar_acoes(self, p: Posicao) -> None:
        a = p.ativo
        encerrado = not a.ativo
        self.botao_aportar = _compacto(BotaoPrimario("Aportar"))
        self.botao_aportar.setProperty("discreto", True)  # Grandark: o botão limão é o de novo investimento
        self.botao_aportar.clicked.connect(lambda: self.aportar.emit(self.id_ativo))
        self.botao_resgatar = _compacto(BotaoSecundario("Resgatar"))
        self.botao_resgatar.setEnabled(p.valor_atual > 0)
        self.botao_resgatar.setToolTip("" if p.valor_atual > 0 else "Não há nada aplicado")
        self.botao_resgatar.clicked.connect(lambda: self.resgatar.emit(self.id_ativo))
        self.botao_saldo = _compacto(BotaoSecundario("Atualizar saldo"))
        self.botao_saldo.setToolTip("Registra o saldo que o banco mostra hoje; a estimativa passa a partir dele")
        self.botao_saldo.clicked.connect(lambda: self.atualizar_saldo.emit(self.id_ativo))
        self.botao_metas = _compacto(BotaoSecundario("Ver metas"))
        self.botao_metas.clicked.connect(self.ver_metas.emit)
        self.botao_reativar = _compacto(BotaoSecundario("Reativar"))
        self.botao_reativar.clicked.connect(lambda: self.reativar.emit(self.id_ativo))
        # Histórico, Editar e Encerrar no "⋯"; caixinhas: o dinheiro se move na aba Metas, então só a taxa se edita aqui
        self.botao_menu = BotaoMenu(f"Ações de {a.nome}", "Histórico, editar ou encerrar")
        self.botao_historico = self.botao_menu.acao("Histórico", lambda: self.historico.emit(self.id_ativo))
        self.botao_historico.setToolTip("Ver, corrigir ou excluir aportes, resgates e saldos")
        self.botao_editar = self.botao_menu.acao(
            "Editar taxa" if a.caixinhas else "Editar", lambda: self.editar.emit(self.id_ativo)
        )
        self.botao_menu.separador()
        self.botao_encerrar = self.botao_menu.acao("Encerrar", lambda: self.encerrar.emit(self.id_ativo))
        self.botao_encerrar.setToolTip("Tira da lista (o histórico fica). Resgate tudo antes")
        self.botao_historico.setVisible(not a.caixinhas)
        self.botao_editar.setVisible(not encerrado)
        self.botao_encerrar.setVisible(not encerrado and not a.caixinhas)
        self._topo.addWidget(self.botao_menu)

        self.fila_acoes = QHBoxLayout()
        self.fila_acoes.setSpacing(tema.ESPACO)
        principais = [self.botao_saldo, self.botao_metas] if a.caixinhas else [self.botao_aportar, self.botao_resgatar, self.botao_saldo]
        if encerrado:
            principais = [self.botao_reativar]
        for w in (self.botao_aportar, self.botao_resgatar, self.botao_saldo, self.botao_metas, self.botao_reativar):
            w.setVisible(w in principais)
        for w in principais:
            self.fila_acoes.addWidget(w)
        self.fila_acoes.addStretch(1)

    # --- Formulário: aportar, resgatar e atualizar saldo -----------------------------------------------
    def abrir_form(self, tipo: str, hoje: date, contas: list[tuple[int, str]]) -> None:
        """`tipo`: "aportar", "resgatar" ou "saldo"."""
        self._tipo_form = tipo
        p = self.posicao
        nome = p.ativo.nome
        if tipo == "aportar":
            self.form.preparar(f"Aportar em {nome}", "Tirar de", "Aportar", None, hoje, contas)
        elif tipo == "resgatar":
            self.form.preparar(
                f"Resgatar de {nome} · ≈ {formatar_brl(p.valor_atual)} disponíveis", "Devolver pra", "Resgatar", None, hoje, contas
            )
        else:
            self.form.preparar_saldo(f"Saldo de {nome} no banco hoje", p.valor_atual, hoje)
        self.form.setVisible(True)
        self.form.valor.setFocus()
        self.form.valor.selectAll()

    def fechar_form(self) -> None:
        self._tipo_form = None
        self.form.setVisible(False)

    def mostrar_historico(self, itens: list[dict] | None) -> None:
        """Abre o histórico com `itens` (de `investimentos.historico`); None fecha."""
        if itens is not None:
            self.lista_historico.mostrar(itens)
        self.lista_historico.setVisible(itens is not None)

    @property
    def tipo_form(self) -> str | None:
        return self._tipo_form

    def _confirmado(self, centavos: int, conta_id: int, data: date) -> None:
        self.movimento.emit(self.id_ativo, self._tipo_form, centavos, conta_id, data)


# --- Uma linha da tabela ------------------------------------------------------------------------------

COLUNAS = (("Tipo", 120), ("Quantidade", 100), ("Preço atual", 110), ("Valor total", 130), ("Rent.", 96))


def _fila_de_colunas(primeira: QWidget, celulas: list[QWidget], fim: QWidget) -> QHBoxLayout:
    """Ativo (estica) + as colunas de largura fixa + o fim (a seta): o cabeçalho e as linhas usam a mesma, e alinham."""
    linha = QHBoxLayout()
    linha.setContentsMargins(12, 0, 12, 0)
    linha.setSpacing(tema.ESPACO)
    linha.addWidget(primeira, 1)
    for (_t, largura), w in zip(COLUNAS, celulas):
        w.setFixedWidth(largura)
        linha.addWidget(w)
    fim.setFixedWidth(20)
    linha.addWidget(fim)
    return linha


class CabecalhoTabela(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        titulos = [_rotulo(t, "NumeroRotulo") for t, _l in COLUNAS]
        for t in titulos[1:]:
            t.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.opcionais = titulos[1:3]  # Quantidade e Preço atual
        self.setLayout(_fila_de_colunas(_rotulo("Ativo", "NumeroRotulo"), titulos, QWidget()))


class LinhaInvestimento(QFrame):
    """Um investimento numa linha (ativo, tipo, quantidade, preço, valor, rentabilidade). Clicar abre embaixo o
    cartão completo, com os números todos e as ações; só o que se abre cresce, a lista fica curta."""

    alternada = Signal(int)

    def __init__(self, p: Posicao | dict, cartao: QWidget, aberta: bool, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("LinhaInvestimento")
        self.id_ativo = _ativo_de(p).id
        self.cartao = cartao
        self._cabeca = self._montar_cabeca(p)
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(0)
        coluna.addWidget(self._cabeca)
        coluna.addWidget(cartao)
        self.abrir(aberta)

    def _montar_cabeca(self, p: Posicao | dict) -> QWidget:
        a = _ativo_de(p)
        if isinstance(p, dict):
            nome = a.ticker or a.nome
            apoio = "" if a.nome == nome else a.nome  # o nome do ativo às vezes é o próprio ticker
            quantidade = formatar_quantidade(p["quantidade"])
            preco = "—" if p["cotacao"] is None else formatar_brl(p["cotacao"])
            valor = "—" if p["valor_atual"] is None else formatar_brl(p["valor_atual"])
            pct = p["resultado_pct"]
            rent = Pilula("—") if pct is None else Pilula(formatar_pct(pct, sinal=True), "bom" if pct > 0 else "ruim" if pct < 0 else "neutra", icone=_seta(pct))
        else:
            nome, apoio = a.nome, a.descricao_taxa
            quantidade = preco = "—"
            valor = ("≈ " if p.estimado else "") + formatar_brl(p.valor_atual)
            pct = p.rendimento_pct
            rent = Pilula("—") if pct is None else Pilula(_pct(pct, sinal=True), "bom" if pct > 0 else "ruim" if pct < 0 else "neutra", icone=_seta(pct))
        marcador = QLabel()
        marcador.setObjectName("ItemMarcador")
        marcador.setProperty("tipo", "saida")
        marcador.setFixedSize(32, 32)
        marcador.setAlignment(Qt.AlignmentFlag.AlignCenter)
        marcador.setPixmap(logos.pixmap_de_contorno(logos.interface(ICONES_TIPO.get(a.tipo, "chart-line")), tema.TEXTO_SECUNDARIO, 18))
        textos = QVBoxLayout()
        textos.setSpacing(0)
        self.nome = RotuloElidido(nome, "ItemDescricao")
        textos.addWidget(self.nome)
        if apoio:
            textos.addWidget(RotuloElidido(apoio, "ItemDetalhe"))
        ativo = QWidget()
        caixa = QHBoxLayout(ativo)
        caixa.setContentsMargins(0, 0, 0, 0)
        caixa.setSpacing(12)
        caixa.addWidget(marcador)
        caixa.addLayout(textos, 1)
        self.valor = _rotulo(valor, "ItemValor")
        self.rentabilidade = rent
        celulas = [_rotulo(NOMES_TIPO[a.tipo], "ItemDetalhe"), _rotulo(quantidade, "ItemDetalhe"),
                   _rotulo(preco, "ItemDetalhe"), self.valor]
        for c in celulas[1:]:
            c.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.opcionais = celulas[1:3]  # Quantidade e Preço atual: somem em janela estreita (o cartão aberto os tem)
        fim_rent = QWidget()
        r = QHBoxLayout(fim_rent)
        r.setContentsMargins(0, 0, 0, 0)
        r.addStretch(1)
        r.addWidget(rent)
        self.seta = _rotulo("", "FaturaSeta")
        cabeca = QWidget()
        cabeca.setObjectName("LinhaInvestimentoCabeca")
        cabeca.setCursor(Qt.CursorShape.PointingHandCursor)
        cabeca.setMinimumHeight(56)
        cabeca.setLayout(_fila_de_colunas(ativo, celulas + [fim_rent], self.seta))
        cabeca.mouseReleaseEvent = lambda e: self.alternada.emit(self.id_ativo)  # clicar na linha abre/fecha
        return cabeca

    def abrir(self, aberta: bool) -> None:
        self.cartao.setVisible(aberta)
        self.seta.setPixmap(logos.pixmap_de_contorno(logos.interface("chevron-down" if aberta else "chevron-right"), tema.TEXTO_APAGADO, 14))

    @property
    def aberta(self) -> bool:
        return not self.cartao.isHidden()


class LinhaCompacta(LinhaInvestimento):
    """Grandark: a mesma linha sem colunas, que cabe ao lado do detalhe e abre também pelo teclado."""

    def _montar_cabeca(self, p: Posicao | dict) -> CabecaInvestimento:
        a = _ativo_de(p)
        self.opcionais = []
        if isinstance(p, dict):
            nome, pct = a.ticker or a.nome, p["resultado_pct"]
            preco = "sem cotação" if p["cotacao"] is None else formatar_brl(p["cotacao"])
            apoio = f"{formatar_quantidade(p['quantidade'])} × {preco}"
            valor = "—" if p["valor_atual"] is None else formatar_brl(p["valor_atual"])
        else:
            nome, apoio, pct = a.nome, a.descricao_taxa, p.rendimento_pct
            valor = ("≈ " if p.estimado else "") + formatar_brl(p.valor_atual)
        cabeca = CabecaInvestimento(
            ICONES_TIPO.get(a.tipo, "chart-line"), nome, apoio, valor, pct, "" if pct is None else formatar_pct(pct, sinal=True)
        )
        cabeca.clicked.connect(lambda: self.alternada.emit(self.id_ativo))
        # o cartão não repete a linha; sem o título, o "⋯" vai para junto dos botões
        cartao = self.cartao
        if isinstance(p, dict):
            cartao.ticker.hide()
            cartao.nome.setVisible(a.nome != nome)
        else:
            cartao.nome.hide()
            cartao.pilula_taxa.hide()
        cartao.fila_acoes.insertWidget(cartao.fila_acoes.count() - 1, cartao.botao_menu)
        return cabeca

    def abrir(self, aberta: bool) -> None:
        self.cartao.setVisible(aberta)
        self._cabeca.setChecked(aberta)
        self.setProperty("aberta", aberta)
        _repolir(self)

    def focar(self) -> None:
        self.show()  # recém-criada: o layout só a mostraria depois, e o foco se perderia
        self._cabeca.setFocus()


# --- A aba --------------------------------------------------------------------------------------


class AbaInvestimentos(QScrollArea):
    """Conteúdo da aba. `hoje` é uma função (a janela principal pode fixar a data nos testes)."""

    alterado = Signal(str)
    ver_metas = Signal()
    cotacoes_alteradas = Signal()  # o token da brapi mudou: a janela força uma nova busca das cotações

    def __init__(self, conn: sqlite3.Connection, hoje: Callable[[], date] = date.today, parent: QWidget | None = None):
        super().__init__(parent)
        self.conn = conn
        self._hoje = hoje
        self._mostrar_encerrados = False
        self._historicos_abertos: set[int] = set()
        self._abertas: set[int] = set()  # linhas da tabela abertas (o cartão completo à mostra)
        self._colunas_completas = True
        self._status: dict | None = None
        self._atualizando = False
        self.dialogo: DialogoAtivo | None = None
        self.dialogo_b3: DialogoImportarB3 | None = None
        self.dialogo_cotacoes: DialogoCotacoes | None = None
        self._grandark: bool | None = None
        self._dados: DadosCarteira | None = None
        self.setObjectName("InvestimentosGrandark")

        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        conteudo = QWidget()
        conteudo.setObjectName("Conteudo")
        coluna = QVBoxLayout(conteudo)
        m = 3 * tema.ESPACO
        self._coluna = coluna
        self._montar_grandark(coluna)
        self._resumo = self._montar_resumo()
        coluna.addWidget(self._resumo)
        self._linha_graficos = QBoxLayout(QBoxLayout.Direction.LeftToRight)  # evolução + composição lado a lado
        self._linha_graficos.setSpacing(m)
        self._linha_graficos.addWidget(self._montar_grafico(), 2)
        self._linha_graficos.addWidget(self._montar_composicao(), 1)
        coluna.addLayout(self._linha_graficos)
        coluna.addWidget(self._montar_lista())
        coluna.addWidget(self._montar_proventos())
        coluna.addStretch(1)
        self.setWidget(conteudo)
        self.recarregar()

    # --- Montagem --------------------------------------------------------------------
    def _montar_grandark(self, coluna: QVBoxLayout) -> None:
        """As peças do tema Grandark: o título, a mira e, lado a lado, o assunto escolhido e a lista."""
        self._titulo = _rotulo("Investimentos", "TituloCiclos")
        coluna.addWidget(self._titulo)
        self.mira = Mira()
        coluna.addWidget(self.mira)
        self.detalhe = CartaoDetalhe()
        self.mira.escolhido.connect(self.detalhe.mostrar)
        self.detalhe.meta_pedida.connect(lambda: self.abrir_meta_aporte())
        self._corpo = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._corpo.setSpacing(20)
        self._corpo.addWidget(self.detalhe, 0, Qt.AlignmentFlag.AlignTop)
        coluna.addLayout(self._corpo)

    def _montar_resumo(self) -> QWidget:
        self.botao_novo = BotaoPrimario("Novo investimento")
        self.botao_novo.setToolTip("Cadastrar um CDB, uma caixinha, um título do Tesouro, uma ação ou um FII...")
        self.botao_novo.clicked.connect(lambda: self.novo_investimento())
        self.botao_importar = BotaoSecundario("Importar da B3")
        self.botao_importar.setToolTip("Trazer compras, vendas e proventos da planilha de movimentações da B3")
        self.botao_importar.clicked.connect(lambda: self.importar_b3())
        botoes = QWidget()
        linha = QHBoxLayout(botoes)
        linha.setContentsMargins(0, 0, 0, 0)
        linha.setSpacing(tema.ESPACO)
        linha.addWidget(self.botao_importar)
        linha.addWidget(self.botao_novo)
        self._botoes_cadastro = botoes  # vão pro cabeçalho da lista, junto do que cadastram
        self._patrimonio = NumeroDestaque("Patrimônio hoje", "", "")
        self._aporte = NumeroDestaque("Aporte do mês", "", "")
        # uma linha só, com "…" e o texto inteiro na dica: quebrada, ela era cortada dentro da grade dos blocos
        self._aporte_ativos = RotuloElidido("", "NumeroApoio")
        self._aporte.adicionar(self._aporte_ativos)
        self._rendimento = NumeroDestaque("Rendimento no ano", "", "")
        self._pilula_cdi = Pilula("", "neutra")
        self._rendimento.adicionar(self._pilula_cdi)
        self._previsao = NumeroDestaque("Previsão 31/12", "", "")
        grade = BlocoResposta(self._patrimonio, [self._aporte, self._rendimento, self._previsao], largura_minima_apoio=LARGURA_MINIMA_NUMERO)
        topo = QWidget()
        coluna = QVBoxLayout(topo)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(tema.ESPACO)
        coluna.addWidget(grade)
        self.selo = _rotulo("", "SeloTaxas")
        self.selo.setWordWrap(True)
        self.botao_cotacoes = QPushButton("Cotações…")
        self.botao_cotacoes.setObjectName("BotaoLink")
        self.botao_cotacoes.setToolTip("Token gratuito da brapi: histórico de preços e proventos de ações e FIIs")
        self.botao_cotacoes.setCursor(Qt.CursorShape.PointingHandCursor)
        self.botao_cotacoes.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.botao_cotacoes.clicked.connect(lambda: self.abrir_cotacoes())
        self.botao_meta_aporte = QPushButton("Meta de aporte…")
        self.botao_meta_aporte.setObjectName("BotaoLink")
        self.botao_meta_aporte.setToolTip("Quanto você quer aportar por mês: ela guia o progresso do mês e a previsão de 31/12")
        self.botao_meta_aporte.setCursor(Qt.CursorShape.PointingHandCursor)
        self.botao_meta_aporte.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.botao_meta_aporte.clicked.connect(lambda: self.abrir_meta_aporte())
        self._links = links = QHBoxLayout()  # o selo das taxas e os links numa linha só, embaixo dos blocos
        links.setSpacing(2 * tema.ESPACO)
        links.addWidget(self.selo, 1)
        links.addWidget(self.botao_cotacoes)
        links.addWidget(self.botao_meta_aporte)
        coluna.addLayout(links)
        return topo

    def _montar_grafico(self) -> Cartao:
        self._cartao_grafico = Cartao("Patrimônio no ano", "")
        self._cartao_grafico.setMinimumHeight(340)
        self.grafico = PainelPatrimonio()
        self._cartao_grafico.corpo.addWidget(self.grafico, 1)
        return self._cartao_grafico

    def _montar_composicao(self) -> Cartao:
        self._cartao_composicao = Cartao("Composição da carteira")
        self.composicao = PainelRosca("total", largura_lado_a_lado=LARGURA_ROSCA_LADO_A_LADO)
        self.composicao.setMinimumHeight(260)
        self._cartao_composicao.corpo.addWidget(self.composicao, 1)
        return self._cartao_composicao

    def _montar_lista(self) -> Cartao:
        self._cartao_lista = Cartao(
            "Seus investimentos", "Renda fixa estimada pelas taxas do Banco Central, ações e FIIs pela última cotação; tudo bruto, sem IR",
            acao=self._botoes_cadastro,
        )
        self._lista = QVBoxLayout()
        self._lista.setSpacing(tema.ESPACO + 4)
        self._cartao_lista.corpo.addLayout(self._lista)
        self._vazio = EstadoVazio(
            "lista", "Nenhum investimento ainda", "Cadastre um CDB, uma caixinha ou um título do Tesouro pra acompanhar o rendimento"
        )
        self._vazio.setMinimumHeight(200)
        self._cartao_lista.corpo.addWidget(self._vazio)
        self.botao_encerrados = QPushButton()
        self.botao_encerrados.setObjectName("BotaoLink")
        self.botao_encerrados.setCursor(Qt.CursorShape.PointingHandCursor)
        self.botao_encerrados.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.botao_encerrados.clicked.connect(lambda: self.mostrar_encerrados(not self._mostrar_encerrados))
        self._cartao_lista.corpo.addWidget(self.botao_encerrados, 0, Qt.AlignmentFlag.AlignLeft)
        self._rodape = QHBoxLayout()
        self._cartao_lista.corpo.addLayout(self._rodape)
        return self._cartao_lista

    def _montar_proventos(self) -> Cartao:
        self._cartao_proventos = Cartao("Proventos", "Dividendos, JCP e rendimentos de ações e FIIs")
        self._recebidos = NumeroDestaque("Recebidos no ano", "", "")
        self._estimativa = NumeroDestaque("Próximos 12 meses (estimativa)", "", "pelo que cada cota pagou nos últimos 12 meses")
        grade = GradeResponsiva(largura_minima_item=LARGURA_MINIMA_NUMERO, espaco=3 * tema.ESPACO)
        grade.adicionar(self._recebidos)
        grade.adicionar(self._estimativa)
        self._cartao_proventos.corpo.addWidget(grade)
        self.grafico_proventos = PainelProventos()
        self.grafico_proventos.setMinimumHeight(260)
        self._cartao_proventos.corpo.addWidget(self.grafico_proventos, 1)
        return self._cartao_proventos

    # --- Grandark ---------------------------------------------------------------------
    def _aplicar_tema(self) -> None:
        """A lista e os botões servem aos dois arranjos: ao trocar de tema, mudam de lugar."""
        ativo = tema.modo_atual == "grandark"
        if ativo == self._grandark:
            return
        self._grandark = ativo
        for w in (self._titulo, self.mira, self.detalhe):
            w.setVisible(ativo)
        for w in (self._resumo, self._cartao_grafico, self._cartao_composicao, self._cartao_proventos, self._cartao_lista.subtitulo):
            w.setVisible(not ativo)
        cabecalho = self._cartao_lista.layout().itemAt(0).layout()
        cabecalho.removeWidget(self._botoes_cadastro)
        vestir_cartao(self._cartao_lista, "briefcase", ativo)
        if ativo:
            self._corpo.addWidget(self._cartao_lista, 0, Qt.AlignmentFlag.AlignTop)
            self._cartao_lista.corpo.insertWidget(0, self._botoes_cadastro, 0, Qt.AlignmentFlag.AlignLeft)
            self._rodape.addWidget(self.botao_encerrados)
            self._rodape.addWidget(self.botao_cotacoes)
            self._rodape.addStretch(1)
        else:
            self._coluna.insertWidget(self._coluna.indexOf(self._linha_graficos) + 1, self._cartao_lista)
            cabecalho.addWidget(self._botoes_cadastro, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)
            self._cartao_lista.corpo.insertWidget(self._cartao_lista.corpo.count() - 1, self.botao_encerrados, 0, Qt.AlignmentFlag.AlignLeft)
            self._links.insertWidget(1, self.botao_cotacoes)
            while self._rodape.count():
                self._rodape.takeAt(0)
        if ativo:
            self._cartao_lista.layout().setContentsMargins(26, 23, 26, 14)
            self._cartao_lista.layout().setSpacing(14)
        self._lista.setSpacing(2 if ativo else tema.ESPACO + 4)
        foco = Qt.FocusPolicy.StrongFocus if ativo else Qt.FocusPolicy.NoFocus
        for botao in (self.botao_encerrados, self.botao_cotacoes):
            botao.setFocusPolicy(foco)
        self._dispor(self.viewport().width())

    def _dispor(self, largura: int) -> None:
        estreita = largura < LARGURA_LADO_A_LADO
        direcao = QBoxLayout.Direction.TopToBottom if estreita else QBoxLayout.Direction.LeftToRight
        for linha in (self._linha_graficos, self._corpo):
            linha.setDirection(direcao)
        m, margem = 3 * tema.ESPACO, margem_lateral(largura)
        self._coluna.setContentsMargins(*((margem, 25, margem, 40) if self._grandark else (m, m, m, m)))
        self._coluna.setSpacing(20 if self._grandark else m)
        for i, peso in enumerate((0, 0) if estreita else (54, 46)):
            self._corpo.setStretch(i, peso)
        self.mira.dispor(estreita)

    def _carregar_grandark(self, hoje: date, r: investimentos.ResumoInvestimentos, ativas: list[Posicao | dict]) -> None:
        ganhos = [
            (_ativo_de(p).ticker or _ativo_de(p).nome, p["resultado"]) if isinstance(p, dict) else (p.ativo.nome, p.rendimento)
            for p in ativas if (p["resultado"] is not None if isinstance(p, dict) else p.aportado)
        ]
        estimativa = renda_variavel.estimar_proventos_carteira(self.conn, hoje)
        self._sem_cotacao = sum(isinstance(p, dict) and p["cotacao"] is None and p["quantidade"] > 0 for p in ativas)
        nota, alerta = nota_da_carteira(self.conn, self._status, self._atualizando, self._sem_cotacao)
        self._dados = DadosCarteira(
            hoje=hoje, total=r.patrimonio["total"],
            tipos=[(t, NOMES_TIPO[t], sum(_valor_no_total(p) for p in ativas if _ativo_de(p).tipo == t)) for t in ORDEM_DOS_GRUPOS],
            meses=investimentos.por_mes(self.conn, hoje), progresso=r.progresso, rende=r.rendimento_ano.centavos, pct_cdi=r.pct_cdi,
            ganhos=sorted(ganhos, key=lambda g: -g[1]), recebidos=renda_variavel.proventos_recebidos_no_ano(self.conn, hoje),
            proventos=renda_variavel.proventos_por_mes(self.conn, hoje),
            estimados=[(date.fromisoformat(f"{m}-01"), int(c)) for m, c in zip(estimativa["mes"], estimativa["centavos"], strict=True)],
            previsao=r.previsao, nota=nota, alerta=alerta, dica=texto_do_selo(self.conn, self._status, self._atualizando),
        )
        self.mira.definir(self._dados)
        self.detalhe.definir(self._dados)

    # --- Dados ------------------------------------------------------------------------
    def recarregar(self) -> None:
        hoje = self._hoje()
        self._aplicar_tema()
        r = investimentos.resumo(self.conn, hoje)
        posicoes = investimentos.listar(self.conn, hoje, incluir_encerrados=True)
        acoes = renda_variavel.listar(self.conn, hoje, incluir_encerrados=True)
        ativas = [p for p in posicoes if p.ativo.ativo] + [p for p in acoes if p["ativo"].ativo]
        encerrados = [p for p in posicoes if not p.ativo.ativo] + [p for p in acoes if not p["ativo"].ativo]

        if self._grandark:
            self._carregar_grandark(hoje, r, ativas)
        else:
            self._carregar_classico(hoje, r, ativas, [p for p in acoes if p["ativo"].ativo])

        self._esvaziar()
        if not self._grandark and (ativas or (self._mostrar_encerrados and encerrados)):
            self._lista.addWidget(CabecalhoTabela())
        for tipo in ORDEM_DOS_GRUPOS:
            grupo = [p for p in ativas if _ativo_de(p).tipo == tipo]
            if self._grandark and grupo:
                self._lista.addWidget(TituloGrupo(tipo, NOMES_TIPO[tipo], sum(map(_valor_no_total, grupo))))
            for p in grupo:
                self._lista.addWidget(self._montar_linha(p))
        if self._mostrar_encerrados and encerrados:
            self._lista.addWidget(_rotulo("Encerrados", "GrupoNome"))
            for p in encerrados:
                self._lista.addWidget(self._montar_linha(p))
        self._aplicar_colunas()
        self._vazio.setVisible(not ativas)
        self.botao_encerrados.setVisible(bool(encerrados))
        self.botao_encerrados.setText(
            "Esconder encerrados" if self._mostrar_encerrados else f"Mostrar encerrados ({len(encerrados)})"
        )

    def _carregar_classico(
        self, hoje: date, r: investimentos.ResumoInvestimentos, ativas: list[Posicao | dict], acoes: list[dict]
    ) -> None:
        self._carregar_numeros(r)
        self._cartao_grafico.titulo.setText(f"Patrimônio em {hoje.year}")
        self.grafico.definir(investimentos.serie_patrimonio_no_ano(self.conn, hoje), hoje.year)
        self._carregar_selo()

        self._carregar_proventos(hoje, acoes)
        por_tipo = pd.DataFrame(
            [(NOMES_TIPO[_ativo_de(p).tipo], _valor_do_grupo(p)) for p in ativas], columns=["categoria", "centavos"]
        ).groupby("categoria", as_index=False)["centavos"].sum()
        por_tipo = por_tipo[por_tipo["centavos"] > 0]
        self.composicao.definir(top_com_outros(por_tipo), hoje.year, hoje.month, True,
                                vazio=("Nada aplicado ainda", "Cadastre um investimento pra ver a divisão"))

    def _carregar_numeros(self, r: investimentos.ResumoInvestimentos) -> None:
        pat = r.patrimonio
        self._patrimonio.definir(formatar_brl(pat["total"]), "investimentos + caixinhas")
        self._aporte.definir(formatar_brl(r.progresso.aportado), texto_do_aporte(r.progresso))
        self._aporte_ativos.setTexto(texto_por_ativo(r.progresso.por_ativo))  # a dica mostra o texto inteiro
        self._aporte_ativos.setVisible(bool(r.progresso.por_ativo))
        rend = r.rendimento_ano
        self._rendimento.definir(
            _brl_com_sinal(rend.centavos), _pct(rend.percentual, sinal=True) + " sobre o aplicado" if rend.percentual is not None else "ainda sem aplicações"
        )
        if r.pct_cdi is None:
            self._pilula_cdi.setVisible(False)
        else:
            self._pilula_cdi.definir(f"{r.pct_cdi:.0f}% do CDI", "bom" if r.pct_cdi >= 100 else "neutra")
            self._pilula_cdi.setToolTip("O que rendeu no ano comparado ao que o mesmo dinheiro teria rendido a 100% do CDI")
            self._pilula_cdi.setVisible(True)
        self._rendimento.setToolTip("Só renda fixa e Tesouro: ações e FIIs variam com o preço e aparecem no resultado de cada um")
        self._previsao.definir(formatar_brl(r.previsao["total"]), texto_da_previsao(r.previsao))
        self._previsao.setToolTip(explicacao_da_previsao(r.previsao))

    def _carregar_proventos(self, hoje: date, ativas: list[dict]) -> None:
        """O cartão Proventos: só aparece quando há ação ou FII ativo."""
        self._cartao_proventos.setVisible(bool(ativas))
        if not ativas:
            return
        estimativa = renda_variavel.estimar_proventos_carteira(self.conn, hoje)
        self._recebidos.definir(
            formatar_brl(renda_variavel.proventos_recebidos_no_ano(self.conn, hoje)), f"em {hoje.year}, até hoje"
        )
        self._estimativa.definir(formatar_brl(int(estimativa["centavos"].sum())))
        self.grafico_proventos.definir(estimativa)

    def _carregar_selo(self) -> None:
        self.selo.setText(texto_do_selo(self.conn, self._status, self._atualizando))
        if self._grandark and self._dados is not None:
            nota, alerta = nota_da_carteira(self.conn, self._status, self._atualizando, self._sem_cotacao)
            self._dados = replace(self._dados, nota=nota, alerta=alerta, dica=self.selo.text())
            self.mira.definir(self._dados)

    def definir_status(self, status: dict | None = None, atualizando: bool = False) -> None:
        """Chamado pela janela: o resultado da última busca de taxas (ou que uma está em andamento)."""
        self._status, self._atualizando = status, atualizando
        self._carregar_selo()

    def _esvaziar(self) -> None:
        while self._lista.count():
            widget = self._lista.takeAt(0).widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

    def _montar_linha(self, p: Posicao | dict) -> LinhaInvestimento:
        cartao = self._montar_cartao(p)
        linha = (LinhaCompacta if self._grandark else LinhaInvestimento)(p, cartao, _ativo_de(p).id in self._abertas)
        linha.alternada.connect(self.alternar_linha)
        return linha

    def linhas(self) -> list[LinhaInvestimento]:
        return self.findChildren(LinhaInvestimento)

    def _linha(self, ativo_id: int) -> LinhaInvestimento | None:
        return next((x for x in self.linhas() if x.id_ativo == ativo_id), None)

    def alternar_linha(self, ativo_id: int) -> None:
        """Clique na linha: abre ou fecha o cartão completo embaixo dela (fica assim ao recarregar)."""
        self._abrir_linha(ativo_id, ativo_id not in self._abertas)

    def _abrir_linha(self, ativo_id: int, aberta: bool = True) -> None:
        (self._abertas.add if aberta else self._abertas.discard)(ativo_id)
        if (linha := self._linha(ativo_id)) is not None:
            linha.abrir(aberta)

    def _montar_cartao(self, p: Posicao | dict) -> CartaoAtivo | CartaoAcao:
        if isinstance(p, dict):
            return self._montar_cartao_acao(p)
        cartao = CartaoAtivo(p)
        cartao.aportar.connect(lambda i: self.abrir_form(i, "aportar"))
        cartao.resgatar.connect(lambda i: self.abrir_form(i, "resgatar"))
        cartao.atualizar_saldo.connect(lambda i: self.abrir_form(i, "saldo"))
        cartao.editar.connect(self.editar_investimento)
        cartao.encerrar.connect(self.encerrar)
        cartao.reativar.connect(self.reativar)
        cartao.ver_metas.connect(self.ver_metas.emit)
        cartao.movimento.connect(self._movimento)
        self._ligar_historico(cartao)
        return cartao

    def _ligar_historico(self, cartao: CartaoAtivo | CartaoAcao) -> None:
        """Histórico de operações do ativo: abre e fecha no cartão; salvar e excluir gravam e recarregam a aba."""
        cartao.historico.connect(self.alternar_historico)
        cartao.lista_historico.salvar.connect(lambda dados, i=cartao.id_ativo: self._salvar_operacao(i, dados))
        cartao.lista_historico.excluir.connect(lambda fonte, op, i=cartao.id_ativo: self._excluir_operacao(i, fonte, op))
        if cartao.id_ativo in self._historicos_abertos:
            cartao.mostrar_historico(investimentos.historico(self.conn, cartao.id_ativo))

    def _montar_cartao_acao(self, p: dict) -> CartaoAcao:
        cartao = CartaoAcao(p)
        cartao.comprar.connect(lambda i: self.abrir_form_acao(i, "comprar"))
        cartao.vender.connect(lambda i: self.abrir_form_acao(i, "vender"))
        cartao.provento.connect(lambda i: self.abrir_form_acao(i, "provento"))
        cartao.editar.connect(self.editar_investimento)
        cartao.encerrar.connect(self.encerrar)
        cartao.reativar.connect(self.reativar)
        cartao.operacao.connect(self._operacao_rv)
        self._ligar_historico(cartao)
        return cartao

    def cartoes(self) -> list[CartaoAtivo]:
        return self.findChildren(CartaoAtivo)

    def cartao_do_ativo(self, ativo_id: int) -> CartaoAtivo | None:
        return next((c for c in self.cartoes() if c.id_ativo == ativo_id), None)

    def cartoes_acoes(self) -> list[CartaoAcao]:
        return self.findChildren(CartaoAcao)

    def cartao_da_acao(self, ativo_id: int) -> CartaoAcao | None:
        return next((c for c in self.cartoes_acoes() if c.id_ativo == ativo_id), None)

    # --- Ações ------------------------------------------------------------------------------
    def mostrar_encerrados(self, mostrar: bool) -> None:
        self._mostrar_encerrados = mostrar
        self.recarregar()

    def _contas_do_formulario(self) -> list[tuple[int, str]]:
        return [(c["id"], c["nome"]) for c in cadastros.contas_por_tipo(self.conn, ("corrente", "dinheiro"))]

    def abrir_form(self, ativo_id: int, tipo: str) -> None:
        """Abre o formulário na linha do investimento; só um fica aberto por vez."""
        self._fechar_formularios(menos=ativo_id)
        cartao = self.cartao_do_ativo(ativo_id)
        if cartao is not None:
            self._abrir_linha(ativo_id)
            cartao.abrir_form(tipo, self._hoje(), self._contas_do_formulario())

    def _fechar_formularios(self, menos: int | None = None) -> None:
        for c in self.cartoes() + self.cartoes_acoes():
            if c.id_ativo != menos:
                c.fechar_form()

    def abrir_form_acao(self, ativo_id: int, modo: str) -> None:
        """Abre Comprar, Vender ou Provento na linha da ação ou FII; só um formulário fica aberto por vez."""
        self._fechar_formularios(menos=ativo_id)
        cartao = self.cartao_da_acao(ativo_id)
        if cartao is not None:
            self._abrir_linha(ativo_id)
            cartao.abrir_form(modo, self._hoje(), self._contas_do_formulario())

    def _operacao_rv(self, ativo_id: int, dados: dict) -> None:
        """Grava a compra, venda ou provento do formulário. Erro de regra fica dentro do formulário."""
        cartao = self.cartao_da_acao(ativo_id)
        try:
            ticker = investimentos.obter(self.conn, ativo_id).ticker
            modo, conta = dados["modo"], dados["conta_id"]
            if modo == "comprar":
                renda_variavel.comprar(self.conn, ativo_id, dados["data"], dados["quantidade"], dados["preco"], dados["taxas"], conta)
                mensagem = f"Compra registrada: {ticker}"
            elif modo == "vender":
                renda_variavel.vender(self.conn, ativo_id, dados["data"], dados["quantidade"], dados["preco"], dados["taxas"], conta)
                mensagem = f"Venda registrada: {ticker}"
            else:
                renda_variavel.registrar_provento(self.conn, ativo_id, dados["tipo"], dados["data"], dados["preco"], conta)
                mensagem = f"{renda_variavel.NOMES_PROVENTO[dados['tipo']]} registrado: {ticker}"
        except ValueError as erro:
            if cartao is not None:
                cartao.form.mostrar_erro(str(erro))
            return
        self._avisar(mensagem)
        self._focar_linha(ativo_id)

    def _focar_linha(self, ativo_id: int) -> None:
        """A lista foi refeita: o foco do teclado volta para a linha do investimento."""
        if isinstance(linha := self._linha(ativo_id), LinhaCompacta):
            linha.focar()

    def _cartao_qualquer(self, ativo_id: int) -> CartaoAtivo | CartaoAcao | None:
        return self.cartao_do_ativo(ativo_id) or self.cartao_da_acao(ativo_id)

    def alternar_historico(self, ativo_id: int) -> None:
        """"Histórico": mostra ou esconde as operações do ativo na própria linha."""
        cartao = self._cartao_qualquer(ativo_id)
        if cartao is None:
            return
        if ativo_id in self._historicos_abertos:
            self._historicos_abertos.discard(ativo_id)
            cartao.mostrar_historico(None)
        else:
            self._historicos_abertos.add(ativo_id)
            self._abrir_linha(ativo_id)
            cartao.mostrar_historico(investimentos.historico(self.conn, ativo_id))

    def _salvar_operacao(self, ativo_id: int, d: dict) -> None:
        """Grava a correção de uma operação. Erro de regra fica dentro do formulário."""
        try:
            if d["fonte"] == "mov":
                investimentos.editar_movimentacao(self.conn, d["id"], valor=d["valor"], data=d["data"])
            else:
                renda_variavel.editar_operacao(
                    self.conn, d["id"], data=d["data"], quantidade=d["quantidade"], preco=d["preco"], taxas=d["taxas"], valor=d["valor"]
                )
        except ValueError as erro:
            self._erro_no_historico(ativo_id, str(erro))
            return
        self._avisar("Operação corrigida")

    def _excluir_operacao(self, ativo_id: int, fonte: str, operacao_id: int) -> None:
        try:
            if fonte == "mov":
                investimentos.excluir_movimentacao(self.conn, operacao_id)
            else:
                renda_variavel.excluir_operacao(self.conn, operacao_id)
        except ValueError as erro:
            self._erro_no_historico(ativo_id, str(erro))
            return
        self._avisar("Operação excluída")

    def _erro_no_historico(self, ativo_id: int, texto: str) -> None:
        cartao = self._cartao_qualquer(ativo_id)
        if cartao is not None:
            cartao.lista_historico.mostrar_erro(texto)

    def _movimento(self, ativo_id: int, tipo: str, centavos: int, conta_id: int, data: date) -> None:
        cartao = self.cartao_do_ativo(ativo_id)
        try:
            nome = investimentos.obter(self.conn, ativo_id).nome
            if tipo == "aportar":
                investimentos.aportar(self.conn, ativo_id, centavos, conta_id, data)
                mensagem = f"Aportado {formatar_brl(centavos)} em {nome}"
            elif tipo == "resgatar":
                investimentos.resgatar(self.conn, ativo_id, centavos, conta_id, data)
                mensagem = f"Resgatado {formatar_brl(centavos)} de {nome}"
            else:
                investimentos.registrar_saldo_real(self.conn, ativo_id, centavos, data)
                mensagem = f"Saldo de {nome} atualizado para {formatar_brl(centavos)}"
        except ValueError as erro:
            if cartao is not None:
                cartao.form.mostrar_erro(str(erro))
            return
        self._avisar(mensagem)
        self._focar_linha(ativo_id)

    def encerrar(self, ativo_id: int) -> None:
        try:
            nome = investimentos.obter(self.conn, ativo_id).nome
            investimentos.encerrar(self.conn, self._hoje(), ativo_id)
        except ValueError as erro:  # ainda há dinheiro ou cotas: o aviso aparece na própria linha
            cartao = self.cartao_do_ativo(ativo_id)
            if cartao is not None:
                cartao.abrir_form("resgatar", self._hoje(), self._contas_do_formulario())
                cartao.form.mostrar_erro(str(erro))
            elif (acao := self.cartao_da_acao(ativo_id)) is not None:
                self.abrir_form_acao(ativo_id, "vender")
                acao.form.mostrar_erro(str(erro))
            return
        self._avisar(f"Investimento encerrado: {nome}")

    def reativar(self, ativo_id: int) -> None:
        investimentos.reativar(self.conn, ativo_id)
        self._avisar(f"Investimento reativado: {investimentos.obter(self.conn, ativo_id).nome}")

    def _avisar(self, mensagem: str) -> None:
        self.recarregar()
        self.alterado.emit(mensagem)

    # --- Diálogos ---------------------------------------------------------------------------
    def _abrir_dialogo(self, ativo_id: int | None) -> DialogoAtivo | None:
        try:
            dialogo = DialogoAtivo(self.conn, ativo_id, parent=self, hoje=self._hoje())
        except ValueError:  # o investimento sumiu
            self.recarregar()
            return None
        dialogo.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialogo.gravado.connect(self._avisar)
        dialogo.finished.connect(lambda _codigo: setattr(self, "dialogo", None))
        self.dialogo = dialogo
        dialogo.open()
        return dialogo

    def importar_b3(self, caminho: str | None = None) -> DialogoImportarB3:
        """"Importar da B3": abre a janela (já com a prévia de `caminho`, se dado)."""
        dialogo = DialogoImportarB3(self.conn, parent=self, hoje=self._hoje())
        dialogo.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialogo.gravado.connect(self._avisar)
        dialogo.finished.connect(lambda _codigo: setattr(self, "dialogo_b3", None))
        self.dialogo_b3 = dialogo
        dialogo.open()
        if caminho:
            dialogo.carregar(caminho)
        return dialogo

    def abrir_cotacoes(self) -> DialogoCotacoes:
        """"Cotações…": o token da brapi."""
        dialogo = DialogoCotacoes(self.conn, parent=self)
        dialogo.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialogo.alterado.connect(self.cotacoes_alteradas)
        dialogo.finished.connect(lambda _codigo: setattr(self, "dialogo_cotacoes", None))
        self.dialogo_cotacoes = dialogo
        dialogo.open()
        return dialogo

    def abrir_meta_aporte(self) -> DialogoMetaAporte:
        """"Meta de aporte…": a meta mensal; ao salvar, os números e o gráfico se refazem."""
        dialogo = DialogoMetaAporte(self.conn, parent=self)
        dialogo.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialogo.alterado.connect(self.recarregar)
        dialogo.open()
        return dialogo

    def novo_investimento(self) -> DialogoAtivo | None:
        """"Novo investimento"."""
        return self._abrir_dialogo(None)

    def editar_investimento(self, ativo_id: int) -> DialogoAtivo | None:
        return self._abrir_dialogo(ativo_id)

    def resizeEvent(self, evento) -> None:
        self._dispor(evento.size().width())
        self._colunas_completas = evento.size().width() >= LARGURA_COLUNAS_COMPLETAS
        self._aplicar_colunas()
        super().resizeEvent(evento)

    def _aplicar_colunas(self) -> None:
        for w in self.findChildren(LinhaInvestimento) + self.findChildren(CabecalhoTabela):
            for c in w.opcionais:
                c.setVisible(self._colunas_completas)
