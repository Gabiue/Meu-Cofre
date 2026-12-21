"""Calendário do Início Grandark. O anel mostra o mês do painel e o olho sinaliza a privacidade."""

import os
from calendar import monthrange
from datetime import date
from math import cos, hypot, pi, sin

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QAbstractButton, QWidget

from meu_cofre.ui import tema
from meu_cofre.ui.graficos import MESES_CURTOS


def _amendoa(largura: float, altura: float) -> QPainterPath:
    """Duas curvas cúbicas com as pontas no eixo horizontal."""
    x, y = largura * 0.26, altura * 4 / 3
    caminho = QPainterPath(QPointF(-largura, 0))
    caminho.cubicTo(-x, -y, x, -y, largura, 0)
    caminho.cubicTo(x, y, -x, y, -largura, 0)
    caminho.closeSubpath()
    return caminho


def desenhar_olho(p: QPainter, abertura: float, olhar: QPointF) -> None:
    def placa(cor, *pontos):
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(cor))
        p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in pontos]))

    # Duas metades opostas. As placas acompanham as pálpebras, sem deformar a íris.
    for lado in (1, -1):
        p.save()
        p.scale(lado, lado * (0.43 + 0.57 * abertura))
        placa("#10151c", (-53, 0), (-38, -5), (-46, -18), (-18, -14), (-10, -31), (2, -24),
              (18, -26), (27, -14), (46, -19), (40, -4), (53, 0), (35, 8), (-30, 7))
        placa("#39404c", (-49, -16), (-27, -11), (-15, -19), (-10, -34), (2, -25), (18, -29),
              (27, -15), (44, -18), (34, -6), (13, -4), (-21, -1))
        placa("#69727e", (-49, -16), (-25, -12), (-35, -6))
        placa("#5a6572", (-10, -34), (-4, -21), (-19, -16))
        placa("#222932", (-10, -34), (2, -25), (-4, -21))
        placa("#55606c", (18, -29), (17, -18), (27, -15))
        placa("#0c141b", (-50, 0), (-25, -9), (-8, -22), (12, -22), (29, -10), (43, -8), (49, 0))
        placa("#81c7aa", (-50, -1), (-32, -5), (-20, -14), (-9, -18), (-25, -7), (-29, -3))
        placa("#a8ebce", (-34, -6), (-25, -17), (-29, -8))
        placa("#d5ef89", (36, -2), (42, 0), (36, 2), (33, 0))
        p.restore()

    p.fillPath(_amendoa(37, 1.5 + 15.5 * abertura), QColor("#a6e9c8"))
    if abertura <= 0:
        return
    p.fillPath(_amendoa(33, 14 * abertura), QColor("#418573"))
    p.fillPath(_amendoa(30, 12 * abertura), QColor("#23413d"))
    p.save()
    p.setClipPath(_amendoa(38, 22 * abertura))
    p.setBrush(QColor("#121b20"))
    p.setPen(QPen(QColor(tema.MENTA), 1.6))
    p.drawEllipse(QPointF(), 20, 20)
    p.setPen(QPen(QColor("#b7ce5e"), 2))
    p.setBrush(QColor(tema.LIMAO))
    p.drawEllipse(QPointF(), 14.4, 14.4)
    p.setPen(QPen(QColor("#9959683b"), 0.85))
    for i in range(24):
        direcao = QPointF(cos(pi * i / 12), sin(pi * i / 12))
        p.drawLine(direcao * (14 if i % 3 else 11), direcao * 15)
    p.translate(olhar)
    pupila = QPainterPath(QPointF(0, -15))
    pupila.cubicTo(-8, -5, -7, 6, 0, 15)
    pupila.cubicTo(7, 6, 8, -5, 0, -15)
    p.fillPath(pupila, QColor("#0d141a"))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#faffdf"))
    p.drawEllipse(QPointF(-5.6, -6.2), 2, 2)
    p.restore()


