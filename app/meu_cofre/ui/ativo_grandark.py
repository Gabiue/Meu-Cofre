"""Novo investimento no tema Grandark. Organiza os campos do `DialogoAtivo`; validar e gravar continuam com ele.

O cristal do tipo escolhido fica no engaste e acende conforme os campos obrigatórios são preenchidos.
"""

from datetime import date

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QBoxLayout, QFrame, QGridLayout, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from meu_cofre import cotacoes, investimentos
from meu_cofre.lancamentos import formatar_brl, somar_meses
from meu_cofre.ui import tema
from meu_cofre.ui.ciclos import FAIXA, _texto
from meu_cofre.ui.componentes import Segmentado
from meu_cofre.ui.cristal import desenhar_cristal, desenhar_engaste
from meu_cofre.ui.grandark import icone
from meu_cofre.ui.lamina import DETALHE, _caminho
from meu_cofre.ui.moldura import APOIO, Moldura, _botao, _flexivel, _icone, _linha, _rotulo
from meu_cofre.ui.nucleo import animar

LARGURA, ALTURA, ALTURA_ESTREITA, QUEBRA = 900, 640, 826, 820
EXEMPLO = 100_000  # R$ 1.000 na prévia
TIPOS = {  # nome na tela: código, apoio
    "Renda fixa": ("renda_fixa", "CDB, LCI, LCA"),
    "Tesouro Direto": ("tesouro", "Selic, IPCA+, prefixado"),
    "Ação": ("acao", "Empresas da bolsa"),
    "FII": ("fii", "Fundos imobiliários"),
}
INDEXADORES = {  # nome curto, antes da taxa, depois da taxa
    "cdi": ("% do CDI", "", "% do CDI"),
    "selic": ("% da Selic", "", "% da Selic"),
    "ipca": ("IPCA +", "IPCA +", "% ao ano"),
    "pre": ("Prefixado", "", "% ao ano"),
}
ESTILO = """
#Dialogo QLineEdit, #Dialogo QDateEdit { background: #262933; border: 1px solid #383c4b; border-radius: 11px;
    padding: 0 13px; min-height: 40px; font-size: 16px; font-weight: 500; }
#Dialogo QLineEdit:hover, #Dialogo QDateEdit:hover { background: #2b2f3b; }
#Dialogo QLineEdit:focus, #Dialogo QDateEdit:focus { border-color: #e5ed7d; }
#Dialogo QLineEdit[erro="true"] { border-color: #f07a68; }
#Dialogo QLineEdit#CampoForte { background: transparent; border: none; padding: 0; font-size: 50px; min-height: 62px; }
#Dialogo QLabel#Unidade { font-size: 24px; font-weight: 500; color: #bcbdd0; padding-top: 14px; }
#Dialogo QLabel#Nota { font-size: 13px; color: #a5a7b8; }
#Marcador { font-size: 15px; font-weight: 400; }
#BotaoPrimario { min-width: 158px; }
"""


