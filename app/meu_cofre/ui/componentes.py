"""Componentes reutilizáveis da interface. A aparência vem do QSS global (ver `tema.py`)."""

from pathlib import Path

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QAction, QColor, QPainter, QPen, QTextCharFormat
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSizePolicy,
    QStyle,
    QStyleOptionButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from meu_cofre.lancamentos import formatar_brl
from meu_cofre.ui import logos, tema


def _repolir(widget: QWidget) -> None:
    """Reaplica o QSS depois de mudar uma propriedade dinâmica."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)


class RotuloElidido(QLabel):
    """Rótulo de uma linha só: texto que não cabe vira "..." em vez de alargar o layout."""

    def __init__(self, texto: str = "", nome: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        if nome:
            self.setObjectName(nome)
        self._texto = ""
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setTexto(texto)

    def setTexto(self, texto: str) -> None:
        self._texto = texto
        self.setToolTip(texto)
        self.updateGeometry()
        self.update()

    def texto(self) -> str:
        return self._texto

    def sizeHint(self) -> QSize:
        self.ensurePolished()  # a fonte do QSS (negrito, tamanho) só vale depois de polido
        return QSize(self.fontMetrics().horizontalAdvance(self._texto) + 2, self.fontMetrics().height() + 2)  # +2: folga do arredondamento

    def minimumSizeHint(self) -> QSize:
        return QSize(0, self.fontMetrics().height() + 2)

    def paintEvent(self, _evento) -> None:
        pintor = QPainter(self)
        pintor.setPen(self.palette().color(self.foregroundRole()))
        pintor.setFont(self.font())
        elidido = self.fontMetrics().elidedText(self._texto, Qt.TextElideMode.ElideRight, self.width())
        pintor.drawText(self.rect(), int(self.alignment()) | int(Qt.AlignmentFlag.AlignVCenter), elidido)


class Cartao(QFrame):
    """Superfície com borda fina e cantos arredondados.

    Título (em caixa normal) e subtítulo são opcionais; `acao` é um widget no canto
    direito do cabeçalho (ex.: um `Segmentado`). O conteúdo entra em `self.corpo`.
    """

    def __init__(
        self,
        titulo: str = "",
        subtitulo: str = "",
        acao: QWidget | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setObjectName("Cartao")
        p = tema.PADDING_CARTAO
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(p, p, p, p)
        raiz.setSpacing(2 * tema.ESPACO)

        self.titulo = None
        self.subtitulo = None
        if titulo or subtitulo or acao:
            cab = QHBoxLayout()
            cab.setSpacing(tema.ESPACO)
            textos = QVBoxLayout()
            textos.setSpacing(2)
            if titulo:
                self.titulo = QLabel(titulo)
                self.titulo.setObjectName("CartaoTitulo")
                self.titulo.setWordWrap(True)
                textos.addWidget(self.titulo)
            if titulo or subtitulo:  # sem texto fica escondido, pronto pra quem precisar dizer algo depois
                self.subtitulo = QLabel(subtitulo)
                self.subtitulo.setObjectName("CartaoSubtitulo")
                self.subtitulo.setWordWrap(True)
                self.subtitulo.setVisible(bool(subtitulo))
                textos.addWidget(self.subtitulo)
            cab.addLayout(textos, 1)
            if acao:
                cab.addWidget(acao, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)
            raiz.addLayout(cab)

        self.corpo = QVBoxLayout()
        self.corpo.setContentsMargins(0, 0, 0, 0)
        self.corpo.setSpacing(tema.ESPACO)
        raiz.addLayout(self.corpo, 1)


def _espacar_letras(rotulo: QLabel, px: float) -> None:
    fonte = rotulo.font()
    fonte.setLetterSpacing(fonte.SpacingType.AbsoluteSpacing, px)
    rotulo.setFont(fonte)


def pintar_icone(widget: QWidget, arquivo: Path, tinta: str, lado: int, x: float | None = None) -> None:
    """Desenha um ícone de traço centrado na altura do widget (e na largura, sem `x`)."""
    px = logos.pixmap_de_contorno(arquivo, tinta, lado)
    topo = (widget.height() - lado) / 2
    esquerda = (widget.width() - lado) / 2 if x is None else x
    pintor = QPainter(widget)
    pintor.drawPixmap(QPointF(esquerda, topo), px)
    pintor.end()


class Pilula(QLabel):
    """Texto curto em pílula. Variantes: neutra, bom, feito, atencao, ruim. Neutra e feito saem como texto simples
    (sem caixa); a caixa fica pro que pede atenção ou é resultado.

    Cor nunca vai sozinha: as variantes de status ganham um ícone desenhado antes do texto (✓ no bom e no feito,
    alerta na atenção e no ruim). "feito" é o "bom" de algo que já aconteceu (cobrada). `icone` troca o da variante
    (ex.: a seta de uma rentabilidade).
    """

    ICONES = {"neutra": None, "bom": "check", "feito": "check", "atencao": "alert-circle", "ruim": "alert-triangle"}
    CORES = {"bom": "VERDE", "feito": "VERDE", "atencao": "DOURADO", "ruim": "VERMELHO"}
    LADO_ICONE = 14

    def __init__(self, texto: str, variante: str = "neutra", parent: QWidget | None = None, icone: str | None = None):
        super().__init__(parent)
        if variante not in self.ICONES:
            raise ValueError(f"variante desconhecida: {variante!r}")
        self.setObjectName("Pilula")
        self.setFixedHeight(24)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.definir(texto, variante, icone)

    def definir(self, texto: str, variante: str = "neutra", icone: str | None = None) -> None:
        """Troca texto e variante (reaplica o estilo)."""
        if variante not in self.ICONES:
            raise ValueError(f"variante desconhecida: {variante!r}")
        self._icone = (icone or self.ICONES[variante]) if variante != "neutra" else icone
        self.setProperty("variante", variante)
        self.setProperty("icone", bool(self._icone))
        self.setText(texto)
        _repolir(self)
        QApplication.sendEvent(self, QEvent(QEvent.Type.StyleChange))  # sem isto o QLabel mantém o padding da variante anterior

    def paintEvent(self, evento) -> None:
        super().paintEvent(evento)
        if self._icone:
            cor = getattr(tema, self.CORES.get(self.property("variante"), "TEXTO_SECUNDARIO"))
            sem_caixa = self.property("variante") in ("neutra", "feito")
            pintar_icone(self, logos.interface(self._icone), cor, self.LADO_ICONE, x=0 if sem_caixa else 9)


class BarraProgresso(QWidget):
    """Barra de progresso fina: trilho escuro de cantos arredondados e, por cima, o preenchimento verde.

    `definir(fracao)` vai de 0 a 1. Com `apagada=True` (meta encerrada) o preenchimento fica cinza esverdeado.
    O percentual em texto fica a cargo de quem usa a barra (ao lado dela).
    """

    ALTURA = 10

    def __init__(self, fracao: float = 0.0, apagada: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        self._fracao = 0.0
        self._apagada = apagada
        self.setFixedHeight(self.ALTURA)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.definir(fracao)

    def valor(self) -> float:
        return self._fracao

    def definir(self, fracao: float, apagada: bool | None = None) -> None:
        self._fracao = min(1.0, max(0.0, float(fracao)))
        if apagada is not None:
            self._apagada = apagada
        self.update()

    def paintEvent(self, _evento) -> None:
        pintor = QPainter(self)
        pintor.setRenderHint(QPainter.RenderHint.Antialiasing)
        pintor.setPen(Qt.PenStyle.NoPen)
        trilho = QRectF(self.rect())
        raio = trilho.height() / 2
        pintor.setBrush(QColor(tema.BORDA))
        pintor.drawRoundedRect(trilho, raio, raio)
        if self._fracao > 0:
            largura = max(trilho.height(), trilho.width() * self._fracao)  # nunca menor que a ponta arredondada
            pintor.setBrush(QColor(tema.TEXTO_APAGADO if self._apagada else tema.VERDE))
            pintor.drawRoundedRect(QRectF(trilho.x(), trilho.y(), largura, trilho.height()), raio, raio)


class NumeroDestaque(QWidget):
    """Rótulo pequeno + número grande em negrito + linha de apoio opcional.

    `destaque=True` pinta o número na cor de destaque (ex.: o "Livre"). `adicionar(widget)` põe algo
    embaixo, como uma `Pilula`.
    """

    def __init__(
        self,
        rotulo: str,
        valor: str,
        apoio: str = "",
        destaque: bool = False,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(6)

        self.rotulo = QLabel(rotulo)
        self.rotulo.setObjectName("NumeroRotulo")
        self.rotulo.setWordWrap(True)

        self.valor = QLabel(valor)
        self.valor.setObjectName("NumeroValor")
        self.valor.setProperty("destaque", destaque)

        self.apoio = QLabel(apoio)
        self.apoio.setObjectName("NumeroApoio")
        self.apoio.setWordWrap(True)
        self.apoio.setVisible(bool(apoio))

        for w in (self.rotulo, self.valor, self.apoio):
            self._layout.addWidget(w)
        self._layout.addStretch(1)

    def definir(self, valor: str, apoio: str | None = None) -> None:
        """Atualiza o número; a linha de apoio só muda se `apoio` for dado."""
        self.valor.setText(valor)
        if apoio is not None:
            self.apoio.setText(apoio)
            self.apoio.setVisible(bool(apoio))

    def adicionar(self, widget: QWidget) -> None:
        """Acrescenta um widget (ex.: `Pilula`) logo abaixo do número, alinhado à esquerda."""
        self._layout.insertWidget(self._layout.count() - 1, widget, 0, Qt.AlignmentFlag.AlignLeft)


class GradeResponsiva(QWidget):
    """Itens em grade: tantas colunas quantas couberem (cada item com `largura_minima_item`), até um item por
    coluna. Com 4 itens: 4 lado a lado, 2 × 2 ou empilhados, conforme a largura. `colunas_permitidas` restringe quantas
    colunas a grade pode ter (a maior que cabe)."""

    def __init__(
        self,
        largura_minima_item: int = 200,
        espaco: int = 24,
        parent: QWidget | None = None,
        colunas_permitidas: tuple[int, ...] | None = None,
    ):
        super().__init__(parent)
        self._minimo = largura_minima_item
        self._permitidas = colunas_permitidas  # ex.: (6, 3, 2, 1) com 6 itens: nunca 5 + 1
        self._itens: list[QWidget] = []
        self._colunas = 0
        self._grade = QGridLayout(self)
        self._grade.setContentsMargins(0, 0, 0, 0)
        self._grade.setSpacing(espaco)

    def adicionar(self, widget: QWidget) -> None:
        self._itens.append(widget)
        self._distribuir(max(self._colunas, 1))

    def colunas(self) -> int:
        return self._colunas

    def reordenar(self, itens: list[QWidget]) -> None:
        """Mesmos itens em outra ordem (ex.: o destaque primeiro)."""
        if itens != self._itens:
            self._itens = list(itens)
            self._distribuir(max(self._colunas, 1))

    def _distribuir(self, colunas: int) -> None:
        for w in self._itens:
            self._grade.removeWidget(w)
        for c in range(len(self._itens)):
            self._grade.setColumnStretch(c, 1 if c < colunas else 0)
        for i, w in enumerate(self._itens):
            self._grade.addWidget(w, i // colunas, i % colunas)
        self._colunas = colunas

    def definir_largura_minima(self, largura: int) -> None:
        self._minimo = largura
        self._ajustar_colunas(self.width())

    def _ajustar_colunas(self, largura: int) -> None:
        espaco = self._grade.spacing()
        cabem = (largura + espaco) // (self._minimo + espaco)
        colunas = max(1, min(len(self._itens), cabem))
        if len(self._itens) == 4 and colunas == 3:  # 3 + 1 fica torto: prefira 2 × 2
            colunas = 2
        if self._permitidas:
            colunas = max((c for c in self._permitidas if c <= colunas), default=1)
        if colunas != self._colunas:
            self._distribuir(colunas)

    def resizeEvent(self, evento) -> None:
        self._ajustar_colunas(evento.size().width())
        super().resizeEvent(evento)


class BlocoResposta(Cartao):
    """A resposta da tela em número grande e, embaixo de uma linha, os números de apoio (o Resumo do Início é o
    modelo). No lugar de vários cartões iguais, em que todo número grita igual."""

    def __init__(
        self,
        resposta: NumeroDestaque,
        apoios: list[NumeroDestaque],
        titulo: str = "",
        acao: QWidget | None = None,
        largura_minima_apoio: int = 185,
        parent: QWidget | None = None,
    ):
        super().__init__(titulo, acao=acao, parent=parent)
        resposta.valor.setProperty("heroi", True)
        self.corpo.addWidget(resposta)
        linha = QFrame()
        linha.setObjectName("Separador")
        linha.setFixedHeight(1)
        self.corpo.addSpacing(tema.ESPACO)
        self.corpo.addWidget(linha)
        self.corpo.addSpacing(tema.ESPACO)
        self.grade = GradeResponsiva(largura_minima_apoio, 3 * tema.ESPACO, colunas_permitidas=(len(apoios), 1))
        for numero in apoios:
            self.grade.adicionar(numero)
        self.corpo.addWidget(self.grade)


class BotaoPrimario(QPushButton):
    """Botão verde de ação principal."""

    def __init__(self, texto: str, parent: QWidget | None = None):
        super().__init__(texto, parent)
        self.setObjectName("BotaoPrimario")
        self.setCursor(Qt.CursorShape.PointingHandCursor)


class BotaoMenu(QToolButton):
    """O botão de três pontos de um cartão ou linha: as ações menos usadas num menu, pra não amontoar botões à vista.

    `acao(texto, ao_clicar)` acrescenta uma ação e a devolve (QAction: `trigger()`, `setVisible`, `setEnabled`).
    """

    def __init__(self, nome_acessivel: str, dica: str = "", parent: QWidget | None = None, icone: str = "dots"):
        super().__init__(parent)
        self.icone = icone
        self.setObjectName("BotaoMenu")
        self.setToolTip(dica)
        self.setAccessibleName(nome_acessivel)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.setMenu(QMenu(self))

    def paintEvent(self, evento) -> None:
        super().paintEvent(evento)
        pintar_icone(self, logos.interface(self.icone), tema.TEXTO if self.underMouse() else tema.TEXTO_SECUNDARIO, 18)

    def acao(self, texto: str, ao_clicar) -> QAction:
        a = self.menu().addAction(texto)
        a.triggered.connect(ao_clicar)
        return a

    def separador(self) -> None:
        self.menu().addSeparator()


class BotaoIcone(QPushButton):
    """Botão só de ícone (ex.: mês anterior); `dica` vira a dica e o nome acessível."""

    def __init__(self, icone: str, dica: str, nome: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self.icone = icone
        if nome:
            self.setObjectName(nome)
        self.setToolTip(dica)
        self.setAccessibleName(dica)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, evento) -> None:
        super().paintEvent(evento)
        cor = tema.TEXTO_DESABILITADO if not self.isEnabled() else tema.TEXTO if self.underMouse() else tema.TEXTO_SECUNDARIO
        pintar_icone(self, logos.interface(self.icone), cor, 16)


class BotaoSecundario(QPushButton):
    """Botão só com contorno."""

    def __init__(self, texto: str, parent: QWidget | None = None):
        super().__init__(texto, parent)
        self.setObjectName("BotaoSecundario")
        self.setCursor(Qt.CursorShape.PointingHandCursor)


class Segmentado(QFrame):
    """Grupo de botões exclusivos (tipo abas). Emite `escolhido(opcao)` quando o usuário troca."""

    escolhido = Signal(str)

    def __init__(self, opcoes: list[str], atual: str | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        if not opcoes:
            raise ValueError("Segmentado precisa de ao menos uma opção")
        self.setObjectName("Segmentado")
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)  # uma parada de Tab por grupo; os botões ficam NoFocus
        self._grupo = QButtonGroup(self)
        self._grupo.setExclusive(True)
        self._botoes: dict[str, QPushButton] = {}

        linha = QHBoxLayout(self)
        linha.setContentsMargins(3, 3, 3, 3)
        linha.setSpacing(2)
        for opcao in opcoes:
            b = QPushButton(opcao)
            b.setObjectName("SegmentadoOpcao")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self._grupo.addButton(b)
            linha.addWidget(b)
            self._botoes[opcao] = b
        self._botoes[atual if atual in self._botoes else opcoes[0]].setChecked(True)
        self._grupo.buttonClicked.connect(lambda b: self.escolhido.emit(b.text()))

    def atual(self) -> str:
        return self._grupo.checkedButton().text()

    def keyPressEvent(self, evento) -> None:
        """Setas trocam a opção (pulando as desligadas), como um clique; o resto segue pro pai (Enter do diálogo)."""
        passo = {Qt.Key.Key_Left: -1, Qt.Key.Key_Up: -1, Qt.Key.Key_Right: 1, Qt.Key.Key_Down: 1}.get(evento.key())
        if passo is None:
            super().keyPressEvent(evento)
            return
        evento.accept()
        botoes = list(self._botoes.values())
        i = botoes.index(self._grupo.checkedButton()) + passo
        while 0 <= i < len(botoes):
            if botoes[i].isEnabled():
                botoes[i].click()
                return
            i += passo

    def definir(self, opcao: str) -> None:
        """Seleciona uma opção por código, sem emitir o sinal."""
        self._botoes[opcao].setChecked(True)

    def habilitar(self, opcao: str, habilitada: bool, dica: str = "") -> None:
        """Liga ou desliga uma opção; desligada, mostra `dica` ao passar o mouse."""
        self._botoes[opcao].setEnabled(habilitada)
        self._botoes[opcao].setToolTip("" if habilitada else dica)

    def clicar(self, opcao: str) -> None:
        """Simula o clique do usuário (emite o sinal). Útil em testes."""
        self._botoes[opcao].click()


class ItemLancamento(QFrame):
    """Linha da lista de recentes. Emite `clicado(id)` ao clicar.

    `valor_centavos` é positivo para entrada e negativo para saída. O número fica sempre na
    cor do texto: quem diferencia entrada de saída é o marcador (o ícone da categoria, verde na entrada) e o sinal (+ / −).
    `parcela` (ex.: "3/6") aparece apagada logo depois da descrição, que é quem encurta.
    `recorrente` põe um ícone de repetir discreto antes da categoria (veio de uma assinatura ou gasto fixo).
    `meta` é guardar/retirar dinheiro de uma meta: cofrinho dourado e valor sem sinal, pra não parecer gasto.
    `transferencia` (ex.: "Inter → Caixa") é uma transferência entre contas próprias: setas trocadas, valor sem
    sinal, e o texto no lugar de "categoria · conta".
    """

    clicado = Signal(int)

    def __init__(
        self,
        id_lancamento: int,
        descricao: str,
        categoria: str,
        conta: str,
        data: str,
        valor_centavos: int,
        parcela: str = "",
        recorrente: bool = False,
        meta: bool = False,
        transferencia: str = "",
        parent: QWidget | None = None,
        *,
        compacto: bool = False,
    ):
        super().__init__(parent)
        self.id_lancamento = id_lancamento
        self.setObjectName("ItemLancamento")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(49 if compacto else 60)

        entrada = valor_centavos > 0
        tipo = "meta" if meta else "transferencia" if transferencia else "entrada" if entrada else "saida"
        icone = logos.interface("pig-money" if meta else "arrows-exchange") if meta or transferencia else logos.icone_da_categoria(categoria)
        tinta = {"meta": tema.DOURADO, "entrada": tema.VERDE}.get(tipo, tema.TEXTO_SECUNDARIO)
        marcador = QLabel()
        marcador.setObjectName("ItemMarcador")
        marcador.setProperty("tipo", tipo)
        marcador.setFixedSize(32, 32)
        marcador.setAlignment(Qt.AlignmentFlag.AlignCenter)
        marcador.setPixmap(logos.pixmap_de_contorno(icone, tinta, 18))

        self.descricao = RotuloElidido(descricao, "ItemDescricao")
        self.parcela = QLabel(f"({parcela})" if parcela else "")
        self.parcela.setObjectName("ItemDetalhe")
        self.parcela.setVisible(bool(parcela))
        titulo = QHBoxLayout()
        titulo.setSpacing(6)
        titulo.addWidget(self.descricao, 1)
        titulo.addWidget(self.parcela)
        texto = transferencia or f"{'Meta' if meta else categoria} · {conta}"
        self.detalhe = RotuloElidido(texto, "ItemDetalhe")
        if recorrente:
            self.icone_recorrente = QLabel()
            self.icone_recorrente.setPixmap(logos.pixmap_de_contorno(logos.interface("repeat"), tema.TEXTO_APAGADO, 12))
            self.icone_recorrente.setToolTip("Assinatura ou gasto fixo")

        sinal = "" if meta or transferencia else "+" if entrada else "−"
        self.valor = QLabel(f"{sinal}{formatar_brl(abs(valor_centavos))}")
        self.valor.setObjectName("ItemValor")
        self.valor.setProperty("entrada", tipo == "entrada")
        self.data = QLabel(data)
        self.data.setObjectName("ItemData")
        self.data.setVisible(bool(data))  # na lista agrupada por dia, a data fica no cabeçalho
        if compacto:
            self.setToolTip(texto)
            self.descricao.setToolTip(f"{descricao} · {texto}")
            self.detalhe.setParent(self)
            self.detalhe.hide()
            linha = QHBoxLayout(self)
            linha.setContentsMargins(0, 0, 4, 0)
            linha.setSpacing(12)
            linha.addWidget(marcador)
            linha.addLayout(titulo, 3)
            if recorrente:
                linha.addWidget(self.icone_recorrente)
            linha.addWidget(self.data, 1)
            self.valor.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            linha.addWidget(self.valor, 2)
            return
        detalhe = QHBoxLayout()
        detalhe.setSpacing(4)
        if recorrente:
            detalhe.addWidget(self.icone_recorrente)
        detalhe.addWidget(self.detalhe, 1)
        textos = QVBoxLayout()
        textos.setSpacing(2)
        textos.addStretch(1)
        textos.addLayout(titulo)
        textos.addLayout(detalhe)
        textos.addStretch(1)

        direita = QVBoxLayout()
        direita.setSpacing(2)
        direita.addStretch(1)
        direita.addWidget(self.valor, 0, Qt.AlignmentFlag.AlignRight)
        direita.addWidget(self.data, 0, Qt.AlignmentFlag.AlignRight)
        direita.addStretch(1)

        linha = QHBoxLayout(self)
        linha.setContentsMargins(8, 0, 12, 0)
        linha.setSpacing(12)
        linha.addWidget(marcador)
        linha.addLayout(textos, 1)
        linha.addLayout(direita)

    def mouseReleaseEvent(self, evento) -> None:
        if evento.button() == Qt.MouseButton.LeftButton and self.rect().contains(evento.position().toPoint()):
            self.clicado.emit(self.id_lancamento)
        super().mouseReleaseEvent(evento)


def _desenhar_seta(widget: QWidget) -> None:
    """Chevron "v" no canto direito de um campo de lista (o QSS esconde a seta nativa)."""
    pintor = QPainter(widget)
    pintor.setRenderHint(QPainter.RenderHint.Antialiasing)
    caneta = QPen(QColor(tema.TEXTO_APAGADO), 1.6)
    caneta.setCapStyle(Qt.PenCapStyle.RoundCap)
    caneta.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    pintor.setPen(caneta)
    x, y = widget.width() - 20, widget.height() / 2
    pintor.drawPolyline([QPointF(x - 4, y - 2), QPointF(x, y + 2), QPointF(x + 4, y - 2)])


class Marcador(QCheckBox):
    """Caixinha de marcar no tema: quadrado de cantos arredondados, verde com ✓ quando marcado."""

    TAMANHO = 20

    def __init__(self, texto: str, parent: QWidget | None = None):
        super().__init__(texto, parent)
        self.setObjectName("Marcador")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, evento) -> None:
        super().paintEvent(evento)
        if not self.isChecked():
            return
        opcao = QStyleOptionButton()
        self.initStyleOption(opcao)
        caixa = self.style().subElementRect(QStyle.SubElement.SE_CheckBoxIndicator, opcao, self)
        pintor = QPainter(self)
        pintor.setRenderHint(QPainter.RenderHint.Antialiasing)
        caneta = QPen(QColor(tema.TEXTO_SOBRE_VERDE if self.isEnabled() else tema.TEXTO_DESABILITADO), 2.0)
        caneta.setCapStyle(Qt.PenCapStyle.RoundCap)
        caneta.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        pintor.setPen(caneta)
        x, y, l = caixa.x(), caixa.y(), caixa.width()
        pintor.drawPolyline([QPointF(x + l * 0.27, y + l * 0.52), QPointF(x + l * 0.43, y + l * 0.68), QPointF(x + l * 0.74, y + l * 0.32)])


class CampoLista(QComboBox):
    """QComboBox com a seta desenhada à mão (combina com o tema)."""

    def paintEvent(self, evento) -> None:
        super().paintEvent(evento)
        _desenhar_seta(self)


class CampoData(QDateEdit):
    """QDateEdit com calendário em popup e a mesma seta do `CampoLista`."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setCalendarPopup(True)
        self.setDisplayFormat("dd/MM/yyyy")
        calendario = self.calendarWidget()  # fim de semana sem o vermelho padrão (vermelho aqui é status "ruim")
        formato = QTextCharFormat()
        formato.setForeground(QColor(tema.TEXTO_SECUNDARIO))
        calendario.setHeaderTextFormat(formato)
        for dia in (Qt.DayOfWeek.Saturday, Qt.DayOfWeek.Sunday):
            calendario.setWeekdayTextFormat(dia, formato)

    def focusNextPrevChild(self, proximo: bool) -> bool:
        """Tab sai do campo todo (o padrão do Qt para a cada dia/mês/ano, três paradas por data)."""
        return QWidget.focusNextPrevChild(self, proximo)

    def paintEvent(self, evento) -> None:
        super().paintEvent(evento)
        _desenhar_seta(self)
