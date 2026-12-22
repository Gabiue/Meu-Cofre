"""Cartões do tema Grandark na aba Assinaturas. Os valores prontos para exibir vêm da aba."""

import os
from datetime import date
from math import cos, hypot, pi, sin
from random import Random

from PySide6.QtCore import QEasingCurve, QElapsedTimer, QPointF, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from meu_cofre.lancamentos import formatar_brl
from meu_cofre.ui import logos, tema
from meu_cofre.ui.graficos import MESES_CURTOS
from meu_cofre.ui.orbita import desenhar_olho

LILAS = "#c5bbf1"
APOIO = "#bcbdd0"
FUNDO = "#1c1e25"
FAIXA = "#232633"
CORES = (tema.MENTA, LILAS, tema.LIMAO, "#8d9fca", "#e6a6b1", "#d6b48b")


def _texto(p, x, y, texto, tamanho=15, cor=None, medio=False, largura=None, alinhar="esquerda"):
    fonte = QFont(p.font())
    fonte.setWeight(QFont.Weight.Medium if medio else QFont.Weight.Normal)
    fonte.setPixelSize(tamanho)
    p.setFont(fonte)
    p.setPen(QColor(cor or tema.TEXTO))
    if largura is not None:
        texto = p.fontMetrics().elidedText(texto, Qt.TextElideMode.ElideRight, max(0, int(largura)))
    comprimento = p.fontMetrics().horizontalAdvance(texto)
    if alinhar == "direita":
        x -= comprimento
    elif alinhar == "centro":
        x -= comprimento / 2
    p.drawText(QPointF(x, y), texto)
    return comprimento


def _circulo(p, ponto, raio, cor, vazado=False):
    p.setPen(QPen(QColor(cor), 1) if vazado else Qt.PenStyle.NoPen)
    p.setBrush(Qt.BrushStyle.NoBrush if vazado else QColor(cor))
    p.drawEllipse(ponto, raio, raio)


def _cartao(widget, titulo, icone, detalhe):
    p = QPainter(widget)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(FUNDO))
    p.drawRoundedRect(QRectF(widget.rect()), 19, 19)
    p.drawPixmap(25, 27, logos.pixmap_de_contorno(logos.interface(icone), LILAS, 22))
    _texto(p, 57, 44, titulo, 20, medio=True)
    _texto(p, widget.width() - 26, 43, detalhe, 13, tema.MENTA if detalhe == "Simulação" else APOIO, alinhar="direita")
    return p


class _CartaoAnimado(QWidget):
    """Só redesenha enquanto visível. Capturas usam a composição inicial e os valores finais."""

    def __init__(self, continuo=False):
        super().__init__()
        self.relogio = QElapsedTimer()
        self.pulso = QTimer(self, interval=40)
        self.pulso.timeout.connect(self._quadro)
        self.continuo = continuo
        self.animacao = QVariantAnimation(self, duration=320, startValue=0.0, endValue=1.0)
        self.animacao.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animacao.valueChanged.connect(self._quadro)
        self.animacao.setCurrentTime(self.animacao.duration())

    def _quadro(self):
        if not self.visibleRegion().isEmpty():
            self.update()

    def transicao(self):
        self.animacao.stop()
        if self.isVisible() and not os.environ.get("MEU_COFRE_SCREENSHOT"):
            self.animacao.start()
        else:
            self.animacao.setCurrentTime(self.animacao.duration())
        self.update()

    def showEvent(self, evento):
        super().showEvent(evento)
        if self.continuo and not os.environ.get("MEU_COFRE_SCREENSHOT"):
            self.relogio.start()
            self.pulso.start()

    def hideEvent(self, evento):
        self.pulso.stop()
        self.animacao.stop()
        self.animacao.setCurrentTime(self.animacao.duration())
        super().hideEvent(evento)

    def segundos(self):
        return self.relogio.elapsed() / 1000 if self.pulso.isActive() else 0


