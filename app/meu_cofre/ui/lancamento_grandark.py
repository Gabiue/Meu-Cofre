"""Launcher Grandark. Organiza os mesmos campos do diálogo clássico e delega a gravação a ele."""

from PySide6.QtCore import QEvent, QLocale, QObject, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QKeySequence, QPainter, QPen, QShortcut
from PySide6.QtWidgets import (
    QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
    QStackedWidget, QVBoxLayout, QWidget,
)

from meu_cofre import lancamentos, previa_lancamento
from meu_cofre.ui import logos, tema
from meu_cofre.ui.componentes import BotaoPrimario, CampoLista, Marcador
from meu_cofre.ui.grandark import icone
from meu_cofre.ui.impacto import Impacto
from meu_cofre.ui.nucleo import Nucleo, animar, transicao

LILAS = "#c5bbf1"
APOIO = "#bcbdd0"

ESTILO = """
#PainelLancamento { background: #1c1e25; border: 1px solid #414553; border-radius: 23px; }
#PainelLancamento QScrollArea, #DialogoCorpo { background: transparent; }
#TituloNovo { font-size: 20px; font-weight: 500; }
#Segmentado { background: #121518; border: 1px solid transparent; border-radius: 18px; }
#Segmentado:focus { border-color: #e5ed7d; }
#SegmentadoOpcao { font-size: 14px; font-weight: 400; padding: 0 10px; min-height: 30px; border-radius: 15px; }
#SegmentadoOpcao:checked, #Categoria { color: #e5ed7d; background: #343930; border: 1px solid #555e44; border-radius: 15px; }
#Moeda { font-size: 29px; font-weight: 500; color: #d6d8df; padding-top: 19px; }
#Dialogo QLineEdit#CampoValor, #Dialogo QLineEdit#Descricao {
    background: transparent; padding: 0; border: none; font-size: 58px; font-weight: 500; }
#Dialogo QLineEdit#Descricao { font-size: 19px; font-weight: 400; min-height: 30px; }
#Dialogo QLineEdit#Descricao:focus { border-bottom: 1px solid #e5ed7d; }
#Linha { border-bottom: 1px solid #30323b; }
#Legenda, #Ajuda, #CampoInfo, #Secundario { color: #bcbdd0; font-size: 14px; }
#Legenda { font-size: 15px; }
#Dialogo QComboBox, #Dialogo QDateEdit { background: transparent; border: 1px solid transparent;
    font-size: 15px; font-weight: 500; min-height: 30px; border-radius: 10px; padding: 0 6px; }
#Dialogo QComboBox#Categoria { color: #e5ed7d; background: #343930; border: 1px solid #555e44;
    border-radius: 15px; padding: 0 9px; font-size: 14px; }
#Dialogo QComboBox:hover, #Dialogo QDateEdit:hover, #Secundario:hover { background: #303340; }
#Dialogo QComboBox:focus, #Dialogo QDateEdit:focus, #Dialogo QComboBox#Categoria:focus, #Secundario:focus { border-color: #e5ed7d; }
#Dialogo QComboBox[erro="true"] { border-color: #f07a68; }
#Sugestao { color: #bcbdd0; background: #262933; border: 1px solid #333641; border-radius: 15px;
    padding: 0 10px; font-size: 14px; min-height: 30px; }
#Sugestao:hover { color: #e5ed7d; background: #343930; }
#Recente { border: 1px solid transparent; border-radius: 12px; background: transparent; }
#Recente:checked, #Recente:hover { background: #2b3030; border-color: #40483e; }
#Tecla { color: #bcbdd0; background: #282b35; border: 1px solid #3a3d49; border-radius: 5px;
    font-size: 12px; padding: 0 6px; min-height: 21px; max-height: 21px; }
#Secundario { background: transparent; border-radius: 8px; padding: 4px; border: 1px solid transparent; }
#Rodape { border-top: 1px solid #31343e; }
#BotaoPrimario { border-radius: 20px; padding: 0 18px; min-height: 40px; font-size: 16px; font-weight: 600; }
#Marcador { font-size: 14px; color: #bcbdd0; }
#AvisoSalvo { font-size: 14px; }
"""


