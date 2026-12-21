"""Navegação e gráfico do tema opcional Grandark."""

from math import exp, sin

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QIcon, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton, QToolTip, QWidget

from meu_cofre.lancamentos import formatar_brl
from meu_cofre.relatorios import ResumoMes
from meu_cofre.ui import logos, tema
from meu_cofre.ui.componentes import BotaoIcone, BotaoMenu, NumeroDestaque
from meu_cofre.ui.graficos import MESES_CURTOS, brl_curto, ticks_bonitos


def margem_lateral(largura: int) -> int:
    """Mantém o cabeçalho e os dados no mesmo eixo, inclusive em monitores ultralargos."""
    return max(24, min(84, largura // 25), (largura - 1540) // 2)


def icone(nome: str, cor: str) -> QIcon:
    return QIcon(logos.pixmap_de_contorno(logos.interface(nome), cor, 19))


class BarraGrandark(QWidget):
    """Barra flutuante. Em meia tela, as abas conservam ícones, dicas, nomes acessíveis e atalhos."""

    navegar = Signal(str)

    def __init__(self, abas: dict[str, str]):
        super().__init__()
        self.linha = QHBoxLayout(self)
        self.linha.setContentsMargins(24, 18, 24, 4)
        self.linha.setSpacing(8)
        simbolo = QLabel()
        simbolo.setPixmap(logos.pixmap_de_contorno(logos.interface("grandark"), tema.LIMAO, 20))
        self.linha.addWidget(simbolo)
        marca = QLabel("meu-cofre")
        marca.setObjectName("MarcaGrandark")
        self.linha.addWidget(marca)
        self.linha.addStretch()
        barra = QFrame()
        barra.setObjectName("BarraGrandark")
        self.linha.addWidget(barra)
        linha = QHBoxLayout(barra)
        linha.setContentsMargins(4, 4, 4, 4)
        linha.setSpacing(3)
        self.grupo = QButtonGroup(self)
        self.botoes = {}
        icones = ("home", "repeat", "credit-card", "target", "chart-line")
        for i, ((nome, texto), desenho) in enumerate(zip(abas.items(), icones, strict=True), 1):
            botao = QPushButton()
            botao.setCheckable(True)
            botao.setAccessibleName(texto)
            botao.setToolTip(f"{texto} (Ctrl+{i})")
            botao.setCursor(Qt.CursorShape.PointingHandCursor)
            botao.clicked.connect(lambda _, n=nome: self.navegar.emit(n))
            self.grupo.addButton(botao)
            self.botoes[nome] = botao
            simbolo_aba = icone(desenho, tema.GRANDARK["TEXTO"])
            simbolo_aba.addPixmap(logos.pixmap_de_contorno(logos.interface(desenho), tema.LIMAO, 19),
                                  QIcon.Mode.Normal, QIcon.State.On)
            botao.setIconSize(QSize(17, 17))
            botao.setIcon(simbolo_aba)
            linha.addWidget(botao)
        self.linha.addStretch()
        self.olho = BotaoIcone("eye", "Ocultar dados do Início", "AcaoGrandark")
        self.olho.setCheckable(True)
        self.olho.toggled.connect(self._trocar_olho)
        self.linha.addWidget(self.olho)
        self.novo = BotaoIcone("plus", "Novo lançamento (Ctrl+N)", "AcaoGrandark")
        self.linha.addWidget(self.novo)
        self.ajustes = BotaoMenu("Ajustes", "Contas, categorias, relatório e tema", icone="settings")
        self.linha.addWidget(self.ajustes)

    def _trocar_olho(self, oculto: bool) -> None:
        self.olho.icone = "eye-off" if oculto else "eye"
        dica = "Mostrar dados do Início" if oculto else "Ocultar dados do Início"
        self.olho.setToolTip(dica)
        self.olho.setAccessibleName(dica)

    def atualizar(self, aba: str, largura: int) -> None:
        margem = margem_lateral(largura)
        self.linha.setContentsMargins(margem, 20, margem, 6)
        self.botoes[aba].setChecked(True)
        self.olho.setVisible(aba == "inicio")
        self.novo.setVisible(aba != "inicio")
        for botao in self.botoes.values():
            nome = botao.accessibleName().split("/")[0]
            botao.setText(" " + nome if largura >= 960 else "")


class SaldoInicio(NumeroDestaque):
    """O detalhe decorativo só ocupa o espaço livre à direita do texto e nunca alarga a coluna."""

    paisagem = False

    def largura_paisagem(self) -> int:
        if not self.paisagem or tema.modo_atual != "grandark":
            return 0
        espaco = self.width() - self.valor.sizeHint().width() - 32
        largura = min(espaco, int(self.width() * 0.52), 460)
        return largura if largura >= 180 else 0

    def paintEvent(self, evento) -> None:
        super().paintEvent(evento)
        largura = self.largura_paisagem()
        if not largura:
            return

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(self.width() - largura, (self.height() - 120) / 2)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(tema.LIMAO))
        p.drawEllipse(QPointF(largura * 0.63, 26), 9, 9)
        p.setBrush(QColor(tema.FUNDO))
        p.drawEllipse(QPointF(largura * 0.64, 23), 8, 8)
        for x, y in ((0.19, 43), (0.48, 19), (0.79, 30), (0.85, 16), (0.51, 39)):
            p.setBrush(QColor(tema.TEXTO_APAGADO))
            p.drawEllipse(QPointF(largura * x, y), 0.85, 0.85)

        # Curvas de nível. O traço se dissolve nas duas bordas e nas linhas da frente.
        for i in range(20):
            t = i / 19
            tinta = QColor(tema.MENTA)
            tinta.setAlphaF(0.45 * (1 - t) ** 0.75)
            gradiente = QLinearGradient(0, 0, largura, 0)
            gradiente.setColorAt(0, Qt.GlobalColor.transparent)
            gradiente.setColorAt(0.32, tinta)
            gradiente.setColorAt(0.75, tinta)
            gradiente.setColorAt(1, Qt.GlobalColor.transparent)
            p.setPen(QPen(QBrush(gradiente), 0.85))
            pontos = []
            for passo in range(121):
                x = passo / 120
                pico = 37 * exp(-((x - 0.38 - 0.28 * t) / 0.15) ** 2)
                serra = 25 * exp(-((x - 0.81 + 0.14 * t) / 0.19) ** 2)
                y = 79 + 36 * t - (pico + serra + 4 * sin(17 * x - 5 * t)) * (1 - 0.66 * t)
                pontos.append(QPointF(x * largura, y))
            p.drawPolyline(pontos)
        p.end()


class LegendaFluxo(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(214, 32)
        self.setAccessibleName("Entradas em verde-menta e saídas em amarelo")

    def paintEvent(self, evento) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for x, texto, cor in ((2, "Entradas", tema.MENTA), (120, "Saídas", tema.LIMAO)):
            p.setPen(QPen(QColor(cor), 2))
            p.setBrush(QColor(cor))
            p.drawLine(x, 16, x + 25, 16)
            p.drawEllipse(QPointF(x + 12.5, 16), 3, 3)
            p.setPen(QColor(tema.TEXTO))
            p.drawText(x + 33, 21, texto)
        p.end()


class FluxoAcumulado(QWidget):
    """Duas linhas com escala comum, do início do mês até o último dia observado."""

    def __init__(self):
        super().__init__()
        self.setMouseTracking(True)
        self.dias: list[ResumoMes] = []
        self.mes = 1
        self.indice = None

    def definir(self, dias: list[ResumoMes], mes: int) -> None:
        self.dias, self.mes = dias, mes
        self.indice = None
        total = dias[-1] if dias else ResumoMes(0, 0)
        self.setAccessibleName(f"Acumulado do mês. Entradas {formatar_brl(total.entradas)}, saídas {formatar_brl(total.saidas)}")
        self.update()

    def _plano(self) -> QRectF:
        return QRectF(78, 12, self.width() - 104, self.height() - 46)

    def mouseMoveEvent(self, evento) -> None:
        plano = self._plano()
        if not self.dias or not (self.dias[-1].entradas or self.dias[-1].saidas) or not plano.contains(evento.position()):
            self._limpar()
            return
        i = round((evento.position().x() - plano.left()) / plano.width() * (len(self.dias) - 1))
        self.indice = i
        dia = self.dias[i]
        QToolTip.showText(evento.globalPosition().toPoint(),
                          f"{i + 1} {MESES_CURTOS[self.mes - 1]} · Acumulado\n"
                          f"Entradas  {formatar_brl(dia.entradas)}\nSaídas  {formatar_brl(dia.saidas)}", self)
        self.update()

    def _limpar(self) -> None:
        if self.indice is not None:
            self.indice = None
            QToolTip.hideText()
            self.update()

    def leaveEvent(self, evento) -> None:
        self._limpar()

    def paintEvent(self, evento) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QColor(tema.TEXTO_SECUNDARIO))
        if not self.dias or not (self.dias[-1].entradas or self.dias[-1].saidas):
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Nenhuma movimentação neste mês")
            p.end()
            return
        fonte = p.font()
        fonte.setPixelSize(13)
        p.setFont(fonte)
        plano = self._plano()
        maximo = max(self.dias[-1].entradas, self.dias[-1].saidas)
        ticks = ticks_bonitos(0, max(5, maximo), 5)
        n = len(self.dias)

        def x(i):
            return plano.left() + plano.width() * i / max(n - 1, 1)

        def y(valor):
            return plano.bottom() - plano.height() * valor / ticks[-1]

        for t in ticks:
            p.setPen(QPen(QColor(tema.BORDA), 1, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(plano.left(), y(t)), QPointF(plano.right(), y(t)))
            p.setPen(QColor(tema.TEXTO_SECUNDARIO))
            texto = brl_curto(t) if ticks[1] >= 100 else formatar_brl(round(t))
            p.drawText(QRectF(0, y(t) - 10, 68, 20), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, texto)
        marcas = sorted({0} | {max(0, round(n * i / 4) - 1) for i in range(1, 5)})
        for i in marcas:
            p.drawText(QRectF(x(i) - 25, plano.bottom() + 9, 50, 20), Qt.AlignmentFlag.AlignCenter,
                       f"{i + 1:02} {MESES_CURTOS[self.mes - 1]}")
        if self.indice is not None:
            pos = x(self.indice)
            p.setPen(QColor(tema.TEXTO_APAGADO))
            p.drawLine(QPointF(pos, plano.top()), QPointF(pos, plano.bottom()))
        for campo, cor in (("entradas", tema.MENTA), ("saidas", tema.LIMAO)):
            pontos = [QPointF(x(i), y(getattr(dia, campo))) for i, dia in enumerate(self.dias)]
            p.setPen(QPen(QColor(cor), 2))
            if n > 1:
                p.drawPolyline(pontos)
            p.setBrush(QColor(cor))
            p.drawEllipse(pontos[-1], 2.8, 2.8)
            if self.indice is not None:
                p.drawEllipse(pontos[self.indice], 4, 4)
        p.end()
