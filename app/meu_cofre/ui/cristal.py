"""O cristal de cada tipo de investimento, com lapidação e cor próprias, e as placas de metal que o seguram."""

from math import hypot

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient

from meu_cofre.ui import tema
from meu_cofre.ui.lamina import _caminho, _mistura
from meu_cofre.ui.mira import CORES_DOS_TIPOS

CORTES = {  # o contorno, de -100 a 100
    "renda_fixa": [(0, -100), (52, -58), (52, 58), (0, 100), (-52, 58), (-52, -58)],
    "tesouro": [(-34, -88), (34, -88), (68, -52), (68, 52), (34, 88), (-34, 88), (-68, 52), (-68, -52)],
    "acao": [(14, -108), (50, -30), (34, 42), (-10, 108), (-46, 34), (-34, -40)],
    "fii": [(0, -96), (70, -36), (56, 84), (-56, 84), (-70, -36)],
}
PLACAS = [  # metade do engaste; a outra é a mesma, girada
    ("#0f1218", [(-128, -20), (-104, -92), (-44, -140), (30, -132), (4, -104), (-54, -88), (-86, -44), (-90, 14), (-116, 52)]),
    ("#39404c", [(-120, -22), (-98, -86), (-42, -130), (12, -126), (-6, -112), (-60, -94), (-92, -48), (-96, 6), (-112, 34)]),
    ("#69727e", [(-98, -86), (-42, -130), (-52, -108), (-88, -72)]),
    ("#55606c", [(-120, -22), (-98, -86), (-88, -72), (-106, -18)]),
    ("#222932", [(-106, -18), (-96, 6), (-112, 34), (-120, -22)]),
    (tema.LIMAO, [(-83, -92), (-78, -98), (-68, -84), (-73, -80)]),
    ("#39404c", [(62, -112), (98, -84), (112, -44), (96, -52), (84, -78)]),
    ("#69727e", [(62, -112), (98, -84), (84, -78)]),
]


def desenhar_cristal(p: QPainter, tipo: str, centro: QPointF, raio: float, luz: float = 1.0) -> None:
    """`luz` de 0 a 1 é a parte das facetas acesas, na ordem do relógio. Com 1, o meio também acende e a fenda abre."""
    cor = CORES_DOS_TIPOS[tipo]
    fora = [(x * raio / 100, y * raio / 100) for x, y in CORTES[tipo]]
    dentro = [(x * 0.52, y * 0.6) for x, y in fora]
    n, grande = len(fora), raio > 40
    p.save()
    p.translate(centro)
    p.setPen(Qt.PenStyle.NoPen)
    if grande and luz:
        halo = QRadialGradient(QPointF(), raio * 1.5)
        tinta = QColor(cor)
        tinta.setAlphaF(0.26 * luz)
        halo.setColorAt(0, tinta)
        tinta.setAlphaF(0)
        halo.setColorAt(1, tinta)
        p.setBrush(halo)
        p.drawEllipse(QPointF(), raio * 1.5, raio * 1.5)
    for k in range(n):
        a, b, c, d = fora[k], fora[(k + 1) % n], dentro[(k + 1) % n], dentro[k]
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        claro = (-0.62 * mx - 0.78 * my) / max(1, hypot(mx, my))  # a luz vem de cima, da esquerda
        p.fillPath(_caminho([a, b, c, d]), _mistura("#171a22", "#69727e", 0.34 + 0.26 * claro))
        p.setOpacity(min(1, max(0, luz * n - k)))
        p.fillPath(_caminho([a, b, c, d]), _mistura("#10141b", cor, 0.58 + 0.34 * claro))
        p.setOpacity(1)
        p.fillPath(_caminho([a, ((c[0] + d[0]) / 2, (c[1] + d[1]) / 2), d]), QColor("#1effffff" if claro > 0 else "#26000000"))
    pronta = luz >= 1
    mesa = QLinearGradient(QPointF(-raio * 0.4, -raio * 0.6), QPointF(raio * 0.4, raio * 0.6))
    mesa.setColorAt(0, _mistura(cor, "#ffffff", 0.5) if pronta else QColor("#4a5060"))
    mesa.setColorAt(1, _mistura("#10141b", cor, 0.7) if pronta else QColor("#262a35"))
    p.fillPath(_caminho(dentro), mesa)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(cor if luz else "#7c8496"), max(1, raio * 0.014)))
    p.drawPath(_caminho(fora))
    p.setPen(QPen(QColor("#55ffffff"), max(0.6, raio * 0.008)))
    p.drawPath(_caminho(dentro))
    if grande:
        largura, alto = raio * (0.2 if pronta else 0.07), raio * 0.42
        fenda = QPainterPath(QPointF(0, -alto))
        fenda.quadTo(QPointF(largura, 0), QPointF(0, alto))
        fenda.quadTo(QPointF(-largura, 0), QPointF(0, -alto))
        p.fillPath(fenda, QColor("#0d141a"))
    p.restore()


def desenhar_engaste(p: QPainter, centro: QPointF, raio: float) -> None:
    p.save()
    p.translate(centro)
    p.scale(raio / 100, raio / 100)
    for _ in range(2):
        for cor, pontos in PLACAS:
            p.fillPath(_caminho(pontos), QColor(cor))
        p.rotate(180)
    p.restore()