def _rotulo(texto, nome="Ajuda"):
    r = QLabel(texto)
    r.setTextFormat(Qt.TextFormat.PlainText)
    r.setObjectName(nome)
    return r


def _icone(nome, cor=LILAS, tamanho=19):
    r = QLabel()
    r.setPixmap(logos.pixmap_de_contorno(logos.interface(nome), cor, tamanho))
    return r


def _botao(texto="", nome="Secundario"):
    b = QPushButton(texto)
    b.setAutoDefault(False)
    b.setObjectName(nome)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    return b


def _linha(pai=None, margem=0, espaco=8):
    linha = QHBoxLayout(pai)
    linha.setContentsMargins(margem, 0, margem, 0)
    linha.setSpacing(espaco)
    return linha


def _flexivel(campo):
    campo.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
    campo.setMinimumWidth(0)


class Interruptor(Marcador):
    """Mantém o clique e o teclado do marcador, com a chave à direita."""
    def __init__(self, texto):
        super().__init__(texto)
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.setStyleSheet("QCheckBox::indicator { width: 39px; height: 21px; border: none; background: transparent; }")

    def paintEvent(self, evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QColor(APOIO))
        p.drawText(self.rect().adjusted(0, 0, -46, 0), Qt.AlignmentFlag.AlignCenter, self.text())
        p.setPen(QPen(QColor(tema.LIMAO), 1) if self.hasFocus() else Qt.PenStyle.NoPen)
        p.setBrush(QColor("#42524a" if self.isChecked() else "#373b48"))
        x, y = self.width() - 40, (self.height() - 20) // 2
        p.drawRoundedRect(x, y, 39, 20, 10, 10)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(tema.LIMAO if self.isChecked() else "#b0b4c6"))
        p.drawEllipse(x + (21 if self.isChecked() else 4), y + 3, 14, 14)
        p.end()


class Metodo(CampoLista):
    """Mesma interface do segmentado clássico, com uma parada de Tab."""
    def __init__(self):
        super().__init__()
        self.addItems(list(lancamentos.METODOS.values()))
        self.escolhido = self.currentTextChanged

    def atual(self):
        return self.currentText()

    def definir(self, opcao):
        self.setCurrentText(opcao)

    def habilitar(self, opcao, habilitada, dica=""):
        item = self.model().item(self.findText(opcao))
        item.setEnabled(habilitada)
        item.setToolTip("" if habilitada else dica)