class ResumoCiclos(_CartaoAnimado):
    """A ordem dos satélites é a das despesas ativas. A identidade é sempre o id da recorrência."""

    def __init__(self):
        super().__init__(continuo=True)
        self.setFixedHeight(170)
        self.ids = []
        self.marcadas = set()
        self.destaque = None
        self.olhar = QPointF()
        self.destino = QPointF()
        self.valores = self.anteriores = (0, 0, 0)
        self.rotulos = self.apoios = ("", "", "")
        self.simulando = False
        rng = Random(185)
        self.estrelas = [(QPointF(rng.uniform(-270, 225), rng.uniform(-84, 90)), rng.uniform(0.35, 1.05))
                         for _ in range(85)]

    def definir(self, ids, marcadas, valores, rotulos, apoios, simulando):
        self.ids = ids
        self.marcadas = set(marcadas)
        self.rotulos, self.apoios = rotulos, apoios
        textos = self._formatar(valores, simulando)
        self.setAccessibleName(". ".join(f"{r}: {v}. {a}" for r, v, a in zip(rotulos, textos, apoios, strict=True)))
        self.setToolTip(self.accessibleName())
        if self.valores != valores or simulando != self.simulando:
            self.anteriores = self._interpolar()
            if self.simulando != simulando:
                # O terceiro campo alterna entre contagem e dinheiro.
                self.anteriores = (*self.anteriores[:2], valores[2])
            self.simulando = simulando
            self.valores = valores
            self.transicao()
        self.update()

    @staticmethod
    def _formatar(valores, simulando):
        mensal, anual, terceiro = valores
        return formatar_brl(mensal), formatar_brl(anual), formatar_brl(terceiro) if simulando else terceiro

    def _interpolar(self):
        t = self.animacao.currentValue()
        return tuple(round(a + (b - a) * t) if isinstance(b, int) else b
                     for a, b in zip(self.anteriores, self.valores, strict=True))

    def destacar(self, rid):
        self.destaque = rid
        self.update()

    def acompanhar(self, posicao):
        if not self.pulso.isActive():
            return
        delta = posicao - QPointF(self._centro(), 85) if posicao is not None else QPointF()
        self.destino = QPointF(delta.x() * 3.2, delta.y() * 1.8) / max(100, hypot(delta.x(), delta.y()))

    def _centro(self):
        inicio = self._limite()
        return self.width() - min(220, (self.width() - inicio) / 2)

    def _limite(self):
        return 340 if self.height() > 170 else min(855, int(self.width() * .77))

    def _planeta(self, p):
        p.save()
        centro = self._centro()
        p.setClipRect(QRectF(self._limite(), 0, self.width() - self._limite(), 170), Qt.ClipOperation.IntersectClip)
        p.translate(centro, 85)
        escala = min(1, (self.width() - centro - 9) / 211)
        for ponto, raio in self.estrelas:
            _circulo(p, ponto, raio, "#9b9bb6")
        for x, y, cor in [(-156, -51, LILAS), (-88, 62, tema.LIMAO), (131, -48, tema.TEXTO), (84, 59, LILAS)]:
            p.setPen(QPen(QColor(cor), 1))
            p.drawLine(x - 2, y, x + 2, y)
            p.drawLine(x, y - 4, x, y + 4)

        trilhos = [(211, 47, "#9390b8"), (165, 39, "#838ca8"), (121, 33, "#8fcbb5")]
        p.save()
        p.rotate(-14)
        p.scale(escala, 1)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for rx, ry, cor in [*trilhos, (343, 78, "#3a3e51"), (297, 63, "#40455d")]:
            p.setPen(QPen(QColor(cor), 1))
            p.drawEllipse(QPointF(), rx, ry)
        p.restore()
        tamanho = max(0.72, escala)
        _circulo(p, QPointF(), 74 * tamanho, "#45485f", True)
        _circulo(p, QPointF(), 65 * tamanho, "#121620")
        _circulo(p, QPointF(), 65 * tamanho, "#7f819c", True)
        _circulo(p, QPointF(), 59 * tamanho, "#1a1d2a")
        _circulo(p, QPointF(), 55 * tamanho, "#323749", True)
        p.setPen(QPen(QColor("#63657a"), 1))
        for i in range(44):
            angulo = i * 2 * pi / 44
            if abs(sin(angulo)) > .5:
                vetor = QPointF(cos(angulo), sin(angulo)) * tamanho
                p.drawLine(vetor * 58, vetor * 61)
        p.save()
        p.rotate(-14)
        p.scale(escala, 1)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for rx, ry, cor in trilhos:
            p.setPen(QPen(QColor(cor), 1))
            p.drawArc(QRectF(-rx, -ry, rx * 2, ry * 2), 0, -180 * 16)
        p.restore()
        p.save()
        p.scale(0.93 * tamanho, 0.93 * tamanho)
        self.olhar += (self.destino - self.olhar) * 0.45
        desenhar_olho(p, 1, self.olhar)
        p.restore()
        p.rotate(-14)
        t = self.segundos()
        for i, rid in enumerate(self.ids):
            rx, ry, _ = trilhos[i % 3]
            fase = (3.53, 2.15, 0.86, 0.52, 3.93)[i % 5] + (i // 5) * 2.4 + t * 12 / rx
            ponto = QPointF(rx * escala * cos(fase), ry * sin(fase))
            aceso = rid == self.destaque
            cor = tema.LIMAO if aceso else (tema.MENTA, tema.LIMAO, tema.MENTA, LILAS, LILAS)[i % 5]
            raio = 6 if aceso else 4
            if aceso or i < 2:
                _circulo(p, ponto, raio + 4, cor if aceso else "#607075", True)
            _circulo(p, ponto, raio + 1, FAIXA)
            _circulo(p, ponto, raio, cor, rid in self.marcadas)
        p.restore()

    def paintEvent(self, evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        borda = QPainterPath()
        borda.addRoundedRect(QRectF(self.rect()), 19, 19)
        p.setClipPath(borda)
        p.fillRect(self.rect(), QColor(FAIXA))
        self._planeta(p)
        compacto = self.height() > 170
        espaco = self._limite()
        xs = [0, int(espaco * .415), int(espaco * .707), espaco]
        valores = self._formatar(self._interpolar(), self.simulando)
        for i, valor in enumerate(valores):
            p.save()
            if compacto:
                if i:
                    p.translate((i-1)*self.width()/2, 140)
                x = 24
                largura = (self.width()/2 if i else espaco) - 34
            else:
                x = xs[i] + (29 if espaco > 740 else 15)
                largura = xs[i+1] - x - 10
            if i and (not compacto or i == 2):
                p.setPen(QPen(QColor("#3e4253"), 1))
                p.drawLine(0 if compacto else xs[i], 38, 0 if compacto else xs[i], 131)
            _texto(p, x, 53 if i else 45, self.rotulos[i], 15 if i else 17, APOIO if i else "#daebe3", not i, largura)
            fonte = QFont(p.font())
            fonte.setWeight(QFont.Weight.Medium)
            fonte.setPixelSize(26 if i else 44)
            p.setFont(fonte)
            tamanho = min(fonte.pixelSize(), int(fonte.pixelSize() * largura / max(1, p.fontMetrics().horizontalAdvance(valor))))
            _texto(p, x, 92 if i else 100, valor, max(13, tamanho), tema.LIMAO if self.simulando and not i else tema.TEXTO, True, largura)
            _texto(p, x, 121 if i else 132, self.apoios[i], 14 if i else 15, APOIO if i else tema.MENTA, largura=largura)
            p.restore()
        p.end()


class AgendaCiclos(_CartaoAnimado):
    def __init__(self):
        super().__init__(continuo=True)
        self.setFixedHeight(276)
        self.itens = []
        self.simulando = False

    def definir(self, itens, hoje: date, simulando):
        self.itens, self.hoje, self.simulando = itens, hoje, simulando
        resumo = [f"{d:%d/%m/%Y} {nome} {formatar_brl(valor)}" for d, nome, valor in itens]
        self.setAccessibleName("Próximos pagamentos. " + (". ".join(resumo) or "Nenhum pagamento previsto"))
        self.setToolTip(self.accessibleName())
        self.update()

    def paintEvent(self, evento):
        p = _cartao(self, "Próximos pagamentos", "credit-card", "Simulação" if self.simulando else "")
        if not self.itens:
            _texto(p, 26, 145, "Nenhum pagamento previsto", 15, APOIO)
        else:
            p.setPen(QPen(QColor("#46505b"), 1.5))
            p.drawLine(37, 82, 37, 82 + 40 * (len(self.itens) - 1))
        for i, (dia, nome, valor) in enumerate(self.itens):
            y = 82 + i * 40
            destaque = i == 0
            ponto = QPointF(37, y)
            _circulo(p, ponto, 7, FUNDO)
            _circulo(p, ponto, 4.2, tema.LIMAO if destaque else tema.MENTA)
            if destaque:
                _circulo(p, ponto, 8 + 1.8 * sin(self.segundos() * 2.5), "#9b9e5d", True)
            _texto(p, 58, y + 5, f"{dia.day:02} {MESES_CURTOS[dia.month-1]}", 14, tema.LIMAO if destaque else APOIO, True)
            fim = self.width() - 26
            fim -= _texto(p, fim, y + 5, formatar_brl(valor), 15, medio=True, alinhar="direita") + 14
            x = 134 + _texto(p, 134, y + 5, nome, largura=fim - 134) + 12
            if destaque:
                dias = (dia - self.hoje).days
                prazo = "Amanhã" if dias == 1 else f"Em {dias} dias"
                if x + p.fontMetrics().horizontalAdvance(prazo) < fim:
                    _texto(p, x, y + 5, prazo, 13, tema.LIMAO)
        p.end()


class CategoriasCiclos(_CartaoAnimado):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(227)
        self.valores = {}
        self.anteriores = {}
        self.cores = {}
        self.detalhe = "Saídas mensais"
        self.simulando = False

    def _interpolar(self):
        t = self.animacao.currentValue()
        return {nome: round(self.anteriores.get(nome, 0) * (1-t) + valor * t)
                for nome, valor in self.valores.items()}

    def definir(self, valores, simulando):
        self.simulando = simulando
        self.cores = {nome: CORES[i] for i, nome in enumerate(valores)}
        if list(valores.items()) != list(self.valores.items()):
            self.anteriores = self._interpolar()
            self.valores = valores
            self.transicao()
        self.setFixedHeight(max(227, 99 + 31 * len(valores)))
        texto = ". ".join(f"{nome}: {formatar_brl(valor)}" for nome, valor in valores.items())
        self.setAccessibleName("Por categoria. " + (texto or "Sem despesas"))
        self.setToolTip(self.accessibleName())
        self.update()

    def paintEvent(self, evento):
        p = _cartao(self, "Por categoria", "tag", "Após a simulação" if self.simulando else self.detalhe)
        valores = self._interpolar()
        total = sum(valores.values())
        y = (self.height() + 44) / 2
        inicio = 90
        raio = min(57, self.width() // 8)
        cx = raio + 35
        _circulo(p, QPointF(cx, y), raio, "#414554", True)
        for i, (nome, valor) in enumerate(valores.items()):
            cor = self.cores[nome]
            if valor:
                angulo = valor / total * 360
                p.setPen(QPen(QColor(cor), 11, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
                margem = min(2.4, angulo / 3) if valor != total else 0
                p.drawArc(QRectF(cx-raio, y-raio, 2*raio, 2*raio), round((inicio-margem/2)*16), round((margem-angulo)*16))
                inicio -= angulo
            linha = y + (i - (len(valores) - 1) / 2) * 31
            x = 2 * raio + 72
            _circulo(p, QPointF(x, linha), 4, cor, not valor)
            fim = self.width() - 26
            fim -= _texto(p, fim, linha + 5, formatar_brl(valor), 15, tema.TEXTO if valor else APOIO, True, alinhar="direita")
            _texto(p, x + 15, linha + 5, nome, 14, APOIO, largura=fim - x - 23)
        if total:
            maior = max(valores, key=valores.get)
            _texto(p, cx, y+4, f"{valores[maior]/total:.0%}", 23, medio=True, alinhar="centro")
            _texto(p, cx, y+22, maior, 12, APOIO, largura=raio*1.5, alinhar="centro")
        else:
            _texto(p, cx, y+6, "R$ 0", 18, APOIO, alinhar="centro")
            if not valores:
                _texto(p, 2 * raio + 72, y+5, "Sem despesas", 15, APOIO)
        p.end()
