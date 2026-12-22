"""Topo da aba Cartões no tema Grandark: os cartões são as escamas da lâmina, ao lado do que falta pagar.

A placa da frente é o cartão escolhido e tem o olho aberto. A fenda de cada placa acende na fração já paga da fatura
dele. A emenda entre as duas faturas muda de cor com o prazo. Os textos prontos para exibir vêm da aba.
"""

from typing import NamedTuple

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF, QTransform
from PySide6.QtWidgets import QPushButton, QWidget

from meu_cofre.lancamentos import formatar_brl
from meu_cofre.ui import tema
from meu_cofre.ui.carteira import Carteira
from meu_cofre.ui.ciclos import APOIO, FAIXA, FUNDO, _texto
from meu_cofre.ui.componentes import BotaoPrimario
from meu_cofre.ui.graficos import MESES_CURTOS
from meu_cofre.ui.nucleo import animar
from meu_cofre.ui.orbita import desenhar_olho

DETALHE = "#9fa3b5"
APAGADA = "#5a6075"  # a emenda sem urgência
METAIS = ("#6a5aa8", "#2f8a86", "#a8743a", "#4a62b8", "#a04a6c", "#5f7d3c")
ESCAMA = [(-131, -58), (-110, -80), (58, -80), (74, -92), (88, -80), (112, -80), (146, -98), (134, -60),
          (131, 58), (112, 80), (-40, 80), (-56, 93), (-72, 80), (-108, 80), (-146, 96), (-134, 60)]
FENDA = [(-134, 42), (-96, 34), (-84, 46), (-34, 36), (-22, 48), (28, 36), (40, 48), (88, 34), (98, 44), (134, 32)]
LARGURA_LADO_A_LADO = 960  # abaixo disso a lâmina sobe e as faturas empilham


class Placa(NamedTuple):
    """Textos de uma das faturas. `linhas` são pares (texto, cor)."""

    rotulo: str
    valor: str
    linhas: list[tuple[str, str]]


def _poligono(pontos) -> QPolygonF:
    return QPolygonF([QPointF(x, y) for x, y in pontos])


def _caminho(pontos) -> QPainterPath:
    caminho = QPainterPath()
    caminho.addPolygon(_poligono(pontos))
    caminho.closeSubpath()
    return caminho


def _mistura(base: str, cor: str, t: float) -> QColor:
    a, b = QColor(base), QColor(cor)
    return QColor(*(round(x + (y - x) * t) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3], strict=True)))


def _brilho(p: QPainter, pontos, cor: str, fina: float) -> None:
    p.setBrush(Qt.BrushStyle.NoBrush)
    for largura, alfa in ((13, 26), (7, 60), (fina, 255)):
        tinta = QColor(cor)
        tinta.setAlpha(alfa)
        p.setPen(QPen(tinta, largura, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap, Qt.PenJoinStyle.MiterJoin))
        p.drawPolyline(_poligono(pontos))


def trecho(pontos, fracao: float) -> list[tuple[float, float]]:
    """O começo da linha quebrada, até a fração `fracao` da largura dela."""
    fim = pontos[0][0] + (pontos[-1][0] - pontos[0][0]) * fracao
    feito = [pontos[0]]
    for (x1, y1), (x2, y2) in zip(pontos, pontos[1:]):
        if x2 >= fim:
            return [*feito, (fim, y1 + (y2 - y1) * (fim - x1) / (x2 - x1))]
        feito.append((x2, y2))
    return feito


def _serra(x1, y1, x2, y2, dentes: int, altura: float) -> list[tuple[float, float]]:
    dx, dy = x2 - x1, y2 - y1
    comprimento = (dx * dx + dy * dy) ** 0.5
    pontos = [(x1, y1)]
    for i in range(dentes):
        for t, a in ((0.72, altura), (0.80, -altura * 0.35)):
            k = (i + t) / dentes
            pontos.append((x1 + dx * k - dy / comprimento * a, y1 + dy * k + dx / comprimento * a))
    return [*pontos, (x2, y2)]