class LancamentoGrandark(QObject):
    def __init__(self, dialogo):
        super().__init__(dialogo)
        self.d = dialogo
        self.salvando = False
        self.categoria_manual = False
        self.itens = []
        self.indice = 0
        self.sombra = None

    def montar(self, raiz, corpo):
        d = self.d
        d.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        d.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        d.setStyleSheet(ESTILO)
        d.resize(728, 556)
        painel = QFrame()
        painel.setObjectName("PainelLancamento")
        raiz.removeWidget(d._rolagem)
        raiz.addWidget(painel)
        coluna = QVBoxLayout(painel)
        coluna.setContentsMargins(1, 1, 1, 1)
        coluna.setSpacing(0)
        coluna.addWidget(d._rolagem, 1)
        d._rolagem.viewport().setAutoFillBackground(False)
        corpo.setAutoFillBackground(False)
        form = QVBoxLayout(corpo)
        form.setContentsMargins(15, 0, 15, 2)
        form.setSpacing(0)
        topo = _linha(margem=11)
        topo.addWidget(_icone("grandark", tema.LIMAO, 22))
        self.titulo = _rotulo("Novo lançamento", "TituloNovo")
        topo.addWidget(self.titulo)
        topo.addStretch()
        for b, nome in zip(d.tipo.findChildren(QPushButton), ("arrow-up-right", "arrow-down-left", "arrows-exchange")):
            b.setIcon(icone(nome, APOIO))
            b.setAutoDefault(False)
        topo.addWidget(d.tipo)
        fechar = _botao()
        fechar.setIcon(icone("x", APOIO))
        fechar.setAccessibleName("Fechar")
        fechar.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        fechar.clicked.connect(d.reject)
        topo.addSpacing(8)
        topo.addWidget(fechar)
        topo.addStrut(66)
        form.addLayout(topo)
        self.nucleo = Nucleo()
        form.addWidget(self.nucleo)
        faixa = QVBoxLayout(self.nucleo)
        faixa.setContentsMargins(23, 17, 205, 18)
        faixa.setSpacing(1)
        valor = _linha(espaco=5)
        valor.addWidget(_rotulo("R$", "Moeda"))
        valor.addWidget(d.valor, 1)
        faixa.addLayout(valor)
        descricao = _linha(espaco=5)
        descricao.addWidget(_icone("chevron-right", tema.LIMAO, 20))
        d.descricao.setObjectName("Descricao")
        descricao.addWidget(d.descricao, 1)
        faixa.addLayout(descricao)
        d._rotulo_descricao.setParent(corpo)
        d._rotulo_descricao.hide()
        d.dica_categoria.setParent(corpo)
        d.dica_categoria.setFixedSize(0, 0)
        for campo, nome in [(d.valor, "Valor em reais"), (d.descricao, "Descrição"), (d.metodo, "Pagamento"),
                            (d.cartao, "Cartão"), (d.conta, "Conta"), (d.parcelas, "Parcelas"), (d.categoria, "Categoria"),
                            (d.data, "Data"), (d.de, "De"), (d.para, "Para")]:
            campo.setAccessibleName(nome)
            _flexivel(campo)
        self.avisos = QWidget()
        avisos = _linha(self.avisos, 12)
        for r in (d.erro_valor, d.erro_descricao, d.erro_para, d.aviso_salvo):
            avisos.addWidget(r)
            r.hide()
        self.avisos.hide()
        form.addWidget(self.avisos)
        form.addWidget(d.oferta_regra)
        self.paginas = QStackedWidget()
        form.addWidget(self.paginas)
        self._montar_recentes()
        self._montar_campos()
        form.addStretch(1)
        self._rodape(coluna)
        self.efeito = QGraphicsOpacityEffect(self.paginas)
        self.efeito.setOpacity(1)
        self.paginas.setGraphicsEffect(self.efeito)
        self.efeito.setEnabled(False)
        self.troca = transicao(self, 190, self.efeito.setOpacity)
        self.troca.finished.connect(lambda: self.efeito.setEnabled(False))
        self.entrada = QGraphicsOpacityEffect(painel)
        painel.setGraphicsEffect(self.entrada)
        self.entrada.setEnabled(False)
        self.aparecer = transicao(self, 180, self.entrada.setOpacity)
        self.aparecer.finished.connect(lambda: self.entrada.setEnabled(False))
        self.fim = QTimer(self, singleShot=True, interval=240)
        self.nucleo.palpebra.finished.connect(self.fim.start)
        self.fim.timeout.connect(self._concluir)

    def _montar_recentes(self):
        self.recentes = QWidget()
        self.paginas.addWidget(self.recentes)
        lista = QVBoxLayout(self.recentes)
        lista.setContentsMargins(0, 8, 0, 6)
        lista.setSpacing(5)
        titulo = _rotulo("    Repetir um lançamento recente")
        titulo.setFixedHeight(29)
        lista.addWidget(titulo)
        self.linhas = []
        for i in range(4):
            b = _botao(nome="Recente")
            b.setCheckable(True)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setFixedHeight(49)
            linha = _linha(b, 15, 12)
            imagem, nome, meio, valor = QLabel(), _rotulo("", "NomeRecente"), _rotulo(""), _rotulo("", "ValorRecente")
            imagem.setFixedSize(32, 32)
            imagem.setAlignment(Qt.AlignmentFlag.AlignCenter)
            _flexivel(nome)
            _flexivel(meio)
            for r in (imagem, nome, meio, valor, _rotulo(f"Alt {i+1}", "Tecla")):
                r.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                linha.addWidget(r, 1 if r in (nome, meio) else 0)
            b.clicked.connect(lambda _, i=i: self.usar_selecao(i))
            lista.addWidget(b)
            self.linhas.append((b, imagem, nome, meio, valor))
        lista.addStretch()

    def _montar_campos(self):
        d = self.d
        pagina = QWidget()
        self.paginas.addWidget(pagina)
        campos = QVBoxLayout(pagina)
        campos.setContentsMargins(0, 5, 0, 0)
        campos.setSpacing(0)

        def linha(painel, nome, simbolo):
            painel.setObjectName("Linha")
            painel.setFixedHeight(53)
            campos.addWidget(painel)
            layout = _linha(painel, 12)
            layout.addWidget(_icone(simbolo))
            titulo = _rotulo(nome, "Legenda")
            titulo.setFixedWidth(99)
            layout.addWidget(titulo)
            return layout

        categoria = linha(d._bloco_categoria, "Categoria", "tag")
        d.categoria.setObjectName("Categoria")
        d.categoria.setPlaceholderText("Escolher")
        categoria.addWidget(d.categoria, 1)
        self.sugestoes = []
        for _ in range(2):
            b = _botao(nome="Sugestao")
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda _, b=b: self._escolher(b.property("indice")))
            self.sugestoes.append(b)
            categoria.addWidget(b)
        mais = _botao()
        mais.setAccessibleName("Todas as categorias")
        mais.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        mais.setIcon(icone("dots", APOIO))
        mais.clicked.connect(d.categoria.showPopup)
        categoria.addWidget(mais)

        pagamento = linha(d._bloco_metodo, "Pagamento", "credit-card")
        self.rotulo_pagamento = pagamento.itemAt(1).widget()
        d.metodo.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        d.metodo.setFixedWidth(120)
        for i, nome in enumerate(("coins", "building-bank", "credit-card", "coins", "receipt-tax")):
            d.metodo.setItemIcon(i, icone(nome, tema.MENTA))
        pagamento.addWidget(d.metodo)
        _linha(d._bloco_cartao).addWidget(d.cartao)
        pagamento.addWidget(d._bloco_cartao, 7)
        for campo in (d.conta, d.parcelas, QWidget()):
            d._pilha_extra.addWidget(campo)
        pagamento.addWidget(d._pilha_extra, 5)
        d.conta.setMaximumWidth(200)
        d.info_destino.setParent(pagina)
        d.info_destino.hide()
        transf = linha(d._bloco_transferencia, "De", "arrows-exchange")
        transf.addWidget(d.de, 1)
        transf.addWidget(_rotulo("Para"))
        transf.addWidget(d.para, 1)
        data = linha(QWidget(), "Data", "repeat")
        d.data.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        d.data.setFixedWidth(150)
        d.data.setLocale(QLocale("pt_BR"))
        data.addWidget(d.data)
        data.addStretch()
        opcoes = _linha(d._bloco_repetir)
        opcoes.addWidget(d.texto_repetir)
        opcoes.addWidget(d.assinatura)
        opcoes.addWidget(d.repetir)
        data.addWidget(d._bloco_repetir)
        campos.addSpacing(10)
        self.impacto = Impacto()
        campos.addWidget(self.impacto)
        campos.addStretch()
        QWidget.setTabOrder(d.valor, d.descricao)
        QWidget.setTabOrder(d.descricao, d.categoria)
        QWidget.setTabOrder(d.categoria, d.metodo)

    def _rodape(self, coluna):
        d = self.d
        barra = QFrame()
        barra.setObjectName("Rodape")
        barra.setFixedHeight(61)
        coluna.addWidget(barra)
        rodape = _linha(barra, 23, 6)
        rodape.addWidget(_rotulo("Esc", "Tecla"))
        d.botao_cancelar = _botao("Fechar")
        rodape.addWidget(d.botao_cancelar)
        rodape.addStretch()
        self.dicas = QWidget()
        atalhos = _linha(self.dicas)
        for txt in ("↑", "↓", "Navegar", "Tab", "Preencher à mão"):
            marca = _rotulo(txt, "Tecla" if len(txt) <= 3 else "Ajuda")
            atalhos.addWidget(marca)
        rodape.addWidget(self.dicas)
        self.outro = QWidget()
        atalho = _linha(self.outro, espaco=5)
        for txt in ("Ctrl", "+", "Enter"):
            atalho.addWidget(_rotulo(txt, "Tecla" if txt != "+" else "Ajuda"))
        d.botao_outro = _botao("Salvar e lançar outro")
        atalho.addWidget(d.botao_outro)
        rodape.addWidget(self.outro)
        rodape.addSpacing(24)
        d.botao_salvar = BotaoPrimario("Salvar")
        d.botao_salvar.setDefault(True)
        d.botao_salvar.setAutoDefault(True)
        d.botao_salvar.setFixedWidth(119)
        rodape.addWidget(d.botao_salvar)

    def ligar(self):
        d = self.d
        d.installEventFilter(self)
        d.valor.installEventFilter(self)
        d.descricao.installEventFilter(self)
        d.tipo.escolhido.connect(self._tipo)
        d.descricao.textEdited.connect(self._nova_descricao)
        d.categoria.activated.connect(self._manual)
        d.valor.textChanged.connect(self.formulario)
        d.descricao.textChanged.connect(self.formulario)
        d.data.dateChanged.connect(self.atualizar)
        d.repetir.toggled.connect(self.atualizar)
        for campo in (d.metodo, d.conta, d.cartao, d.parcelas, d.categoria, d.de, d.para):
            campo.currentIndexChanged.connect(self.atualizar)
        self.atalhos = []
        for i in range(4):
            tecla = QShortcut(QKeySequence(f"Alt+{i+1}"), d, activated=lambda i=i: self.usar_selecao(i))
            self.atalhos.append(tecla)
        for i in range(d.conta.count()):
            d.conta.setItemIcon(i, icone("building-bank", APOIO))
        self._tipo()

    def _tipo(self):
        d = self.d
        self.categoria_manual = False
        self.itens = [] if d.transferencia else previa_lancamento.repetiveis(d.conn, d._hoje, d.entrada)
        self.indice = 0
        for i in range(d.categoria.count()):
            d.categoria.setItemIcon(i, QIcon(logos.pixmap_de_contorno(logos.icone_da_categoria(d.categoria.itemText(i)), tema.LIMAO, 16)))
        if self.itens and not d.valor.text() and not d.descricao.text() and not d.aviso_salvo.text():
            self._listar()
        else:
            if not d.transferencia:
                d._sugerir_categoria()
            self.formulario()

    def _listar(self):
        for i, (b, imagem, nome, meio, valor) in enumerate(self.linhas):
            b.setVisible(i < len(self.itens))
            if i >= len(self.itens):
                continue
            item = self.itens[i]
            conta = lancamentos.nome_com_final(item["conta"], item["final"])
            pagamento = conta if item["metodo"] == "cartao" else f"{lancamentos.METODOS[item['metodo']]}  ·  {conta}"
            if item["parcela_total"]:
                pagamento += f"  ·  {item['parcela_total']}×"
            nome.setText(nome.fontMetrics().elidedText(item["descricao"], Qt.TextElideMode.ElideRight, max(134, (self.d.width()-285)//2)))
            meio.setText(meio.fontMetrics().elidedText(pagamento, Qt.TextElideMode.ElideMiddle, max(134, (self.d.width()-285)//2)))
            valor.setText(lancamentos.formatar_brl(item["valor"]))
            b.setAccessibleName(f"{item['descricao']} · {pagamento} · {valor.text()}")
            b.setToolTip(b.accessibleName())
            selecionado = i == self.indice
            b.setChecked(selecionado)
            cor = tema.LIMAO if selecionado else LILAS
            nome.setStyleSheet(f"font-weight: 500; color: {tema.LIMAO if selecionado else tema.TEXTO}")
            imagem.setStyleSheet("border-radius: 9px; background: " + ("#3e483c" if selecionado else "#2d303d"))
            imagem.setPixmap(logos.pixmap_de_contorno(logos.icone_da_categoria(item["categoria"] or ""), cor, 18))
        self._pagina(0)
        self.nucleo.definir(0)

    def _pagina(self, indice):
        mudou = self.paginas.currentIndex() != indice
        self.paginas.setCurrentIndex(indice)
        self.dicas.setVisible(indice == 0)
        self.outro.setVisible(indice == 1)
        self.d.botao_salvar.setText("Usar    ↵" if indice == 0 else "Salvar   ↵")
        for i, tecla in enumerate(self.atalhos):
            tecla.setEnabled(indice == 0 and i < len(self.itens))
        if mudou and animar() and self.d.isVisible():
            self.aparecer.stop()
            self.entrada.setEnabled(False)
            self.troca.stop()
            self.efeito.setEnabled(True)
            self.troca.start()

    def formulario(self):
        if not self.salvando:
            if self.paginas.currentIndex() != 1:
                self._pagina(1)
            self.atualizar()

    def usar_selecao(self, indice=None):
        if self.paginas.currentIndex() != 0 or self.salvando or not self.itens:
            return False
        d = self.d
        item = self.itens[self.indice if indice is None else indice]
        self.formulario()
        d.repetir.setChecked(False)
        d.metodo.definir(lancamentos.METODOS[item["metodo"]])
        campo = d.cartao if item["metodo"] == "cartao" else d.conta
        if campo.findData(item["conta_id"]) >= 0:
            campo.setCurrentIndex(campo.findData(item["conta_id"]))
        d.parcelas.setCurrentIndex(item["parcela_total"] - 1 if item["parcela_total"] else 0)
        d.descricao.setText(item["descricao"])
        d._escolher_categoria(item["categoria_id"])
        d._sugerir_categoria()
        d.valor.setText(lancamentos.formatar_brl(item["valor"])[3:])
        d.valor.setFocus()
        d.valor.setCursorPosition(len(d.valor.text()))
        return True

    def _nova_descricao(self):
        if not self.categoria_manual:
            self.d.categoria.setCurrentIndex(-1)

    def _manual(self):
        self.categoria_manual = True

    def _escolher(self, indice):
        self._manual()
        self.d.categoria.setCurrentIndex(indice)
        self.d.dica_categoria.hide()

    def _categorias(self):
        d = self.d
        nomes = [item["categoria"] for item in self.itens if item["categoria"] and len(item["categoria"]) <= 13]
        nomes += ["Salário", "Renda extra", "Reembolsos"] if d.entrada else ["Alimentação fora", "Mercado", "Transporte"]
        indices = [d.categoria.findText(n) for n in dict.fromkeys(nomes) if n != d.categoria.currentText()]
        indices = [i for i in indices if i >= 0]
        for i, b in enumerate(self.sugestoes):
            mostrar = i < len(indices) and d.width() >= (560 if i == 0 else 680)
            b.setVisible(mostrar)
            if mostrar:
                nome = d.categoria.itemText(indices[i])
                b.setProperty("indice", indices[i])
                b.setIcon(QIcon(logos.pixmap_de_contorno(logos.icone_da_categoria(nome), APOIO, 16)))
                b.setText(b.fontMetrics().elidedText(nome, Qt.TextElideMode.ElideRight, 108))
                b.setToolTip(nome)
        d.cartao.setToolTip(d.cartao.currentText())
        d.parcelas.setToolTip(d.parcelas.currentText() if d.parcelas.isEnabled() else "Não combina com Repetir todo mês")
        d.categoria.setToolTip(d.categoria.currentText() or "Todas as categorias")

    def atualizar(self):
        d = self.d
        if self.salvando or self.paginas.currentIndex() == 0:
            return
        try:
            valor = max(0, lancamentos.para_centavos(d.valor.text()))
        except ValueError:
            valor = 0
        dia = d.data.date().toPython()
        formato = "'Hoje, 'dd MMM" if dia == d._hoje else "dd MMM yyyy"
        if d.data.displayFormat() != formato:
            d.data.setDisplayFormat(formato)
        d._pilha_extra.setVisible(d._pilha_extra.currentWidget() in (d.conta, d.parcelas))
        d._bloco_repetir.setVisible(not d.transferencia and d.repetir.isEnabled())
        d.texto_repetir.hide()
        d.repetir.setText("Repetir" if d.repetir.isChecked() and d.width() < 680 else "Repetir todo mês")
        self._categorias()
        try:
            self.impacto.atualizar(d, valor)
        except (ValueError, OverflowError):
            self.impacto.indisponivel()
        if d.transferencia:
            dados = bool(d.de.currentData() and d.para.currentData() and d.de.currentData() != d.para.currentData())
            progresso = 5 if valor and dados else int(bool(valor))
        else:
            progresso = sum((bool(valor), bool(d.descricao.text().strip()), bool(d.categoria.currentData()),
                             bool(self.impacto.colunas), d.data.date().isValid())) if valor else 0
        self.nucleo.definir(progresso)

    def eventFilter(self, obj, evento):
        d = self.d
        if obj == d and evento.type() == QEvent.Type.Resize:
            self.titulo.setVisible(d.width() >= 630)
            self.rotulo_pagamento.setVisible(d.width() >= 685)
            d.metodo.setFixedWidth(120 if d.width() >= 610 else 105)
            if self.paginas.currentIndex() == 0:
                self._listar()
            else:
                self._categorias()
        if evento.type() == QEvent.Type.Resize and self.sombra and obj == d.parentWidget():
            self.sombra.setGeometry(obj.rect())
        if obj == d.descricao and evento.type() == QEvent.Type.FocusIn:
            self.formulario()
        if obj == d.valor and evento.type() == QEvent.Type.KeyPress and self.paginas.currentIndex() == 0:
            if evento.key() in (Qt.Key.Key_Down, Qt.Key.Key_Up):
                self.indice = (self.indice + (1 if evento.key() == Qt.Key.Key_Down else -1)) % len(self.itens)
                self._listar()
                return True
            if evento.key() == Qt.Key.Key_Tab:
                self.formulario()
        return False

    def avisos_atualizar(self):
        d = self.d
        linhas = (d.erro_valor, d.erro_para, d.erro_descricao, d.aviso_salvo)
        for linha in linhas:
            linha.setVisible(bool(linha.text()))
        self.avisos.setVisible(any(r.text() for r in linhas))

    def abrir(self):
        d = self.d
        tela = d.screen().availableGeometry()
        largura = min(728, tela.width() - 16)
        d.resize(largura, min(556, tela.height() - 24))
        if animar():
            self.entrada.setOpacity(0)
            self.entrada.setEnabled(True)
            self.aparecer.start()
        if d.parentWidget():
            pai = d.parentWidget()
            self.sombra = QWidget(pai)
            self.sombra.setStyleSheet("background: rgba(4, 6, 10, 177)")
            self.sombra.setGeometry(pai.rect())
            self.sombra.show()
            self.sombra.raise_()
            d.finished.connect(self._tirar_sombra)
            pai.installEventFilter(self)
        self.atualizar()

    def _tirar_sombra(self):
        self.d.parentWidget().removeEventFilter(self)
        self.sombra.hide()
        self.sombra.deleteLater()
        self.sombra = None

    def confirmar(self, acao):
        self.salvando = True
        self.acao = acao
        if not animar() or not self.d.isVisible():
            self._concluir()
            return
        self.d._rolagem.setEnabled(False)
        self.nucleo.fechar()
        self.d.botao_salvar.setText("Salvo   ✓")
        self.d.botao_salvar.setStyleSheet("background: #93d8bc")

    def _concluir(self):
        d = self.d
        self.salvando = False
        self.nucleo.reabrir()
        d._rolagem.setEnabled(True)
        d.botao_salvar.setStyleSheet("")
        self.categoria_manual = False
        acao, self.acao = self.acao, None
        acao()
        if d.isVisible():
            self._pagina(1)
            self.avisos_atualizar()
            self.formulario()