class CartaoTipo(QPushButton):
    def __init__(self, nome: str):
        super().__init__()
        self.nome = nome
        self.codigo, self.apoio = TIPOS[nome]
        self.setCheckable(True)
        self.setAutoExclusive(True)  # as setas do teclado passam de um para outro
        self.setAutoDefault(False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(f"{nome}: {self.apoio}")
        self.setFixedHeight(70)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

    def paintEvent(self, evento) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(1, 1)
        w, h, c = self.width() - 2, self.height() - 2, 12
        marcado, foco, sobre = self.isChecked(), self.hasFocus(), self.underMouse()
        forma = _caminho([(c, 0), (w, 0), (w, h - c), (w - c, h), (0, h), (0, c)])
        p.fillPath(forma, QColor("#343a31" if marcado else "#2b2f3d" if sobre else FAIXA))
        p.setPen(QPen(QColor(tema.LIMAO if marcado else "#5b6076" if sobre else "#383c4b"), 1.6 if marcado else 1))
        p.drawPath(forma)
        if foco:
            p.setPen(QPen(QColor(tema.MENTA), 1))
            p.drawPath(_caminho([(c + 2, 4), (w - 4, 4), (w - 4, h - c - 2), (w - c - 2, h - 4), (4, h - 4), (4, c + 2)]))
        desenhar_cristal(p, self.codigo, QPointF(30, h / 2), 21)
        _texto(p, 56, 31, self.nome, 15, tema.LIMAO if marcado else tema.TEXTO, True, w - 64)
        _texto(p, 56, 51, self.apoio, 13, APOIO if marcado else DETALHE, largura=w - 64)
        p.end()


class SeletorTipo(QWidget):
    """Os tipos como cartões, com a mesma interface do `Segmentado`."""

    escolhido = Signal(str)

    def __init__(self, opcoes: list[str]):
        super().__init__()
        self._grade = QGridLayout(self)
        self._grade.setContentsMargins(0, 0, 0, 0)
        self._grade.setSpacing(10)
        self._botoes = {nome: CartaoTipo(nome) for nome in opcoes}
        self._botoes[opcoes[0]].setChecked(True)
        for nome, b in self._botoes.items():
            b.toggled.connect(lambda marcado, nome=nome: self.escolhido.emit(nome) if marcado else None)
        self.dispor(4)

    def dispor(self, colunas: int) -> None:
        for i, b in enumerate(self._botoes.values()):
            self._grade.addWidget(b, i // colunas, i % colunas)
        for i in range(4):
            self._grade.setColumnStretch(i, int(i < min(colunas, len(self._botoes))))

    def atual(self) -> str:
        return next(nome for nome, b in self._botoes.items() if b.isChecked())

    def definir(self, opcao: str) -> None:
        self.blockSignals(True)
        self._botoes[opcao].setChecked(True)
        self.blockSignals(False)

    def clicar(self, opcao: str) -> None:
        self._botoes[opcao].click()


class CampoForte(QFrame):
    """O campo principal, sem caixa: número grande, a unidade ao lado e um traço embaixo que mostra foco e erro."""

    def __init__(self, campo, antes=None, depois=None):
        super().__init__()
        self.campo = campo
        campo.setObjectName("CampoForte")
        self.setFixedHeight(68)
        self.setCursor(Qt.CursorShape.IBeamCursor)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setFocusProxy(campo)
        linha = _linha(self, espaco=4)
        for w in (antes, campo, depois):
            if w is not None:
                linha.addWidget(w)
        if depois is not None:  # a unidade fica colada ao número
            linha.addStretch(1)
            campo.textChanged.connect(self.ajustar)
        campo.installEventFilter(self)

    def ajustar(self) -> None:
        self.campo.ensurePolished()
        texto = self.campo.text() or self.campo.placeholderText()
        self.campo.setFixedWidth(min(250, max(40, self.campo.fontMetrics().horizontalAdvance(texto) + 8)))

    def eventFilter(self, obj, evento) -> bool:
        if evento.type() in (QEvent.Type.FocusIn, QEvent.Type.FocusOut, QEvent.Type.DynamicPropertyChange):
            self.update()
        return False

    def paintEvent(self, evento) -> None:
        p = QPainter(self)
        cor = tema.VERMELHO if self.campo.property("erro") else tema.LIMAO if self.campo.hasFocus() else "#484b5b"
        p.fillRect(0, self.height() - 1, self.width(), 1, QColor(cor))
        p.end()


class Engaste(QWidget):
    """O cristal no metal e, junto, como o investimento vai ficar."""

    def __init__(self):
        super().__init__()
        self.tipo, self.nome, self.detalhe = "renda_fixa", "", ""
        self.previa = ("", "", "")  # rótulo, destaque, nota
        self.luz = 0.0
        self.estreito = False
        self._acender = QVariantAnimation(self, duration=320, startValue=0.0, endValue=0.0)
        self._acender.valueChanged.connect(self._iluminar)

    def _iluminar(self, luz: float) -> None:
        self.luz = luz
        self.update()

    def definir(self, tipo: str, nome: str, detalhe: str, previa: tuple[str, str, str], luz: float) -> None:
        trocou = tipo != self.tipo
        self.tipo, self.nome, self.detalhe, self.previa = tipo, nome, detalhe, previa
        self.setAccessibleName(". ".join(t for t in (nome or "Sem nome ainda", detalhe, " ".join(previa).strip()) if t))
        self.setToolTip(nome)
        if luz != self._acender.endValue() or trocou:
            self._acender.stop()
            self._acender.setStartValue(0.0 if trocou else self.luz)
            self._acender.setEndValue(luz)
            if animar() and self.isVisible():
                self._acender.start()
            else:
                self.luz = luz
        self.update()

    def dispor(self, estreito: bool) -> None:
        self.estreito = estreito
        self.setMinimumSize(0 if estreito else 290, 150 if estreito else 410)
        self.setMaximumSize(16777215 if estreito else 290, 150 if estreito else 16777215)
        self.update()

    def paintEvent(self, evento) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        borda = QPainterPath()
        borda.addRoundedRect(QRectF(self.rect()), 17, 17)
        p.setClipPath(borda)
        p.fillPath(borda, QColor(FAIXA))
        p.setPen(QPen(QColor("#14c5bef9"), 1))
        for x in range(-int(h * 0.55), w, 26):  # o metal escovado, na inclinação da emenda da lâmina
            p.drawLine(QPointF(x, h), QPointF(x + h * 0.55, 0))
        centro, raio = (QPointF(92, h / 2), 50) if self.estreito else (QPointF(w / 2, 134), 84)
        desenhar_engaste(p, centro, raio)
        desenhar_cristal(p, self.tipo, centro, raio, self.luz)
        x, y, livre, lado = (186, 35, w - 204, "esquerda") if self.estreito else (w / 2, 281, w - 36, "centro")
        _texto(p, x, y, self.nome or "Sem nome ainda", 17, tema.TEXTO if self.nome else DETALHE, True, livre, lado)
        _texto(p, x, y + 22, self.detalhe, 14, APOIO, largura=livre, alinhar=lado)
        rotulo, destaque, nota = self.previa
        y += 50 if self.estreito else 60
        _texto(p, x, y, rotulo, 14, APOIO, largura=livre, alinhar=lado)
        _texto(p, x, y + 28, destaque, 24 if destaque.startswith(("≈", "R$")) else 15, tema.MENTA, True, livre, lado)
        _texto(p, x, y + 49, nota, 13, DETALHE, largura=livre, alinhar=lado)
        p.end()


class AtivoGrandark(Moldura):
    def montar(self, raiz) -> None:
        d = self.d
        coluna = self.moldar(raiz, d._corpo)
        d.setStyleSheet(d.styleSheet() + ESTILO)
        form = QVBoxLayout(d._corpo)
        form.setContentsMargins(20, 0, 20, 14)
        form.setSpacing(0)
        topo = _linha(margem=6)
        topo.addWidget(_icone("grandark", tema.LIMAO, 22))
        d.titulo.setObjectName("TituloNovo")
        topo.addWidget(d.titulo)
        topo.addStretch()
        fechar = _botao()
        fechar.setIcon(icone("x", APOIO))
        fechar.setAccessibleName("Fechar")
        fechar.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        fechar.clicked.connect(d.reject)
        topo.addWidget(fechar)
        topo.addStrut(64)
        form.addLayout(topo)
        form.addWidget(d.tipo)
        d.tipo.setVisible(not d._caixinhas)
        form.addSpacing(16)
        self.engaste = Engaste()
        self.corpo = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.corpo.setSpacing(28)
        self.corpo.addWidget(self.engaste)
        self.corpo.addLayout(self._ficha(), 1)
        form.addLayout(self.corpo, 1)
        for w in (d.aviso, d.previa, d.rotulo_taxa, d.indexador):  # o engaste e os seletores já dizem isso
            w.setParent(d._corpo)
            w.hide()
        self._rodape(coluna)

    def _ficha(self) -> QVBoxLayout:
        d = self.d
        ficha = QVBoxLayout()
        ficha.setSpacing(0)

        taxa = self._bloco(d._bloco_taxa)
        taxa.addWidget(_rotulo("Quanto rende"))
        taxa.addSpacing(8)
        self.indices = Segmentado([nome for nome, _a, _d in INDEXADORES.values()])
        self.indices.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.indices.setAccessibleName("Indexador")
        taxa.addWidget(self.indices)
        taxa.addSpacing(6)
        self.antes, self.depois = _rotulo("", "Unidade"), _rotulo("", "Unidade")
        self.antes.setIndent(0)
        self.depois.setIndent(0)
        self.forte = CampoForte(d.taxa, self.antes, self.depois)
        taxa.addWidget(self.forte)
        taxa.addWidget(d.erro_taxa)
        ficha.addWidget(d._bloco_taxa)

        ticker = self._bloco(d._bloco_ticker)
        ticker.addWidget(_rotulo("Ticker"))
        ticker.addWidget(CampoForte(d.ticker))
        ticker.addSpacing(8)
        ticker.addWidget(_rotulo("Só o ticker sai do PC, para buscar a cotação.", "Nota"))
        ticker.addWidget(d.erro_ticker)
        ficha.addWidget(d._bloco_ticker)

        self.dados = QBoxLayout(QBoxLayout.Direction.LeftToRight, d._bloco_dados)
        self.dados.setContentsMargins(0, 0, 0, 0)
        self.dados.setSpacing(14)
        for texto, campo, erro in (("Nome", d.nome, d.erro_nome), ("Instituição (opcional)", d.instituicao, None)):
            lado = QVBoxLayout()
            lado.setSpacing(0)
            lado.addWidget(_rotulo(texto))
            lado.addSpacing(6)
            lado.addWidget(campo)
            if erro is not None:
                lado.addWidget(erro)
            lado.addStretch(1)
            _flexivel(campo)
            self.dados.addLayout(lado, 1)
        ficha.addWidget(d._bloco_dados)

        vencimento = self._bloco(d._bloco_vencimento)
        vencimento.addSpacing(6)
        linha = _linha(espaco=14)
        lado = _linha()
        lado.addWidget(d.tem_vencimento)
        lado.addStretch(1)
        linha.addLayout(lado, 1)
        linha.addWidget(d.vencimento, 1)
        linha.addStrut(42)
        _flexivel(d.vencimento)
        guarda = d.vencimento.sizePolicy()
        guarda.setRetainSizeWhenHidden(True)  # a chave não anda quando a data aparece
        d.vencimento.setSizePolicy(guarda)
        vencimento.addLayout(linha)
        d.erro_vencimento.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)  # sob a data
        vencimento.addWidget(d.erro_vencimento)
        ficha.addWidget(d._bloco_vencimento)
        ficha.addStretch(1)

        for campo, nome in ((d.ticker, "Ticker"), (d.nome, "Nome"), (d.instituicao, "Instituição, opcional"), (d.vencimento, "Vencimento")):
            campo.setAccessibleName(nome)
        return ficha

    @staticmethod
    def _bloco(widget: QWidget) -> QVBoxLayout:
        coluna = QVBoxLayout(widget)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(0)
        return coluna

    def _rodape(self, coluna) -> None:
        d = self.d
        barra = QFrame()
        barra.setObjectName("Rodape")
        barra.setFixedHeight(61)
        coluna.addWidget(barra)
        rodape = _linha(barra, 23, 6)
        rodape.addWidget(_rotulo("Esc", "Tecla"))
        rodape.addWidget(d.botao_cancelar)
        rodape.addStretch()
        rodape.addWidget(d.botao_salvar)

    def ligar(self) -> None:
        d = self.d
        d.installEventFilter(self)
        self.indices.escolhido.connect(
            lambda nome: d.indexador.setCurrentIndex(d.indexador.findData(next(c for c, v in INDEXADORES.items() if v[0] == nome)))
        )
        for sinal in (d.tipo.escolhido, d.indexador.currentIndexChanged, d.nome.textChanged, d.ticker.textChanged,
                      d.taxa.textChanged, d.tem_vencimento.toggled, d.vencimento.dateChanged):
            sinal.connect(lambda *_: self.atualizar())
        ordem = [*d.tipo._botoes.values(), self.indices, d.taxa, d.ticker, d.nome, d.instituicao, d.tem_vencimento,
                 d.vencimento, d.botao_cancelar, d.botao_salvar]
        for a, b in zip(ordem, ordem[1:]):
            QWidget.setTabOrder(a, b)
        self._dispor()
        self.atualizar()

    # --- Estado ------------------------------------------------------------------------
    def atualizar(self) -> None:
        d = self.d
        rv, codigo = d.renda_variavel, d.indexador_atual
        for c, (nome, antes, depois) in INDEXADORES.items():
            aceito = d.indexador.findData(c) >= 0
            self.indices._botoes[nome].setVisible(aceito)
            self.indices.habilitar(nome, aceito)
            if c == codigo:
                self.indices.definir(nome)
                self.antes.setText(antes)
                self.antes.setVisible(bool(antes))
                self.depois.setText(depois)
        d.ticker.setPlaceholderText("HGLG11" if d.tipo_atual == "fii" else "PETR4")
        d.taxa.setAccessibleName(d.rotulo_taxa.text())
        self.forte.ajustar()
        self.dados.setDirection(QBoxLayout.Direction.TopToBottom if rv else QBoxLayout.Direction.LeftToRight)
        d._bloco_dados.updateGeometry()  # o Qt não avisa o bloco de fora que a direção mudou

        nome = d.nome.text().strip()
        if rv:
            ticker = cotacoes.normalizar_ticker(d.ticker.text())
            principal, detalhe = cotacoes.ticker_valido(ticker), ticker or "Sem ticker ainda"
            previa = ("Depois de criar", "registre a primeira compra", "") if d.ativo_id is None else ("", "", "")
        else:
            taxa = self._taxa()
            principal = taxa is not None
            detalhe = investimentos.descrever_taxa(codigo, taxa) if principal else "Sem taxa ainda"
            previa = self._previa(codigo, taxa) if principal else ("Digite a taxa para ver quanto rende", "", "")
        self.engaste.definir(d.tipo_atual, nome, detalhe, previa, (1 + bool(nome) + principal) / 3)

    def _taxa(self) -> float | None:
        """A taxa digitada, se o banco a aceitaria."""
        campos = self.d._campos()
        try:
            investimentos._validar(self.d._hoje, "x", campos["tipo"], None, campos["indexador"], campos["taxa"], None)
        except ValueError:
            return None
        return campos["taxa"]

    def _previa(self, indexador: str, taxa: float) -> tuple[str, str, str]:
        hoje = self.d._hoje
        alvo: date = somar_meses(hoje, 12)
        prazo, vencimento = "em 1 ano", self.d._campos()["vencimento"]
        if vencimento is not None and hoje < vencimento < alvo:
            alvo, prazo = vencimento, f"até {vencimento:%d/%m/%Y}"
        valor = investimentos.simular(self.d.conn, hoje, alvo, EXEMPLO, indexador, taxa)
        if valor is None:
            return "Sem taxas salvas para estimar", "", "Abra o app com internet para buscá-las"
        fixo = indexador == "pre"
        return (f"R$ 1.000 {prazo} viram", ("" if fixo else "≈ ") + formatar_brl(valor),
                "antes do IR" if fixo else "com as taxas de hoje, antes do IR")

    # --- Tamanho -----------------------------------------------------------------------
    def _dispor(self) -> None:
        estreito = self.d.width() < QUEBRA
        self.d.tipo.dispor(2 if estreito else 4)
        self.corpo.setDirection(QBoxLayout.Direction.TopToBottom if estreito else QBoxLayout.Direction.LeftToRight)
        self.corpo.setSpacing(16 if estreito else 28)
        self.engaste.dispor(estreito)

    def eventFilter(self, obj, evento) -> bool:
        if obj == self.d and evento.type() == QEvent.Type.Resize:
            self._dispor()
        return super().eventFilter(obj, evento)

    def abrir(self) -> None:
        d = self.d
        tela = d.screen().availableGeometry()
        largura = min(LARGURA, tela.width() - 16)
        if d.parentWidget():  # em meia tela, cabe na janela do app
            largura = min(largura, max(560, d.parentWidget().window().width() - 24))
        altura = ALTURA_ESTREITA if largura < QUEBRA else ALTURA
        d.resize(largura, min(altura, tela.height() - 24))
        if d._caixinhas:  # só a taxa: a janela fica do tamanho dela
            largura = min(largura, 616)
            d.resize(largura, d.height())
            d._corpo.layout().activate()
            d.resize(largura, min(d._corpo.sizeHint().height() + 66, d.height()))
        self.mostrar()
