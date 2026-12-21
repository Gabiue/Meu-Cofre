"""Elementos do tema opcional Grandark. A ilustração fica fixa enquanto a coluna financeira rola."""

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton, QToolTip, QVBoxLayout, QWidget

from meu_cofre.lancamentos import formatar_brl
from meu_cofre.relatorios import ResumoMes
from meu_cofre.ui import logos, tema
from meu_cofre.ui.componentes import BotaoIcone, BotaoMenu
from meu_cofre.ui.graficos import MESES_CURTOS, brl_curto, ticks_bonitos


def icone(nome: str, cor: str) -> QIcon:
    return QIcon(logos.pixmap_de_contorno(logos.interface(nome), cor, 19))


class BarraGrandark(QWidget):
    """Barra flutuante. Em meia tela, as abas conservam ícones, dicas, nomes acessíveis e atalhos."""

    navegar = Signal(str)

    def __init__(self, abas: dict[str, str]):
        super().__init__()
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(22, 16, 22, 4)
        barra = QFrame()
        barra.setObjectName("BarraGrandark")
        coluna.addWidget(barra)
        linha = QHBoxLayout(barra)
        linha.setContentsMargins(16, 5, 12, 5)
        linha.setSpacing(8)
        simbolo = QLabel()
        simbolo.setPixmap(logos.pixmap_de_contorno(logos.interface("grandark"), tema.LIMAO, 22))
        linha.addWidget(simbolo)
        linha.addWidget(QLabel("meu-cofre"))
        linha.addStretch()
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
            botao.setIconSize(QSize(19, 19))
            botao.setIcon(simbolo_aba)
            linha.addWidget(botao)
        linha.addStretch()
        self.olho = BotaoIcone("eye", "Ocultar dados do Início")
        self.olho.setCheckable(True)
        self.olho.toggled.connect(self._trocar_olho)
        linha.addWidget(self.olho)
        self.novo = BotaoIcone("plus", "Novo lançamento (Ctrl+N)")
        linha.addWidget(self.novo)
        self.ajustes = BotaoMenu("Ajustes", "Contas, categorias, relatório e tema", icone="settings")
        linha.addWidget(self.ajustes)

    def _trocar_olho(self, oculto: bool) -> None:
        self.olho.icone = "eye-off" if oculto else "eye"
        dica = "Mostrar dados do Início" if oculto else "Ocultar dados do Início"
        self.olho.setToolTip(dica)
        self.olho.setAccessibleName(dica)

    def atualizar(self, aba: str, largura: int) -> None:
        self.botoes[aba].setChecked(True)
        self.olho.setVisible(aba == "inicio")
        self.novo.setVisible(aba != "inicio")
        for botao in self.botoes.values():
            nome = botao.accessibleName().split("/")[0]
            botao.setText(" " + nome if largura >= 990 else "")


class ArteGrandark(QWidget):
    """Mantém a proporção da arte e suaviza o encontro com o fundo em janelas altas ou largas."""

    imagem = None

    def paintEvent(self, evento) -> None:
        if self.imagem is None:
            self.imagem = QPixmap(str(Path(__file__).with_name("grandark.png")))
        if self.imagem.isNull():
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        largura = min(w * 1.08, h * 0.97)
        altura = largura * self.imagem.height() / self.imagem.width()
        y = (h - altura) * (0.15 if altura > h else 0.5)
        p.drawPixmap(QRectF(0, y, largura, altura), self.imagem, QRectF(self.imagem.rect()))
        transparente = QColor(tema.FUNDO)
        transparente.setAlpha(0)
        for x1, y1, x2, y2 in ((min(w, largura) * 0.84, 0, min(w, largura), 0), (0, y + altura * 0.84, 0, y + altura),
                               (0, y + 0.05 * altura, 0, y)):
            fundo = QLinearGradient(x1, y1, x2, y2)
            fundo.setColorAt(0, transparente)
            fundo.setColorAt(1, QColor(tema.FUNDO))
            p.fillRect(self.rect(), fundo)
        p.end()


class LegendaFluxo(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(214, 32)
        self.setAccessibleName("Entradas em amarelo e saídas em cinza")

    def paintEvent(self, evento) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for x, texto, cor in ((2, "Entradas", tema.LIMAO), (120, "Saídas", tema.TEXTO_SECUNDARIO)):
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
        ticks = ticks_bonitos(0, max(5, maximo), 6)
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
        for campo, cor in (("entradas", tema.LIMAO), ("saidas", tema.TEXTO_SECUNDARIO)):
            pontos = [QPointF(x(i), y(getattr(dia, campo))) for i, dia in enumerate(self.dias)]
            p.setPen(QPen(QColor(cor), 2))
            if n > 1:
                p.drawPolyline(pontos)
            p.setBrush(QColor(cor))
            for i in marcas:
                p.drawEllipse(pontos[i], 2.5, 2.5)
            if self.indice is not None:
                p.drawEllipse(pontos[self.indice], 4, 4)
        p.end()
