"""Janela principal (docs/design/telas.md): abas "Início", "Assinaturas/fixos", "Cartões", "Metas" e "Investimentos".

Início: resumo (o "Livre" em destaque), painel (gráficos do mês escolhido, ou os próximos meses) e recentes (sempre
"agora"), em 2 colunas ou 1.
`atualizar()` gera as recorrentes do mês, recarrega tudo e pede (em segundo plano) as taxas do Banco Central; os
diálogos chamam depois de salvar ou excluir.

O cabeçalho (marca, abas, mês, Contas, Categorias e Novo lançamento) se reorganiza pela largura: numa linha só; em duas (a marca
e os botões em cima, as abas e o mês embaixo); ou em três (o mês na terceira). Quem decide é a largura mínima que
cada arranjo realmente pede, medida uma vez, então nada é espremido nem cortado.
"""

import sqlite3
from datetime import date

import pandas as pd
from PySide6.QtCore import QEvent, QPointF, Qt, Signal
from PySide6.QtGui import QActionGroup, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from meu_cofre import db, lancamentos, recorrentes, relatorio_automatico, relatorio_mensal, relatorios
from meu_cofre.lancamentos import formatar_brl, formatar_brl_inteiro, nome_com_final
from meu_cofre.ui import logos, tema
from meu_cofre.ui.componentes import (
    BotaoIcone,
    BotaoMenu,
    BotaoPrimario,
    BotaoSecundario,
    Cartao,
    ItemLancamento,
    NumeroDestaque,
    Pilula,
    Segmentado,
)
from meu_cofre.ui.aba_cartoes import AbaCartoes
from meu_cofre.ui.aba_investimentos import AbaInvestimentos
from meu_cofre.ui.aba_metas import AbaMetas
from meu_cofre.ui.aba_recorrentes import AbaRecorrentes
from meu_cofre.ui.atualizador import AtualizadorIndicadores
from meu_cofre.ui.dialogo_a_categorizar import DialogoACategorizar
from meu_cofre.ui.dialogo_categorias import DialogoCategorias
from meu_cofre.ui.dialogo_contas import DialogoContas
from meu_cofre.ui.dialogo_lancamento import DialogoLancamento
from meu_cofre.ui.dialogo_relatorio import DialogoRelatorio
from meu_cofre.ui.grandark import BarraGrandark, FluxoAcumulado, IconeTitulo, LegendaFluxo, ResumoInicio, SaldoInicio, icone, margem_lateral
from meu_cofre.ui.orbita import Orbita
from meu_cofre.ui.graficos import (
    MESES_CURTOS,
    OPCAO_FLUXO,
    OPCAO_PROXIMOS,
    OPCAO_ROSCA,
    EstadoVazio,
    PainelGraficos,
    nome_do_mes,
)

LARGURA_DUAS_COLUNAS = 1100  # abaixo disso, RECENTES desce para baixo do RESUMO
ABA_INICIO, ABA_RECORRENTES, ABA_CARTOES, ABA_METAS, ABA_INVESTIMENTOS = (
    "Início", "Assinaturas/fixos", "Cartões", "Metas", "Investimentos",
)
ABAS = {
    "inicio": ABA_INICIO, "recorrentes": ABA_RECORRENTES, "cartoes": ABA_CARTOES, "metas": ABA_METAS,
    "investimentos": ABA_INVESTIMENTOS,
}
OPCOES_PAINEL = [OPCAO_FLUXO, OPCAO_ROSCA, OPCAO_PROXIMOS]
MESES_PROXIMOS = 6
OPCOES_RECENTES = {"Todos": "todos", "Entradas": "entradas", "Saídas": "saidas"}
VAZIO_RECENTES = {
    "todos": "Nenhum lançamento ainda",
    "entradas": "Nenhuma entrada ainda",
    "saidas": "Nenhuma saída ainda",
}


def _data_curta(dia: date, hoje: date) -> str:
    """"hoje", "ontem" ou "27 out"."""
    if dia == hoje:
        return "hoje"
    if (hoje - dia).days == 1:
        return "ontem"
    return f"{dia.day} {MESES_CURTOS[dia.month - 1]}"


def _sem_quebra(texto: str) -> str:
    """Troca o espaço de "R$ 1.267" por um que não quebra a linha (o valor não se parte no meio)."""
    return texto.replace(" ", "\u00a0")


class PilulaClicavel(Pilula):
    """Pílula que abre algo ao clicar (ex.: "3 a categorizar")."""

    clicada = Signal()

    def __init__(self, texto: str, variante: str = "neutra"):
        super().__init__(texto, variante)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, evento) -> None:
        self.clicada.emit()


