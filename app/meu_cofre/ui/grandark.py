"""Navegação e gráfico do tema opcional Grandark."""

from random import Random

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton, QToolTip, QWidget

from meu_cofre.lancamentos import formatar_brl
from meu_cofre.relatorios import ResumoMes
from meu_cofre.ui import logos, tema
from meu_cofre.ui.componentes import BlocoResposta, BotaoIcone, BotaoMenu, NumeroDestaque
from meu_cofre.ui.orbita import Orbita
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
    """O calendário ocupa apenas a sobra à direita do saldo, sem alargar o cartão."""

    paisagem = False

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.orbita = Orbita(self)
        self.orbita.hide()

    def largura_paisagem(self) -> int:
        if not self.paisagem or tema.modo_atual != "grandark":
            return 0
        texto = max(self.valor.sizeHint().width(), self._layout.minimumSize().width())
        espaco = self.width() - texto - 20
        return min(176, espaco) if espaco >= 136 else 0

    def ajustar_orbita(self):
        lado = self.largura_paisagem()
        self.orbita.setVisible(lado > 0)
        if lado:
            self.orbita.setFixedSize(lado, lado)
            self.orbita.move(self.width() - lado - 10, (self.height() - lado) // 2)
            self.orbita.raise_()
        self.update()

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        self.ajustar_orbita()


class ResumoInicio(BlocoResposta):
    """A faixa superior acompanha o saldo, inclusive com o aviso de relatório ou o título Hoje."""

    def __init__(self, resposta: SaldoInicio, apoios, titulo, acao):
        super().__init__(resposta, apoios, titulo, acao)
        self.saldo = resposta
        self.apoios = apoios
        rng = Random(413)
        self.estrelas = [(rng.uniform(-188, 110), rng.uniform(-91, 85), rng.uniform(0.4, 1)) for _ in range(37)]

    def paintEvent(self, evento):
        super().paintEvent(evento)
        if tema.modo_atual != "grandark":
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        borda = QPainterPath()
        borda.addRoundedRect(QRectF(self.rect()), 19, 19)
        p.setClipPath(borda)
        fim = self.grade.y() - 22
        p.fillRect(0, 0, self.width(), fim, QColor("#232633"))
        if self.grade.colunas() == 3:
            p.setPen(QPen(QColor("#37434a"), 1))
            for numero in self.apoios[1:]:
                x = self.grade.x() + numero.x() - 12
                p.drawLine(x, self.grade.y() + 2, x, self.grade.geometry().bottom() - 2)
        anel = self.saldo.orbita
        if anel.isVisible():
            p.setClipRect(self.saldo.x() + self.saldo.valor.sizeHint().width() + 12, 0,
                          self.width(), fim, Qt.ClipOperation.IntersectClip)
            p.translate(anel.mapTo(self, anel.rect().center()))
            p.setPen(QPen(QColor("#17c5bef9"), 1))
            for raio in (112, 140, 170, 202):
                p.drawEllipse(QPointF(), raio, raio)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#a0e8fff0"))
            for x, y, r in self.estrelas:
                p.drawEllipse(QPointF(x, y), r, r)
            for x, y, cor in ((-127, -41, "#bdb7ed"), (93, 44, tema.LIMAO)):
                p.setPen(QPen(QColor(cor), 1))
                p.drawLine(x - 2, y, x + 2, y)
                p.drawLine(x, y - 4, x, y + 4)
        p.end()


class IconeTitulo(QWidget):
    def __init__(self, fluxo: bool):
        super().__init__()
        self.fluxo = fluxo
        self.setFixedSize(22, 22)

    def paintEvent(self, evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cor = "#c7bfef"
        if self.fluxo:
            p.drawPixmap(0, 0, logos.pixmap_de_contorno(logos.interface("chart-line"), cor, 22))
        else:
            p.setPen(QPen(QColor(cor), 1.55))
            p.drawEllipse(QPointF(11, 11), 8.3, 8.3)
            p.drawPolyline([QPointF(11, 6.5), QPointF(11, 11), QPointF(14.5, 13)])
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
            if n > 1:
                area = QPainterPath(QPointF(plano.left(), plano.bottom()))
                for ponto in pontos:
                    area.lineTo(ponto)
                area.lineTo(plano.right(), plano.bottom())
                tinta = QColor(cor)
                tinta.setAlphaF(0.09)
                gradiente = QLinearGradient(0, plano.top(), 0, plano.bottom())
                gradiente.setColorAt(0, tinta)
                gradiente.setColorAt(1, Qt.GlobalColor.transparent)
                p.fillPath(area, gradiente)
            p.setPen(QPen(QColor(cor), 2))
            if n > 1:
                p.drawPolyline(pontos)
            p.setBrush(QColor(cor))
            p.drawEllipse(pontos[-1], 2.8, 2.8)
            if self.indice is not None:
                p.drawEllipse(pontos[self.indice], 4, 4)
        p.end()