class Orbita(QAbstractButton):
    """Não consulta o banco. Na tela de privacidade, fecha e permanece fechado."""

    def __init__(self, parent: QWidget, privado: bool = False):
        super().__init__(parent)
        self.privado = privado
        self.mes = None
        self.dia = self.total = 0
        self.setFixedSize(176, 176)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCheckable(not privado)
        self.toggled.connect(self._atualizar_dica)
        self._abertura = self._animacao(440 if not privado else 280, 0.0 if privado else 1.0)
        self._progresso = self._animacao(650, 1.0)
        self._olhar = self._animacao(115, QPointF())
        self._atualizar_dica()

    def _animacao(self, duracao, inicial):
        anim = QVariantAnimation(self, duration=duracao, startValue=inicial, endValue=inicial)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.valueChanged.connect(lambda _: self.update())
        return anim

    @staticmethod
    def _iniciar(anim, de, ate):
        anim.stop()
        anim.setStartValue(de)
        anim.setEndValue(ate)
        anim.start()
        if os.environ.get("MEU_COFRE_SCREENSHOT"):
            anim.setCurrentTime(anim.duration())

    def showEvent(self, evento):
        super().showEvent(evento)
        if not self.privado:
            self._iniciar(self._abertura, 0.0, 1.0)

    def fechar(self):
        self._iniciar(self._abertura, 1.0, 0.0)

    def hideEvent(self, evento):
        super().hideEvent(evento)
        self.setChecked(False)
        for anim in (self._abertura, self._progresso, self._olhar):
            anim.stop()
        # A troca de aba ou o modo privado podem interromper o preenchimento do anel.
        self._progresso.setCurrentTime(self._progresso.duration())
        self._abertura.setCurrentTime(self._abertura.duration())
        self._olhar.setStartValue(QPointF())
        self._olhar.setEndValue(QPointF())

    def definir_mes(self, mes: tuple[int, int], hoje: date):
        total = monthrange(*mes)[1]
        dia = hoje.day if mes == (hoje.year, hoje.month) else total
        if self.mes == mes and self.dia == dia:
            return
        self.mes, self.dia, self.total = mes, dia, total
        self._atualizar_dica()
        if not self.privado and self.isVisible():
            self._iniciar(self._progresso, 0.0, 1.0)
        else:
            self._progresso.setCurrentTime(self._progresso.duration())
        self.update()

    def _atualizar_dica(self):
        if self.privado:
            dica = "Mostrar dados do Início"
        elif self.mes:
            ano, mes = self.mes
            acao = "Voltar ao olho" if self.isChecked() else "Ver data"
            dica = f"{acao} · {self.dia} de {self.total} dias · {MESES_CURTOS[mes - 1]}/{ano}"
        else:
            dica = "Ver data"
        self.setAccessibleName(dica)
        self.setToolTip(dica)

    def acompanhar(self, delta: QPointF):
        if self.privado or self.isChecked() or os.environ.get("MEU_COFRE_SCREENSHOT"):
            return
        distancia = max(100, hypot(delta.x(), delta.y()))
        destino = QPointF(3.2 * delta.x(), 1.8 * delta.y()) / distancia
        if (destino - self._olhar.endValue()).manhattanLength() > 0.05:
            self._iniciar(self._olhar, self._olhar.currentValue(), destino)

    def paintEvent(self, evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(self.width() / 2, self.height() / 2)
        p.scale(self.width() / 176, self.height() / 176)
        p.setBrush(QColor("#1c1e2b"))
        p.setPen(QPen(QColor(tema.MENTA), 1.5) if self.hasFocus() else Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(), 83, 83)
        preenchidos = round(self.dia * self._progresso.currentValue())
        for i in range(self.total):
            angulo = 2 * pi * i / self.total - pi / 2
            direcao = QPointF(cos(angulo), sin(angulo))
            ultimo = i == preenchidos - 1
            cor = QColor(tema.LIMAO if i < preenchidos else "#484b5b")
            p.setPen(QPen(cor, 3.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(direcao * 61, direcao * (74 if ultimo else 71))
            if ultimo:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(cor)
                p.drawEllipse(direcao * 83, 3.5, 3.5)
        if self.isChecked() and self.mes:
            fonte = p.font()
            for texto, y, tamanho in ((MESES_CURTOS[self.mes[1] - 1].upper(), -24, 12),
                                     (str(self.dia), 5, 36), (f"de {self.total} dias", 32, 12)):
                fonte.setPixelSize(tamanho)
                p.setFont(fonte)
                p.setPen(QColor(tema.TEXTO if tamanho == 36 else "#c2bfda"))
                p.drawText(QRectF(-48, y - 24, 96, 48), Qt.AlignmentFlag.AlignCenter, texto)
        else:
            desenhar_olho(p, self._abertura.currentValue(), self._olhar.currentValue())
        p.end()