class JanelaPrincipal(QMainWindow):
    """Tela inicial: painel (gráficos), resumo e recentes, com layout de 2 colunas ou 1 coluna."""

    def __init__(self, conn: sqlite3.Connection, hoje: date | None = None):
        """`hoje` fixa a data (testes e screenshots); sem ele, vale a data do computador."""
        super().__init__()
        self.conn = conn
        self._hoje_fixo = hoje
        self.setWindowTitle("meu-cofre")
        self.setMinimumSize(640, 400)  # cabeçalho: marca + Contas + Categorias + Novo lançamento
        self.resize(1400, 900)

        self._duas_colunas: bool | None = None
        self._arranjo_cabecalho: int | None = None  # 1, 2 ou 3 linhas
        self._largura_do_arranjo: dict[tuple[bool, int], int] = {}
        self.dialogo: DialogoLancamento | None = None  # diálogo aberto (se houver)
        self.dialogo_contas: DialogoContas | None = None
        self.dialogo_categorias: DialogoCategorias | None = None
        self.dialogo_a_categorizar: DialogoACategorizar | None = None
        hoje = self._hoje()
        self._mes = (hoje.year, hoje.month)  # mês mostrado no painel
        self._montar()
        self._atualizador = AtualizadorIndicadores(self.conn, self._hoje, parent=self)
        self._atualizador.concluido.connect(self._taxas_atualizadas)
        self._atalho_novo = QShortcut(QKeySequence("Ctrl+N"), self, activated=self.novo_lancamento)
        self._atalho_relatorio = QShortcut(QKeySequence("Ctrl+R"), self, activated=self.abrir_relatorio)
        self._atalhos_abas = [  # Ctrl+1..5 na ordem das abas
            QShortcut(QKeySequence(f"Ctrl+{i}"), self, activated=lambda n=nome: self.mostrar_aba(n))
            for i, nome in enumerate(ABAS, 1)
        ]
        self._aplicar_tema_inicio()
        self.atualizar()
        self._avisar_relatorio_novo()

    def _hoje(self) -> date:
        return self._hoje_fixo or date.today()

    # --- Montagem ----------------------------------------------------------------
    def _montar(self) -> None:
        raiz = QWidget()
        self.setCentralWidget(raiz)
        coluna = QVBoxLayout(raiz)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(0)
        coluna.addWidget(self._montar_cabecalho())
        self.barra_grandark = BarraGrandark(ABAS)
        coluna.addWidget(self.barra_grandark)
        self.barra_grandark.navegar.connect(self.mostrar_aba)
        self.barra_grandark.novo.clicked.connect(self.novo_lancamento)
        ajustes = self.barra_grandark.ajustes
        ajustes.acao("Contas e cartões…", self.abrir_contas)
        ajustes.acao("Categorias…", self.abrir_categorias)
        ajustes.acao("Relatório do mês…", self.abrir_relatorio)
        ajustes.separador()
        ajustes.menu().addMenu("Tema").addActions(list(self.acoes_tema.values()))

        self._conteudo = QWidget()
        self._conteudo.setObjectName("Conteudo")
        self._grade = QGridLayout(self._conteudo)
        m = 3 * tema.ESPACO
        self._grade.setContentsMargins(m, m, m, m)
        self._grade.setSpacing(m)

        self._cartao_painel = self._montar_painel()
        self._cartao_resumo = self._montar_resumo()
        self.acao_paisagem = ajustes.acao("Órbita no Início", self._alternar_paisagem)
        self.acao_paisagem.setCheckable(True)
        self._livre.paisagem = db.ler_preferencia(self.conn, "paisagem_grandark", "1") == "1"
        self.acao_paisagem.setChecked(self._livre.paisagem)
        self._cartao_recentes = self._montar_recentes()

        rolagem = QScrollArea()
        rolagem.setWidgetResizable(True)
        rolagem.setFrameShape(QFrame.Shape.NoFrame)
        rolagem.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        rolagem.setWidget(self._conteudo)

        self.aba_recorrentes = AbaRecorrentes(self.conn, self._hoje)
        self.aba_recorrentes.alterado.connect(self._lancamento_gravado)
        self.aba_recorrentes.criar_meta.connect(self._meta_da_economia)
        self.aba_cartoes = AbaCartoes(self.conn, self._hoje)
        self.aba_cartoes.alterado.connect(self._lancamento_gravado)
        self.aba_metas = AbaMetas(self.conn, self._hoje)
        self.aba_metas.alterado.connect(self._lancamento_gravado)
        self.aba_investimentos = AbaInvestimentos(self.conn, self._hoje)
        self.aba_investimentos.alterado.connect(self._lancamento_gravado)
        self.aba_investimentos.ver_metas.connect(lambda: self.mostrar_aba("metas"))
        self.aba_investimentos.cotacoes_alteradas.connect(self._cotacoes_alteradas)
        self._paginas = QStackedWidget()
        self._dados = QStackedWidget()
        self._dados.setObjectName("InicioGrandark")
        self._dados.addWidget(rolagem)
        oculto = QWidget()
        centro = QVBoxLayout(oculto)
        centro.addStretch()
        self._olho_fechado = Orbita(oculto, privado=True)
        self._olho_fechado.clicked.connect(self.barra_grandark.olho.click)
        centro.addWidget(self._olho_fechado, 0, Qt.AlignmentFlag.AlignCenter)
        centro.addWidget(QLabel("Dados ocultos"), 0, Qt.AlignmentFlag.AlignCenter)
        centro.addStretch()
        self._dados.addWidget(oculto)
        self.barra_grandark.olho.toggled.connect(self._privacidade)
        self._paginas.addWidget(self._dados)
        self._acoes_inicio = QWidget(self._conteudo)
        self._linha_acoes = QHBoxLayout(self._acoes_inicio)
        self._linha_acoes.setContentsMargins(0, 0, 0, 0)
        self._linha_acoes.setSpacing(4)
        self._paginas.addWidget(self.aba_recorrentes)
        self._paginas.addWidget(self.aba_cartoes)
        self._paginas.addWidget(self.aba_metas)
        self._paginas.addWidget(self.aba_investimentos)
        coluna.addWidget(self._paginas, 1)

    def _montar_cabecalho(self) -> QWidget:
        self._faixa = QWidget()
        self._faixa.setObjectName("Cabecalho")
        self._faixa.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)  # sem isso o QWidget não pinta o fundo do QSS
        self._linhas_cabecalho = QVBoxLayout(self._faixa)
        m = 3 * tema.ESPACO
        self._linhas_cabecalho.setContentsMargins(m, 2 * tema.ESPACO, m, 2 * tema.ESPACO)
        self._linhas_cabecalho.setSpacing(tema.ESPACO)
        self._filas = [QHBoxLayout() for _ in range(3)]
        for fila in self._filas:
            fila.setSpacing(2 * tema.ESPACO)
            self._linhas_cabecalho.addLayout(fila)

        self.marca = QLabel("meu-cofre")
        self.marca.setObjectName("Marca")

        self.abas = Segmentado(list(ABAS.values()))
        self.abas.escolhido.connect(self._trocar_aba)

        self.botao_mes_anterior = self._botao_mes("chevron-left", "Mês anterior")
        self.botao_mes_anterior.clicked.connect(lambda: self._mudar_mes(-1))
        self.botao_mes_seguinte = self._botao_mes("chevron-right", "Próximo mês")
        self.botao_mes_seguinte.clicked.connect(lambda: self._mudar_mes(+1))
        self.rotulo_mes = QLabel()
        self.rotulo_mes.setObjectName("MesRotulo")
        self.rotulo_mes.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._navegacao_mes = (self.botao_mes_anterior, self.rotulo_mes, self.botao_mes_seguinte)

        self.botao_tema = BotaoMenu("Tema", "Escolher tema", icone="moon")
        grupo = QActionGroup(self.botao_tema)
        self.acoes_tema = {}
        for modo, rotulo in (("sistema", "Seguir o sistema"), ("claro", "Claro"), ("escuro", "Escuro"), ("grandark", "Grandark")):
            acao = self.botao_tema.acao(rotulo, lambda _=False, m=modo: self.escolher_tema(m))
            acao.setCheckable(True)
            grupo.addAction(acao)
            self.acoes_tema[modo] = acao
        self.acoes_tema[db.ler_preferencia(self.conn, "tema", "sistema")].setChecked(True)
        self.botao_contas = BotaoSecundario("Contas")
        self.botao_contas.setToolTip("Contas e cartões")
        self.botao_contas.clicked.connect(self.abrir_contas)
        self.botao_categorias = BotaoSecundario("Categorias")
        self.botao_categorias.setToolTip("Criar, renomear e desativar categorias")
        self.botao_categorias.clicked.connect(self.abrir_categorias)

        self.botao_novo = BotaoPrimario("Novo lançamento")
        self.botao_novo.setToolTip("Novo lançamento (Ctrl+N)")
        self.botao_novo.clicked.connect(self.novo_lancamento)
        return self._faixa

    def _montar_arranjo(self, arranjo: int) -> None:
        """Põe os widgets do cabeçalho em 1, 2 ou 3 linhas."""
        for fila in self._filas:
            while fila.count():
                fila.takeAt(0)
        centro = Qt.AlignmentFlag.AlignVCenter
        a, b, c = self._filas

        def pôr(fila: QHBoxLayout, *widgets: QWidget) -> None:
            for w in widgets:
                fila.addWidget(w, 0, centro)

        if arranjo == 1:
            pôr(a, self.marca)
            a.addSpacing(tema.ESPACO)
            pôr(a, self.abas)
            a.addSpacing(tema.ESPACO)
            pôr(a, *self._navegacao_mes)
            a.addStretch(1)
            pôr(a, self.botao_tema, self.botao_contas, self.botao_categorias, self.botao_novo)
            return
        pôr(a, self.marca)
        a.addStretch(1)
        pôr(a, self.botao_tema, self.botao_contas, self.botao_categorias, self.botao_novo)
        pôr(b, self.abas)
        if arranjo == 2:
            b.addSpacing(tema.ESPACO)
            pôr(b, *self._navegacao_mes)
        else:
            pôr(c, *self._navegacao_mes)
            c.addStretch(1)
        b.addStretch(1)

    def _reorganizar_cabecalho(self) -> None:
        """Escolhe o arranjo mais compacto que não aperta nada: o 1º cuja largura mínima cabe na janela.

        A largura mínima de cada arranjo (com e sem o mês, que só aparece no Início) é medida uma vez, com o
        estilo já aplicado.
        """
        nav = self._nav_deve_aparecer()
        for w in self._navegacao_mes:
            w.setVisible(nav)
        if tema.modo_atual == "grandark":
            self.barra_grandark.atualizar(self.aba_atual, self.width())
            return
        escolhido = 3
        for arranjo in (1, 2, 3):
            if (nav, arranjo) not in self._largura_do_arranjo:
                for w in self._faixa.findChildren(QWidget):
                    w.ensurePolished()
                self._montar_arranjo(arranjo)
                self._arranjo_cabecalho = None
                self._linhas_cabecalho.invalidate()  # fora do laço de eventos o tamanho em cache ficaria velho
                self._largura_do_arranjo[(nav, arranjo)] = self._linhas_cabecalho.minimumSize().width()
            if self._largura_do_arranjo[(nav, arranjo)] <= self.width():
                escolhido = arranjo
                break
        if escolhido != self._arranjo_cabecalho:
            self._montar_arranjo(escolhido)
            self._arranjo_cabecalho = escolhido

    def _nav_deve_aparecer(self) -> bool:
        """O mês é do painel da tela inicial, e só vale pros gráficos do mês."""
        return self.aba_atual == "inicio" and self.seletor_painel.atual() != OPCAO_PROXIMOS

    @staticmethod
    def _botao_mes(icone: str, dica: str) -> QPushButton:
        botao = BotaoIcone(icone, dica, "BotaoMes")
        botao.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return botao

    def _montar_painel(self) -> Cartao:
        self.seletor_painel = Segmentado(OPCOES_PAINEL)
        self.seletor_painel.escolhido.connect(self._trocar_painel)
        opcoes = QWidget()
        linha = QHBoxLayout(opcoes)
        linha.setContentsMargins(0, 0, 0, 0)
        self._legenda = LegendaFluxo()
        linha.addWidget(self._legenda)
        linha.addWidget(self.seletor_painel)
        self.menu_painel = BotaoMenu("Gráficos", "Escolher gráfico")
        for opcao in OPCOES_PAINEL:
            self.menu_painel.acao(opcao, lambda _=False, o=opcao: self.mostrar_painel(o))
        linha.addWidget(self.menu_painel)
        cartao = Cartao("Painel", acao=opcoes)
        self._icone_painel = IconeTitulo(fluxo=True)
        cartao.layout().itemAt(0).layout().insertWidget(0, self._icone_painel)
        self.fluxo_acumulado = FluxoAcumulado()
        cartao.corpo.addWidget(self.fluxo_acumulado)
        cartao.setMinimumHeight(380)
        self._painel_grafico = PainelGraficos()
        cartao.corpo.addWidget(self._painel_grafico, 1)
        return cartao

    def _montar_resumo(self) -> Cartao:
        # o relatório é sobre o mês: fica no Resumo, não no cabeçalho (que já está no limite em janelas estreitas)
        self.botao_relatorio = QPushButton("Relatório do mês…")
        self.botao_relatorio.setObjectName("BotaoLink")
        self.botao_relatorio.setCursor(Qt.CursorShape.PointingHandCursor)
        self.botao_relatorio.setToolTip("Relatório do mês pra levar a uma IA (Ctrl+R)")
        self.botao_relatorio.clicked.connect(lambda: self.abrir_relatorio())
        self.pilula_relatorio = PilulaClicavel("", "neutra")
        self.pilula_relatorio.setToolTip("O relatório do mês passado foi salvo em relatorios/ ao lado do banco: clique pra abrir")
        self.pilula_relatorio.clicada.connect(lambda: self.abrir_relatorio())
        self.pilula_relatorio.setVisible(False)
        acao = QWidget()  # o aviso de relatório pronto fica junto do link, não em cima do número da tela
        linha_acao = QHBoxLayout(acao)
        linha_acao.setContentsMargins(0, 0, 0, 0)
        linha_acao.setSpacing(2 * tema.ESPACO)
        linha_acao.addWidget(self.pilula_relatorio)
        linha_acao.addWidget(self.botao_relatorio)
        self._em_conta = NumeroDestaque("Em conta", "", "Saldo de hoje nas contas e na carteira")
        self._devo = NumeroDestaque("Devo", "", "Cartão em aberto, com parcelas futuras")
        self._gastei = NumeroDestaque("Gastei no mês", "", "")
        self._livre = SaldoInicio("Livre até o fim do mês", "", "Depois do cartão e do que ainda vai sair", destaque=True)
        self._pilula_livre = Pilula("", "neutra")
        self._livre.setObjectName("Livre")
        self._livre.adicionar(self._pilula_livre)
        return ResumoInicio(self._livre, [self._em_conta, self._gastei, self._devo], "Resumo", acao)

    def _montar_recentes(self) -> Cartao:
        self.seletor_recentes = Segmentado(list(OPCOES_RECENTES))
        self.seletor_recentes.escolhido.connect(lambda _opcao: self._carregar_recentes())
        acoes = QWidget()
        linha = QHBoxLayout(acoes)
        linha.setContentsMargins(0, 0, 0, 0)
        self._pendentes = BotaoSecundario("")
        self._pendentes.setProperty("compacto", True)
        self._pendentes.setProperty("pendencias", True)
        self._pendentes.clicked.connect(self.abrir_a_categorizar)
        self._pendentes.hide()
        linha.addWidget(self._pendentes)
        linha.addWidget(self.seletor_recentes)
        cartao = Cartao("Recentes", acao=acoes)
        self._icone_recentes = IconeTitulo(fluxo=False)
        cartao.layout().itemAt(0).layout().insertWidget(0, self._icone_recentes)
        cartao.setMinimumWidth(360)
        self.pilula_a_categorizar = PilulaClicavel("", "atencao")
        self.pilula_a_categorizar.setToolTip("Lançamentos sem categoria: clique pra categorizar")
        self.pilula_a_categorizar.clicada.connect(self.abrir_a_categorizar)
        self.botao_a_categorizar = BotaoSecundario("Categorizar")
        self.botao_a_categorizar.setProperty("compacto", True)
        self.botao_a_categorizar.clicked.connect(self.abrir_a_categorizar)
        self._aviso_a_categorizar = QWidget()  # a tarefa que se repete: a pílula diz quantos, o botão resolve
        aviso = QHBoxLayout(self._aviso_a_categorizar)
        aviso.setContentsMargins(0, 0, 0, tema.ESPACO)
        aviso.setSpacing(tema.ESPACO)
        aviso.addWidget(self.pilula_a_categorizar)
        aviso.addWidget(self.botao_a_categorizar)
        aviso.addStretch(1)
        self._aviso_a_categorizar.setVisible(False)
        cartao.corpo.addWidget(self._aviso_a_categorizar)
        self._lista = QVBoxLayout()
        self._lista.setSpacing(2)
        cartao.corpo.addLayout(self._lista)
        self._vazio_recentes = EstadoVazio("lista", dica="Ctrl+N pra lançar")
        self._vazio_recentes.setMinimumHeight(200)
        cartao.corpo.addWidget(self._vazio_recentes)
        cartao.corpo.addStretch(1)
        return cartao

    # --- Dados -----------------------------------------------------------------------
    def atualizar(self) -> None:
        """Gera o que as recorrentes devem até hoje e recarrega tudo do banco (os diálogos chamam depois de salvar)."""
        recorrentes.gerar_pendentes(self.conn, self._hoje())
        self._atualizador.disparar()  # em segundo plano; sem MEU_COFRE_SEM_REDE e no máximo a cada 20 min
        self.aba_investimentos.definir_status(self._atualizador.status, atualizando=self._atualizador.em_andamento)
        self._carregar_resumo()
        self._carregar_recentes()
        self._carregar_painel()
        self.aba_recorrentes.recarregar()
        self.aba_cartoes.recarregar()
        self.aba_metas.recarregar()
        self.aba_investimentos.recarregar()

    def _cotacoes_alteradas(self) -> None:
        """O token da brapi mudou: busca de novo já e refaz o selo."""
        self._atualizador.disparar(forcar=True)
        self.aba_investimentos.definir_status(self._atualizador.status, atualizando=self._atualizador.em_andamento)
        self.aba_investimentos.recarregar()

    def _taxas_atualizadas(self, status: dict) -> None:
        """A busca de taxas terminou (e os dados já estão gravados): refaz os números que dependem delas."""
        self.aba_investimentos.definir_status(status)
        self.aba_investimentos.recarregar()

    def _carregar_resumo(self) -> None:
        hoje = self._hoje()
        em_conta = relatorios.em_conta(self.conn, hoje)
        livre = relatorios.livre_ate_fim_do_mes(self.conn, hoje)
        self._em_conta.definir(formatar_brl(em_conta))
        self._devo.definir(formatar_brl(relatorios.devo(self.conn)))
        self._livre.definir(formatar_brl(livre))
        total, da_conta, no_cartao = relatorios.gastei_no_mes(self.conn, hoje.year, hoje.month, ate=hoje)
        self._gastei.definir(
            formatar_brl(total),
            f"{_sem_quebra(formatar_brl_inteiro(da_conta))} já saiu da conta · {_sem_quebra(formatar_brl_inteiro(no_cartao))} no cartão",
        )
        if livre < 0:
            self._pilula_livre.definir(f"{formatar_brl_inteiro(-livre)} acima do disponível", "atencao")
        else:
            por_dia = relatorios.por_dia_ate_fim_do_mes(self.conn, hoje)
            self._pilula_livre.definir(f"≈ {formatar_brl_inteiro(por_dia)} por dia", "neutra")

        grandark = tema.modo_atual == "grandark"
        for numero in (self._livre, self._em_conta, self._gastei, self._devo):
            numero.apoio.setVisible(not grandark and bool(numero.apoio.text()))
            numero.setToolTip(numero.apoio.text() if grandark else "")

        self._livre.ajustar_orbita()
        self._cartao_resumo.update()

    def _carregar_recentes(self) -> None:
        """Refaz a lista conforme o filtro Todos / Entradas / Saídas."""
        while self._lista.count():
            item = self._lista.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        filtro = OPCOES_RECENTES[self.seletor_recentes.atual()]
        hoje = self._hoje()
        df = lancamentos.recentes(self.conn, hoje, 10, filtro)
        compacto = tema.modo_atual == "grandark"
        dia_anterior = None
        for linha in df.itertuples():
            dia = _data_curta(linha.data.date(), hoje)
            if not compacto and dia != dia_anterior:  # agrupados por dia: a data sai do fim de cada linha e vira um cabeçalho
                cabecalho = QLabel(dia[:1].upper() + dia[1:])
                cabecalho.setObjectName("GrupoNome")
                cabecalho.setContentsMargins(8, 0 if dia_anterior is None else 10, 0, 2)
                self._lista.addWidget(cabecalho)
                dia_anterior = dia
            parcela = ""
            if not pd.isna(linha.parcela_total):
                parcela = f"{int(linha.parcela_atual)}/{int(linha.parcela_total)}"
            item = ItemLancamento(
                int(linha.id),
                linha.descricao,
                "A categorizar" if pd.isna(linha.categoria) else linha.categoria,  # NaN do pandas é truthy
                nome_com_final(linha.conta, linha.conta_final),
                dia if compacto else "",
                int(linha.valor_centavos),
                parcela,
                compacto=compacto,
                recorrente=not pd.isna(linha.recorrente_id),
                meta=not pd.isna(linha.meta_id),
                transferencia="" if pd.isna(linha.transferencia_destino)
                else f"{linha.conta} → {linha.transferencia_destino}",
            )
            if pd.isna(linha.meta_id):
                item.clicado.connect(self._abrir_lancamento)
            else:  # guardar/retirar de uma meta se mexe na aba Metas, não no lançamento solto
                item.clicado.connect(lambda _id: self.mostrar_aba("metas"))
            self._lista.addWidget(item)
        if compacto:
            self._ajustar_linhas()
        n_pendentes = len(lancamentos.pendentes(self.conn))
        self.pilula_a_categorizar.definir(f"{n_pendentes} a categorizar", "atencao")
        self._aviso_a_categorizar.setVisible(n_pendentes > 0 and not compacto)
        self._pendentes.setText(f"{n_pendentes} a categorizar")
        self._pendentes.setVisible(n_pendentes > 0 and compacto)
        self._vazio_recentes.definir(VAZIO_RECENTES[filtro], "Ctrl+N pra lançar")
        self._vazio_recentes.setVisible(df.empty)

    def itens_recentes(self) -> list[ItemLancamento]:
        """As linhas da lista de recentes, sem os cabeçalhos de dia (testes)."""
        widgets = (self._lista.itemAt(i).widget() for i in range(self._lista.count()))
        return [w for w in widgets if isinstance(w, ItemLancamento)]

    def _carregar_painel(self) -> None:
        ano, mes = self._mes
        hoje = self._hoje()
        mes_atual = (ano, mes) == (hoje.year, hoje.month)
        gastos_dia = relatorios.gastos_por_dia(self.conn, ano, mes, hoje if mes_atual else None)
        categorias = relatorios.gastos_top_categorias(self.conn, ano, mes)
        comprometido = relatorios.comprometido_proximos_meses(self.conn, hoje, MESES_PROXIMOS)
        self._painel_grafico.atualizar(ano, mes, mes_atual, gastos_dia, categorias, comprometido)
        if tema.modo_atual == "grandark":
            self.fluxo_acumulado.definir(relatorios.fluxo_acumulado(self.conn, ano, mes, hoje), mes)
        self.rotulo_mes.setText(nome_do_mes(ano, mes))
        self._atualizar_subtitulo_painel()
        self.botao_mes_seguinte.setEnabled(not mes_atual)

    def _atualizar_subtitulo_painel(self) -> None:
        """Só nos próximos meses: no mês, o mês já está no cabeçalho."""
        opcao = self.seletor_painel.atual()
        grandark = tema.modo_atual == "grandark"
        acumulado = grandark and opcao == OPCAO_FLUXO
        titulo = "Fluxo do mês" if acumulado else opcao
        self._cartao_painel.titulo.setText(titulo if grandark else "Painel")
        hoje = self._hoje()
        historico = self._mes != (hoje.year, hoje.month) and opcao != OPCAO_PROXIMOS
        periodo = (hoje.year, hoje.month) if opcao == OPCAO_PROXIMOS else self._mes
        self._livre.orbita.definir_mes(periodo, hoje)
        self._olho_fechado.definir_mes(periodo, hoje)
        self._cartao_resumo.titulo.setText("Hoje" if grandark else "Resumo")
        self._cartao_resumo.titulo.setVisible(not grandark or historico)
        self._cartao_painel.setMinimumHeight(0 if acumulado else 380)
        self._legenda.setVisible(acumulado)
        self.fluxo_acumulado.setVisible(acumulado)
        self._painel_grafico.setVisible(not acumulado)
        proximos = opcao == OPCAO_PROXIMOS
        self._cartao_painel.subtitulo.setText(f"Próximos {MESES_PROXIMOS} meses, só o que já está garantido" if proximos else "")
        self._cartao_painel.subtitulo.setVisible(proximos)

    def _atualizar_navegacao_mes(self) -> None:
        self._reorganizar_cabecalho()

    # --- Comportamento -----------------------------------------------------------
    def _mudar_mes(self, passo: int) -> None:
        """Navega no mês do painel; nunca passa do mês atual."""
        hoje = self._hoje()
        ano, mes = self._mes
        indice = ano * 12 + (mes - 1) + passo
        novo = (indice // 12, indice % 12 + 1)
        if novo > (hoje.year, hoje.month):
            return
        self._mes = novo
        self._carregar_painel()

    def _trocar_aba(self, rotulo: str) -> None:
        self._paginas.setCurrentIndex(list(ABAS.values()).index(rotulo))
        self._atualizar_navegacao_mes()

    def mostrar_aba(self, nome: str) -> None:
        """Troca de aba por código ("inicio", "recorrentes", "cartoes", "metas" ou "investimentos"), como se clicasse nela."""
        rotulo = ABAS[nome]
        self.abas.definir(rotulo)
        self._trocar_aba(rotulo)

    @property
    def aba_atual(self) -> str:
        return list(ABAS)[self._paginas.currentIndex()]

    def _trocar_painel(self, opcao: str) -> None:
        self._painel_grafico.mostrar(opcao)
        self._atualizar_subtitulo_painel()
        self._atualizar_navegacao_mes()

    def mostrar_painel(self, opcao: str) -> None:
        """Escolhe o gráfico do painel por código (usado no modo screenshot)."""
        self.seletor_painel.definir(opcao)
        self._trocar_painel(opcao)

    def _abrir_lancamento(self, id_lancamento: int) -> DialogoLancamento | None:
        """Clique num item dos Recentes: abre o lançamento pra ver, editar ou excluir."""
        return self._abrir_dialogo(id_lancamento)

    def novo_lancamento(self) -> DialogoLancamento | None:
        """Ctrl+N / botão: abre o diálogo de novo lançamento."""
        return self._abrir_dialogo(None)

    def _abrir_dialogo(self, id_lancamento: int | None) -> DialogoLancamento | None:
        try:
            dialogo = DialogoLancamento(self.conn, id_lancamento, parent=self, hoje=self._hoje())
        except ValueError:  # o lançamento sumiu (ex.: excluído em outro lugar)
            self.atualizar()
            return None
        dialogo.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialogo.gravado.connect(self._lancamento_gravado)
        dialogo.gerenciar_recorrente.connect(lambda _id: self.mostrar_aba("recorrentes"))
        dialogo.finished.connect(lambda _codigo: setattr(self, "dialogo", None))
        self.dialogo = dialogo
        dialogo.open()
        return dialogo

    def _privacidade(self, ocultar: bool) -> None:
        # Não animar os dados: saem da tela antes do primeiro quadro da pálpebra.
        QToolTip.hideText()
        self._dados.setCurrentIndex(int(ocultar))
        if ocultar and self._olho_fechado.isVisible():
            self._olho_fechado.fechar()

    def _alternar_paisagem(self, visivel: bool) -> None:
        db.gravar_preferencia(self.conn, "paisagem_grandark", "1" if visivel else "0")
        self._livre.paisagem = visivel
        self._livre.ajustar_orbita()
        self._olho_fechado.setVisible(visivel)
        self._cartao_resumo.update()

    def escolher_tema(self, modo: str) -> None:
        """Grava o tema e troca na hora: o QSS e a paleta mudam, e recarregar refaz gráficos e ícones na cor nova."""
        db.gravar_preferencia(self.conn, "tema", modo)
        tema.aplicar_tema(QApplication.instance(), modo)
        logos.pixmap_do_icone.cache_clear()  # os ícones sem cor de marca usam a cor do texto
        self.acoes_tema[modo].setChecked(True)
        self._aplicar_tema_inicio()
        self.atualizar()
        for w in self.findChildren(QWidget):  # quem pinta à mão relê as cores do tema
            w.update()

    def _meta_da_economia(self, nome: str, valor_centavos: int, mensal_centavos: int) -> None:
        """"Guardar numa meta" da simulação de Assinaturas: vai pra aba Metas com a meta nova já preenchida."""
        self.mostrar_aba("metas")
        self.aba_metas.nova_meta(nome=nome, valor_centavos=valor_centavos, mensal_centavos=mensal_centavos)

    def abrir_contas(self) -> DialogoContas:
        """Botão "Contas": abre a janela de contas e cartões; cada mudança recarrega esta tela."""
        dialogo = DialogoContas(self.conn, parent=self, hoje=self._hoje())
        dialogo.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialogo.alterado.connect(self._lancamento_gravado)
        dialogo.finished.connect(lambda _codigo: setattr(self, "dialogo_contas", None))
        self.dialogo_contas = dialogo
        dialogo.open()
        return dialogo

    def _avisar_relatorio_novo(self) -> None:
        """Num mês novo, grava o relatório do mês passado (se ainda não existe e há lançamentos) e avisa no Resumo."""
        ano, mes = relatorio_automatico.mes_anterior(self._hoje())
        if relatorio_automatico.caminho_do_mes(self.conn, ano, mes).exists():
            return
        if relatorio_automatico.gerar_arquivo(self.conn, ano, mes, self._hoje()):
            self.pilula_relatorio.setText(f"Relatório de {relatorio_mensal.MESES[mes - 1]} pronto")
            self.pilula_relatorio.setVisible(True)

    def abrir_relatorio(self) -> DialogoRelatorio:
        """Botão "Relatório" (Ctrl+R): a prévia do relatório do mês passado, pra copiar. Não grava nada nos lançamentos."""
        dialogo = DialogoRelatorio(self.conn, self._hoje(), parent=self)
        dialogo.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialogo.open()
        return dialogo

    def abrir_categorias(self) -> DialogoCategorias:
        """Botão "Categorias": abre a janela de categorias; cada mudança recarrega esta tela."""
        dialogo = DialogoCategorias(self.conn, parent=self)
        dialogo.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialogo.alterado.connect(self._lancamento_gravado)
        dialogo.finished.connect(lambda _codigo: setattr(self, "dialogo_categorias", None))
        self.dialogo_categorias = dialogo
        dialogo.open()
        return dialogo

    def abrir_a_categorizar(self) -> DialogoACategorizar:
        """Pílula "N a categorizar": abre a fila de lançamentos sem categoria; cada mudança recarrega esta tela."""
        dialogo = DialogoACategorizar(self.conn, parent=self)
        dialogo.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialogo.gravado.connect(self._lancamento_gravado)
        dialogo.finished.connect(lambda _codigo: setattr(self, "dialogo_a_categorizar", None))
        self.dialogo_a_categorizar = dialogo
        dialogo.open()
        return dialogo

    def _lancamento_gravado(self, mensagem: str) -> None:
        """Depois de salvar, excluir ou mudar contas: recarrega a tela e avisa na barra de status."""
        self.atualizar()
        self.statusBar().showMessage(mensagem, 6000)

    # --- Layout responsivo ---------------------------------------------------------
    def _aplicar_tema_inicio(self) -> None:
        """Usa as mesmas ações e os mesmos cartões ao trocar de tema, sem recriar a janela."""
        ativo = tema.modo_atual == "grandark"
        self._faixa.setVisible(not ativo)
        self.barra_grandark.setVisible(ativo)
        if not ativo:
            self.barra_grandark.olho.setChecked(False)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, ativo)
        self._olho_fechado.setVisible(self._livre.paisagem)
        self._icone_painel.setVisible(ativo)
        self._icone_recentes.setVisible(ativo)
        self._lista.setSpacing(0 if ativo else 2)
        self._livre.setMinimumHeight(181 if ativo else 0)
        self._livre.layout().setContentsMargins(0, 26 if ativo else 0, 0, 0)
        self._livre.ajustar_orbita()
        self._acoes_inicio.setVisible(ativo)
        self.botao_relatorio.setVisible(not ativo)
        self.seletor_painel.setVisible(not ativo)
        self.menu_painel.setVisible(ativo)
        self.botao_novo.setIcon(icone("plus", tema.BOTAO_TEXTO) if ativo else QIcon())
        self._arranjo_cabecalho = None
        self._largura_do_arranjo.clear()
        while self._linha_acoes.count():
            self._linha_acoes.takeAt(0)
        if ativo:
            for w in self._navegacao_mes:
                self._linha_acoes.addWidget(w)
            self._linha_acoes.addStretch()
            self._linha_acoes.addWidget(self.botao_novo)
        self._reorganizar_cabecalho()
        self.botao_novo.show()
        self._cartao_resumo.grade.definir_largura_minima(142 if ativo else 185)
        for cartao in (self._cartao_resumo, self._cartao_painel, self._cartao_recentes):
            p = tema.PADDING_CARTAO
            if ativo:
                if cartao is self._cartao_resumo:
                    cartao.layout().setContentsMargins(29, 5, 29, 22)
                else:
                    cartao.layout().setContentsMargins(26, 18, 26, 19)
            else:
                cartao.layout().setContentsMargins(p, p, p, p)
            cartao.layout().setSpacing(8 if ativo else 16)
        self._duas_colunas = None
        self._aplicar_layout(self.width() >= LARGURA_DUAS_COLUNAS)

    def _aplicar_layout(self, duas_colunas: bool) -> None:
        """2 colunas (resumo+painel | recentes) ou 1 coluna (resumo, painel, recentes). O resumo vem primeiro: é a resposta."""
        grandark = tema.modo_atual == "grandark"
        largura = self.width()
        if grandark:
            margem = margem_lateral(largura)
            espaco = 20
            duas_colunas = largura - 2 * margem - espaco >= 1040
            self._grade.setContentsMargins(margem, 25, margem, 40)
            self._grade.setHorizontalSpacing(espaco)
            self._grade.setVerticalSpacing(20)
            self.fluxo_acumulado.setMinimumHeight(175 if duas_colunas else 240)
            self._ajustar_linhas()
        else:
            self._grade.setContentsMargins(24, 24, 24, 24)
            self._grade.setSpacing(24)
        if duas_colunas == self._duas_colunas:
            return
        self._duas_colunas = duas_colunas
        for w in (self._cartao_painel, self._cartao_resumo, self._cartao_recentes):
            self._grade.removeWidget(w)
        self._grade.removeWidget(self._acoes_inicio)
        for i in range(4):
            self._grade.setRowStretch(i, 0)
        for i in range(2):
            self._grade.setColumnStretch(i, 0)

        if grandark:
            self._grade.addWidget(self._acoes_inicio, 0, 0, 1, 2 if duas_colunas else 1)
            self._grade.addWidget(self._cartao_resumo, 1, 0)
            self._grade.addWidget(self._cartao_painel, 2, 0)
            if duas_colunas:
                self._grade.addWidget(self._cartao_recentes, 1, 1, 2, 1)
                self._grade.setColumnStretch(0, 11)
                self._grade.setColumnStretch(1, 10)
                self._grade.setRowStretch(2, 1)
            else:
                self._grade.addWidget(self._cartao_recentes, 3, 0)
                self._grade.setColumnStretch(0, 1)
                self._grade.setRowStretch(3, 1)
        elif duas_colunas:
            self._grade.addWidget(self._cartao_resumo, 0, 0)
            self._grade.addWidget(self._cartao_painel, 1, 0)
            self._grade.addWidget(self._cartao_recentes, 0, 1, 2, 1)
            self._grade.setColumnStretch(0, 2)
            self._grade.setColumnStretch(1, 1)
            self._grade.setRowStretch(1, 1)  # painel absorve a sobra; resumo fica no tamanho natural
        else:
            self._grade.addWidget(self._cartao_resumo, 0, 0)
            self._grade.addWidget(self._cartao_painel, 1, 0)
            self._grade.addWidget(self._cartao_recentes, 2, 0)
            self._grade.setColumnStretch(0, 1)

    def _ajustar_linhas(self) -> None:
        altura = max(47, min(68, (self.height() - 285) // 10))
        for item in self.itens_recentes():
            item.setFixedHeight(altura)

    def event(self, evento):
        if evento.type() in (QEvent.Type.HoverMove, QEvent.Type.HoverLeave) and hasattr(self, "_livre"):
            anel = self._livre.orbita
            if anel.isVisible():
                centro = anel.mapTo(self, anel.rect().center())
                delta = evento.position() - centro if evento.type() == QEvent.Type.HoverMove else QPointF()
                anel.acompanhar(delta)
            ciclos = self.aba_recorrentes.ciclos
            if ciclos.isVisible():
                ciclos.acompanhar(ciclos.mapFrom(self, evento.position()) if evento.type() == QEvent.Type.HoverMove else None)
        return super().event(evento)

    def resizeEvent(self, evento) -> None:
        self._aplicar_layout(evento.size().width() >= LARGURA_DUAS_COLUNAS)
        super().resizeEvent(evento)
        self._reorganizar_cabecalho()