class LaminaFaturas(Carteira):
    """Escolha do cartão (clique ou ← / →) e as duas faturas que importam agora."""

    pagar = Signal()
    desfazer = Signal()
    ANGULO = -9

    def __init__(self, parent: QWidget | None = None):
        self._fracoes: dict[int, float] = {}  # quanto da fatura de cada cartão já foi pago (0 a 1)
        self._fracoes_de: dict[int, float] = {}
        self._luz = APAGADA
        self._placas = (Placa("", "", []), Placa("", "", []))
        super().__init__(parent)
        self._fluxo = QVariantAnimation(self, startValue=0.0, endValue=1.0, duration=650)
        self._fluxo.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fluxo.valueChanged.connect(lambda _v: self.update())
        self._fluxo.setCurrentTime(650)
        self.botao_pagar = BotaoPrimario("Marcar como paga")
        self.botao_pagar.setParent(self)
        self.botao_pagar.clicked.connect(self.pagar)
        self.botao_desfazer = QPushButton("Desfazer pagamento", self)
        self.botao_desfazer.setObjectName("BotaoLink")
        self.botao_desfazer.setCursor(Qt.CursorShape.PointingHandCursor)
        self.botao_desfazer.clicked.connect(self.desfazer)
        self._principal = True  # o "Desfazer" é da fatura da placa principal?

    # --- Dados -----------------------------------------------------------------------
    def definir_faturas(self, fracoes: dict[int, float], principal: Placa, secundaria: Placa, luz: str,
                        pagar: bool, desfazer: bool, desfazer_principal: bool) -> None:
        if fracoes != self._fracoes:
            self._fracoes_de = self._fracoes_agora()
            self._fracoes = fracoes
            self._fluxo.stop()
            if animar() and self.isVisible() and self._fracoes_de.keys() == fracoes.keys():
                self._fluxo.start()
            else:
                self._fluxo.setCurrentTime(self._fluxo.duration())
        self._placas, self._luz, self._principal = (principal, secundaria), luz, desfazer_principal
        self.botao_pagar.setVisible(pagar)
        self.botao_desfazer.setVisible(desfazer)
        i, nome, final = next((i, n, f) for i, (c, n, f) in enumerate(self._cartoes, 1) if c == self.atual())
        partes = [f"Cartão {nome} {final}, {i} de {len(self._cartoes)}"]
        partes += [". ".join([placa.rotulo, placa.valor, *(t for t, _c in placa.linhas)]) for placa in self._placas]
        self.setAccessibleName(". ".join(partes))
        if len(self._cartoes) > 1:
            self.setAccessibleDescription("Use as setas para a esquerda e a direita para trocar de cartão")
        self._posicionar()
        self.update()

    def _fracoes_agora(self) -> dict[int, float]:
        t = self._fluxo.currentValue()
        return {c: self._fracoes_de.get(c, f) * (1 - t) + f * t for c, f in self._fracoes.items()}

    def clicar(self, cartao_id: int) -> None:
        super().clicar(cartao_id)
        if not animar():
            self._anim.stop()
            self._passo(1.0)

    # --- Medidas ---------------------------------------------------------------------
    @property
    def estreita(self) -> bool:
        return self.width() < LARGURA_LADO_A_LADO

    def _dimensionar(self, n: int) -> None:
        self.setFixedHeight(520 if self.estreita else 276)

    def resizeEvent(self, evento) -> None:
        super().resizeEvent(evento)
        self._dimensionar(len(self._cartoes))
        self._posicionar()

    def _posicionar(self) -> None:
        for botao in (self.botao_pagar, self.botao_desfazer):
            botao.ensurePolished()
            botao.resize(botao.sizeHint())
        w, pagar, desfazer = self.width(), self.botao_pagar, self.botao_desfazer
        if self.estreita:
            pagar.move(w - 24 - pagar.width(), 288)
            desfazer.move(w - 16 - desfazer.width(), 378 - desfazer.height() // 2 - 9 if self._principal else 480)
        else:
            pagar.move(29, 199)
            x = round(w * 0.775) + 26 if not self._principal else 21 if pagar.isHidden() else 29 + pagar.width() + 14
            desfazer.move(x, 199 + (pagar.height() - desfazer.height()) // 2 if self._principal else 160)

    def _corte(self) -> list[tuple[float, float]]:
        w, h = self.width(), self.height()
        if self.estreita:
            return _serra(0, 420, w, 392, 6, -7)
        return _serra(w * 0.775, 0, w * 0.725, h, 4, 9)

    def _escala_e_passo(self) -> tuple[float, float]:
        """As escamas cabem no espaço livre, com qualquer quantidade de cartões."""
        n = max(1, len(self._cartoes) - 1)
        if self.estreita:
            return 0.92, min(285 / n, ((self.width() - 34) / 0.92 - 292) / n)
        return min(1, (self.width() * 0.725 - 380) / 545), min(124, 248 / n)

    def _canto(self, posicao: float) -> QPointF:
        """Deslocamento da escama ao longo da lâmina (a animação da carteira passa por aqui)."""
        return QPointF(self._escala_e_passo()[1] * posicao, 0)

    def _transformacao(self) -> QTransform:
        escala = self._escala_e_passo()[0]
        t = QTransform()
        if self.estreita:
            t.translate(158, 118)
        else:
            t.translate(424 + 146 * escala, 148)
        t.rotate(self.ANGULO)
        t.scale(escala, escala)
        return t

    def _cartao_em(self, ponto: QPointF) -> int | None:
        local = self._transformacao().inverted()[0].map(ponto)
        contorno = _caminho(ESCAMA)
        for _p, cid, ret in reversed(self._desenho()):
            if contorno.contains(local - ret.topLeft()):
                return cid
        return None

    # --- Desenho ---------------------------------------------------------------------
    def paintEvent(self, evento) -> None:
        if not self._ordem:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        borda = QPainterPath()
        borda.addRoundedRect(QRectF(self.rect()), 19, 19)
        p.setClipPath(borda)
        corte = self._corte()
        if self.estreita:
            principal = _caminho([(0, 0), (w, 0), *reversed(corte)])
            secundaria = _caminho([*((x, y + 8) for x, y in corte), (w, h), (0, h)])
            emenda = [(x, y + 4) for x, y in corte]
        else:
            principal = _caminho([(0, 0), *corte, (0, h)])
            secundaria = _caminho([*((x + 9, y) for x, y in corte), (w, h), (w, 0)])
            emenda = [(x + 4.5, y) for x, y in corte]
        p.fillRect(self.rect(), QColor(tema.FUNDO))
        p.fillPath(principal, QColor(FAIXA))
        p.fillPath(secundaria, QColor(FUNDO))
        p.save()
        p.setClipPath(principal, Qt.ClipOperation.IntersectClip)
        self._pintar_lamina(p)
        p.restore()
        _brilho(p, emenda, self._luz, 1.8)
        self._pintar_textos(p)
        p.end()

    def _pintar_textos(self, p: QPainter) -> None:
        w = self.width()
        principal, secundaria = self._placas
        x, y = (24, 212) if self.estreita else (29, 6)
        # no arranjo largo o texto termina antes da lâmina; no estreito, antes do botão
        fim = w - 24 if self.estreita else 414
        livre = self.botao_pagar.x() - 12 if self.estreita and not self.botao_pagar.isHidden() else fim
        _texto(p, x, y + 45, principal.rotulo, 17, "#daebe3", True, fim - x)
        self._valor(p, x, y + 100, principal.valor, 44, livre - x)
        desfaz = self.estreita and self._principal and not self.botao_desfazer.isHidden()
        for i, (texto, cor) in enumerate(principal.linhas):
            limite = self.botao_desfazer.x() - 12 if i and desfaz else livre if not i else fim
            _texto(p, x, y + 132 + 29 * i, texto, 14 if i else 15, cor, largura=limite - x)
        if self.estreita:
            _texto(p, 24, 462, secundaria.rotulo, 15, APOIO, largura=w * 0.45 - 24)
            self._valor(p, 24, 496, secundaria.valor, 26, w * 0.45 - 24)
            for i, (texto, cor) in enumerate(secundaria.linhas):
                _texto(p, w - 24, 473 + 22 * i, texto, 14, cor, largura=w * 0.55 - 36, alinhar="direita")
            return
        x = round(w * 0.775) + 34
        _texto(p, x, 67, secundaria.rotulo, 15, APOIO, largura=w - 20 - x)
        self._valor(p, x, 106, secundaria.valor, 26, w - 20 - x)
        linhas = [(parte[0].upper() + parte[1:], cor) for texto, cor in secundaria.linhas for parte in texto.split(" · ")]
        for i, (texto, cor) in enumerate(linhas):
            _texto(p, x, 135 + 22 * i, texto, 14, cor, largura=w - 20 - x)

    @staticmethod
    def _valor(p, x, y, valor, tamanho, largura) -> None:
        """Encolhe a fonte antes de cortar um valor."""
        fonte = p.font()
        fonte.setPixelSize(tamanho)
        fonte.setWeight(fonte.Weight.Medium)
        p.setFont(fonte)
        real = p.fontMetrics().horizontalAdvance(valor)
        _texto(p, x, y, valor, max(13, min(tamanho, int(tamanho * largura / max(1, real)))), medio=True, largura=largura)

    def _pintar_lamina(self, p: QPainter) -> None:
        p.setTransform(self._transformacao(), True)
        dentes = [(-60, -46)]
        for x in range(80, 900, 92):
            dentes += [(x, -62), (x + 70, -92), (x + 64, -58)]
        dentes.append((900, 58))
        for x in range(860, 90, -92):
            dentes += [(x, 62), (x - 70, 92), (x - 64, 58)]
        p.fillPath(_caminho([*dentes, (-60, 46)]), QColor("#1a1d27"))
        p.setPen(QPen(QColor("#343948"), 1))
        p.drawLine(0, 2, 900, 2)
        metais = {c[0]: METAIS[i % len(METAIS)] for i, c in enumerate(self._cartoes)}
        dados = {c[0]: c for c in self._cartoes}
        fracoes = self._fracoes_agora()
        for _profundidade, cid, ret in self._desenho():
            p.save()
            p.translate(ret.topLeft())
            self._pintar_escama(p, dados[cid], metais[cid], fracoes.get(cid, 0))
            p.restore()

    def _pintar_escama(self, p: QPainter, cartao: tuple[int, str, str], cor: str, fracao: float) -> None:
        cid, nome, final = cartao
        frente = cid == self._ordem[0]
        contorno = _caminho(ESCAMA)
        p.fillPath(contorno.translated(7, 9), QColor(0, 0, 0, 90))
        metal = QLinearGradient(-130, -80, 120, 90)
        metal.setColorAt(0, _mistura("#343a4b", cor, 0.42 if frente else 0.24))
        metal.setColorAt(0.55, _mistura("#1d212d", cor, 0.22 if frente else 0.12))
        metal.setColorAt(1, QColor("#12151d"))
        p.fillPath(contorno, metal)
        p.save()
        p.setClipPath(contorno, Qt.ClipOperation.IntersectClip)
        for tinta, pontos in (
            (QColor(255, 255, 255, 15), [(-131, -58), (-110, -80), (20, -80), (-60, 38), (-134, 42)]),
            (QColor(0, 0, 0, 70), [*FENDA, (146, 100), (-150, 100)]),
            (QColor(255, 255, 255, 12), [(-84, 46), (-34, 36), (-56, 93), (-72, 80)]),
            (QColor(255, 255, 255, 12), [(40, 48), (88, 34), (112, 80), (60, 80)]),
            (QColor(0, 0, 0, 55), [(112, -80), (146, -98), (134, 60), (112, 80), (122, 0)]),
        ):
            p.fillPath(_caminho(pontos), tinta)
        for tinta, largura in (("#07090d", 6), ("#4a5064", 1.4)):
            p.setPen(QPen(QColor(tinta), largura))
            p.drawPolyline(_poligono(FENDA))
        if fracao > 0:
            _brilho(p, trecho(FENDA, fracao), tema.MENTA, 2.2)
        p.restore()
        foco = frente and self.hasFocus()
        p.setPen(QPen(QColor(tema.LIMAO) if foco else _mistura("#6d7488", cor, 0.45) if frente else QColor("#454b5e"), 2 if foco else 1.3))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(contorno)
        abertura = self._t if frente else 1 - self._t if self._de and cid == self._de[0] else 0
        if frente:
            p.setPen(Qt.PenStyle.NoPen)
            for x, y in FENDA[2:-1:2]:
                halo = QColor(self._luz)
                halo.setAlpha(60)
                for tinta, a, b in ((halo, 7, 9), (QColor(self._luz), 3.6, 5)):
                    p.fillPath(_caminho([(x, y - b), (x + a, y), (x, y + b), (x - a, y)]), tinta)
            _texto(p, -110, -50, nome, 18, medio=True, largura=112)
            _texto(p, -110, -29, final, 13, "#c9cbd6")
            self._olho(p, 58, -22, 1.12, abertura)
            return
        faixa = self._escala_e_passo()[1]  # só a ponta direita aparece
        if faixa >= 50:
            _texto(p, 124, -48, nome, 14 if faixa > 80 else 12, "#d3d5de", True, faixa - 16, "direita")
        _texto(p, 124, -29, final.removeprefix("•••• "), 12, DETALHE, alinhar="direita")
        if faixa > 80:
            self._olho(p, 88, 2, 0.56, abertura)

    @staticmethod
    def _olho(p: QPainter, x: float, y: float, escala: float, abertura: float) -> None:
        p.save()
        p.translate(x, y)
        p.scale(escala, escala)
        desenhar_olho(p, abertura, QPointF(-2.5, 0))
        p.restore()


class LinhaFatura(QPushButton):
    """Uma das outras faturas: mês, situação e valor. Clicar mostra as compras dela."""

    def __init__(self, mes: str, situacao: str, cor: str, centavos: int, paga: bool, marcada: bool):
        super().__init__()
        self.setObjectName("LinhaFatura")
        self._mes, self._situacao, self._cor = mes, situacao, cor
        self._valor, self._paga = formatar_brl(centavos), paga
        self.setCheckable(True)
        self.setChecked(marcada)
        self.setFixedHeight(44)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(f"Fatura de {mes}, {situacao}, {self._valor}")
        self.setToolTip(f"Ver as compras de {mes.lower()}")

    def paintEvent(self, evento) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = QRectF(self.rect()).adjusted(0.5, 1.5, -0.5, -1.5)
        p.setPen(QPen(QColor(tema.LIMAO), 1) if self.hasFocus() else Qt.PenStyle.NoPen)
        fundo = "#343a31" if self.isChecked() else "#242732" if self.underMouse() else "#1c1e25"
        p.setBrush(QColor(fundo))
        p.drawRoundedRect(area, 9, 9)
        fim = self.width() - 10
        fim -= _texto(p, fim, 27, self._valor, 16, APOIO if self._paga else tema.TEXTO, True, alinhar="direita") + 12
        x = 10 + _texto(p, 10, 27, self._mes, 16, tema.LIMAO if self.isChecked() else tema.TEXTO, True, fim - 10) + 12
        _texto(p, x, 27, self._situacao, 14, self._cor, largura=fim - x)
        p.end()


def dia_e_mes(d) -> str:
    return f"{d.day} {MESES_CURTOS[d.month - 1]}"
