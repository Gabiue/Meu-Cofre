"""Faixa do valor e instrumento de progresso do Novo lançamento Grandark."""

import os
from math import cos, pi, sin
from random import Random

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QApplication, QWidget

from meu_cofre.ui import tema
from meu_cofre.ui.orbita import desenhar_olho


def animar():
    preferencias = QApplication.styleHints()
    return not os.getenv("MEU_COFRE_SCREENSHOT") and preferencias.accessibility().motionPreference() != Qt.MotionPreference.ReducedMotion


def transicao(pai, duracao, atualizar):
    anim = QVariantAnimation(pai, duration=duracao, startValue=0.0, endValue=1.0)
    anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
    anim.valueChanged.connect(atualizar)
    return anim


def _placa(p, indice, progresso):
    """Duas faces de metal com um filete de menta. As pontas inclinadas deixam a emenda visível."""
    p.save()
    p.rotate(indice * 72 + 36)
    p.translate(0, -5 * (1 - progresso))

    def setor(cor, externo, interno, deslocamento):
        pontos = []
        for raio, inicio, passo in ((externo, -34, 1), (interno, 32 + deslocamento, -1)):
            for i in range(23):
                angulo = (inicio + passo * 3 * i) * pi / 180
                pontos.append(QPointF(raio * sin(angulo), -raio * cos(angulo)))
        p.setBrush(QColor(cor))
        p.drawPolygon(QPolygonF(pontos))

    p.setPen(Qt.PenStyle.NoPen)
    setor("#10151e", 57, 47, 4)
    setor("#383f51", 56, 49, 4)
    setor("#535e70", 56, 54, 1)
    p.setOpacity(progresso)
    setor("#547e76", 56, 49, 4)
    setor("#a3e7c9", 56, 53, 2)
    p.restore()


class Nucleo(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(152)
        self.progresso = self.alvo = 0.0
        self.fechamento = 0.0
        self.placas = transicao(self, 620, self._mover)
        self.palpebra = transicao(self, 175, self._fechar)
        rng = Random(76)
        self.pontos = [(rng.uniform(-245, 120), rng.uniform(-76, 76), rng.uniform(.5, 1.1)) for _ in range(62)]

    def definir(self, alvo):
        if self.alvo == alvo:
            return
        self.alvo = alvo
        self.placas.stop()
        if animar() and self.isVisible():
            self.placas.setDuration(180 + int(88 * abs(alvo - self.progresso)))
            self.placas.setStartValue(self.progresso)
            self.placas.setEndValue(float(alvo))
            self.placas.start()
        else:
            self._mover(alvo)

    def _mover(self, valor):
        self.progresso = valor
        self.update()

    def _fechar(self, valor):
        self.fechamento = valor
        self.update()

    def fechar(self):
        self.placas.stop()
        self._mover(5)
        self.palpebra.start()

    def reabrir(self):
        self.palpebra.stop()
        self._fechar(0)

    def paintEvent(self, evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        faixa = QPainterPath()
        faixa.addRoundedRect(QRectF(self.rect()), 16, 16)
        p.fillPath(faixa, QColor("#242836"))
        p.setClipPath(faixa)
        p.translate(self.width() - 119, 76)
        p.setPen(QPen(QColor("#303445"), 0.9))
        for raio in (85, 110, 142, 180, 221):
            p.drawEllipse(QPointF(), raio, raio)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#70778a"))
        for x, y, r in self.pontos:
            p.drawEllipse(QPointF(x, y), r, r)
        for x, y, cor in [(-140, -26, "#c5bbf1"), (-196, 42, "#adb6cf"), (89, 27, tema.LIMAO), (66, -55, tema.MENTA)]:
            p.setBrush(QColor(cor))
            p.drawPolygon(QPolygonF([QPointF(x + dx, y + dy) for dx, dy in
                                     [(0,-5),(.6,-.6),(3,0),(.6,.6),(0,5),(-.6,.6),(-3,0),(-.6,-.6)]]))
        p.setBrush(QColor("#1a1e2a"))
        p.drawEllipse(QPointF(), 66, 66)
        for i in range(80):
            a = pi * (i / 40 + self.progresso / 50)
            eixo = QPointF(cos(a), sin(a))
            p.setPen(QPen(QColor("#494f62" if i % 4 else "#7a8296"), 1))
            p.drawLine(eixo * (62 if i % 4 else 60), eixo * 65)
        p.setBrush(QColor("#121722"))
        p.setPen(QPen(QColor("#2c3543"), 1))
        p.drawEllipse(QPointF(), 46, 46)
        for i in range(5):
            _placa(p, i, min(1, max(0, self.progresso - i)))
        p.scale(.86, .86)
        desenhar_olho(p, (.49 + .51 * self.progresso / 5) * (1 - self.fechamento), QPointF(-2, 0))
        p.end()
