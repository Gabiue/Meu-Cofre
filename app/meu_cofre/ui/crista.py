"""Peças da aba Metas no tema Grandark. Os dados vêm da aba.

A `Crista` são os espinhos da lâmina, um por mês, com a altura do que havia guardado no fim dele: menta é o que já
entrou, limão é o que falta neste mês e o metal escuro é o plano. O último é a meta, e o olho dele abre com o progresso.
"""

from datetime import date
from pathlib import Path
from typing import NamedTuple

from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QPushButton, QToolTip, QWidget

from meu_cofre.lancamentos import formatar_brl, somar_meses
from meu_cofre.metas import Meta, Plano, ResumoMetas, meses_de_diferenca
from meu_cofre.ui import logos, tema
from meu_cofre.ui.ciclos import APOIO, FAIXA, LILAS, _cartao, _texto
from meu_cofre.ui.dialogo_meta import foto_arredondada, plural_meses, reais
from meu_cofre.ui.graficos import MESES, MESES_CURTOS
from meu_cofre.ui.lamina import DETALHE, _brilho, _caminho, _poligono, trecho
from meu_cofre.ui.nucleo import animar
from meu_cofre.ui.orbita import desenhar_olho

ESQUERDA, DIREITA = 34, 44  # folga para a ponta do dorso e para as placas do olho
LARGURA_DA_META = 74
VAGA_MINIMA = 38  # abaixo disso, um espinho passa a valer mais de um mês


def icone_da_meta(m: Meta) -> Path:
    return logos.interface("pig-money" if m.reserva else "target")


class Espinho(NamedTuple):
    mes: date
    altura: int  # centavos no fim do mês, pelo plano se ainda não chegou
    feito: int | None  # centavos já guardados; None = mês que ainda vem


def espinhos(pontos: list[tuple[date, int]], alvo: int, plano: Plano | None, maximo: int) -> tuple[list[Espinho], int]:
    """Os espinhos que cabem, sempre com o mês atual e o da meta, e quantos meses cada um vale.

    `pontos`: `metas.evolucao`, até o mês atual. Sem `plano` (meta encerrada), a crista termina no último ponto.
    """
    atual, agora = pontos[-1]
    a_frente = meses_de_diferenca(atual, plano.fim) if plano else 0
    antes = len(pontos) - 1
    passo = max(1, -(-(antes + a_frente + 1) // maximo))
    lista = [Espinho(*pontos[antes - i], pontos[antes - i][1]) for i in range(antes // passo * passo, 0, -passo)]
    lista.append(Espinho(atual, alvo if not a_frente else plano.base, agora))
    lista += [Espinho(somar_meses(atual, i), plano.previsto(i), None) for i in range(passo, a_frente, passo)]
    if a_frente:
        lista.append(Espinho(plano.fim, alvo, None))
    return lista, passo


def _contorno(x: float, base: float, larg: float, alt: float):
    """(contorno, face na sombra) de um cristal inclinado. A ponta marca o valor e as costas têm farpas."""
    inclina, ombro = min(26, alt * 0.14), min(alt * 0.42, 46)
    ponta = (x + larg * 0.62 + inclina, base - alt)
    costas, pe = (x + larg + inclina * 0.45, base - alt + ombro * 1.35), (x + larg, base)
    farpas = []
    n = int((alt - 40) // 52) if alt > 90 else 0
    for i in range(1, n + 1):
        k = i / (n + 1)
        fx, fy = costas[0] + (pe[0] - costas[0]) * k, costas[1] + (pe[1] - costas[1]) * k
        farpas += [(fx - 1, fy - 9), (fx + min(9, larg * 0.28), fy - 15), (fx, fy + 5)]
    direita = [costas, *farpas, pe]
    frente = [(x, base), (x + inclina * 0.55 - 1, base - alt + ombro), ponta]
    aresta = [(x + larg * 0.46, base), (x + larg * 0.5 + inclina * 0.4, base - alt + ombro * 1.7)]
    return [*frente, *direita], [ponta, *direita, *aresta]


def _degrade(topo: float, base: float, *cores: str) -> QLinearGradient:
    metal = QLinearGradient(0, topo, 0, base)
    for posicao, cor in zip((0, 0.38, 1), cores, strict=True):
        metal.setColorAt(posicao, QColor(cor))
    return metal


def _pintar_espinho(p: QPainter, x: float, base: float, larg: float, alt: float, feito: float) -> None:
    """`feito`: a altura já guardada; -1 = mês que ainda vem, só no metal."""
    contorno, sombra = _contorno(x, base, larg, alt)
    forma = _caminho(contorno)
    p.save()
    p.setClipPath(forma, Qt.ClipOperation.IntersectClip)
    area = QRectF(x - 40, base - alt, larg + 100, alt)
    if feito < 0:
        p.fillRect(area, _degrade(base - alt, base, "#4b5268", "#2b3040", "#161922"))
        linha = "#5d6479"
    else:
        linha = tema.LIMAO if feito < alt else "#a8ebce"
        if feito < alt:
            p.fillRect(area, _degrade(base - alt, base, tema.LIMAO, "#aeb651", "#4b5130"))
        p.fillRect(QRectF(area.x(), base - feito, area.width(), feito), _degrade(base - feito, base, tema.MENTA, "#4d8f7c", "#1c2f33"))
        if 0 < feito < alt:
            p.setPen(QPen(QColor(FAIXA), 3))
            p.drawLine(QPointF(area.left(), base - feito + 5), QPointF(area.right(), base - feito - 5))
    p.fillPath(_caminho(sombra), QColor(8, 11, 17, 105))
    p.restore()
    p.setPen(QPen(QColor(linha), 1.2))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(forma)


class Crista(QWidget):
    """O caminho até a meta. `anterior`: o guardado mostrado antes, se a meta é a mesma (só ele se move)."""

    def __init__(self, pontos: list[tuple[date, int]], alvo: int, plano: Plano | None, guardado: int, anterior: int | None = None):
        super().__init__()
        self._pontos = [(mes, max(0, c)) for mes, c in pontos[:-1]] + [(pontos[-1][0], guardado)]
        self._alvo, self._plano, self._guardado, self._anterior = alvo, plano, guardado, anterior
        self.espinhos, self.passo = espinhos(self._pontos, alvo, plano, 12)
        self._anim = QVariantAnimation(self, duration=520, startValue=0.0, endValue=1.0)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(lambda _v: self.update())
        self._anim.setCurrentTime(520)

    def showEvent(self, evento) -> None:
        super().showEvent(evento)
        if animar() and self._anterior != self._guardado and not evento.spontaneous():
            self._anim.stop()
            self._anim.start()

    def hideEvent(self, evento) -> None:
        self._anim.stop()
        self._anim.setCurrentTime(self._anim.duration())
        self._anterior = self._guardado  # voltar à aba não repete o movimento
        super().hideEvent(evento)

    def resizeEvent(self, evento) -> None:
        maximo = max(6, int((self.width() - ESQUERDA - DIREITA - LARGURA_DA_META) / VAGA_MINIMA))
        self.espinhos, self.passo = espinhos(self._pontos, self._alvo, self._plano, maximo)
        super().resizeEvent(evento)

    # --- Medidas ---------------------------------------------------------------------
    def _colunas(self) -> list[tuple[float, float]]:
        """(x, largura) de cada espinho; o da meta é mais largo e fica no fim."""
        n = len(self.espinhos)
        fim = self.width() - DIREITA - LARGURA_DA_META
        vaga = (fim - 14 - ESQUERDA) / max(1, n - 1)
        larg = min(46, vaga * 0.66)
        return [(ESQUERDA + vaga * i, larg) for i in range(n - 1)] + [(fim, LARGURA_DA_META)]

    @property
    def agora(self) -> int:
        """Índice do espinho do mês atual."""
        return next(i for i, e in enumerate(self.espinhos) if e.mes == self._pontos[-1][0])

    def texto_do_espinho(self, i: int) -> str:
        e = self.espinhos[i]
        mes = f"{MESES[e.mes.month - 1].capitalize()} de {e.mes.year}"
        if e.feito is None:
            return f"{mes}: {formatar_brl(e.altura)} {'para completar a meta' if e.altura >= self._alvo else 'pelo plano'}"
        texto = f"{mes}: {formatar_brl(e.feito)} guardados"
        if i == self.agora and self._plano and self._plano.falta_no_mes:
            texto += f", faltam {formatar_brl(self._plano.falta_no_mes)} neste mês"
        return texto

    def event(self, evento) -> bool:
        if evento.type() == QEvent.Type.ToolTip:
            distancias = [abs(x + larg / 2 - evento.pos().x()) for x, larg in self._colunas()]
            perto = distancias.index(min(distancias))
            QToolTip.showText(evento.globalPos(), self.texto_do_espinho(perto), self)
            return True
        return super().event(evento)

    # --- Desenho ---------------------------------------------------------------------
    def paintEvent(self, evento) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, base = self.width(), self.height() - 56
        util, colunas, agora = base - 48, self._colunas(), self.agora
        t = self._anim.currentValue()
        nova = self._anterior is None
        guardado = self._guardado if nova else self._anterior + (self._guardado - self._anterior) * t
        cresce = 0.35 + 0.65 * t if nova else 1

        def altura(centavos: float) -> float:
            return util * min(1, max(0, centavos / self._alvo)) * cresce

        meta_x = colunas[-1][0]
        p.setPen(QPen(QColor("#4a5064"), 1, Qt.PenStyle.DashLine))
        if len(colunas) > 1:
            p.drawLine(QPointF(ESQUERDA, base - util), QPointF(meta_x - 6, base - util))
        rotulo = f"Meta {formatar_brl(self._alvo)}" + (f" · um espinho a cada {plural_meses(self.passo)}" if self.passo > 1 else "")
        _texto(p, ESQUERDA, base - util - 9, rotulo, 13, DETALHE, largura=meta_x - ESQUERDA)

        for i, (e, (x, larg)) in enumerate(zip(self.espinhos, colunas, strict=True)):
            if e.feito is None:
                _pintar_espinho(p, x, base, larg, max(12, altura(e.altura)), -1)
                continue
            feito = guardado if i == agora else e.feito
            alt = altura(e.altura)
            if alt < 12:  # nada guardado ainda: só o toco
                _pintar_espinho(p, x, base, larg, 12, 12 if feito > 0 else -1)
            else:
                encerrada = self._plano is None and i == agora and feito < e.altura
                if encerrada:  # sem plano, o que ficou por juntar não é pendência deste mês
                    _pintar_espinho(p, x, base, larg, alt, -1)
                    p.save()
                    p.setClipRect(QRectF(x - 40, base - altura(feito), larg + 100, altura(feito)), Qt.ClipOperation.IntersectClip)
                    _pintar_espinho(p, x, base, larg, alt, alt)
                    p.restore()
                else:
                    _pintar_espinho(p, x, base, larg, alt, min(alt, altura(feito)))
        self._pintar_dorso(p, base, [x + larg / 2 for x, larg in colunas], agora)

        fracao = min(1, guardado / self._alvo)
        p.save()
        p.translate(w - DIREITA - LARGURA_DA_META / 2 + 8, base - util * 0.47)
        desenhar_olho(p, 0.42 + 0.58 * fracao if fracao > 0 else 0, QPointF(-3, 0))
        p.restore()
        if self._plano and self._plano.falta_no_mes:
            x, larg = colunas[agora]
            self._pintar_aporte(p, x + larg * 0.62, base - altura(self.espinhos[agora].altura))
        self._pintar_meses(p, base + 34, [x + larg / 2 for x, larg in colunas], agora)
        p.end()

    def _pintar_dorso(self, p: QPainter, base: float, centros: list[float], agora: int) -> None:
        """A lâmina sob os espinhos, com a fenda acesa até o mês atual."""
        x, fim = ESQUERDA, self.width() - DIREITA
        dorso = [(x - 26, base + 6), (x - 10, base - 7)]
        for dente in range(x, fim - 34, 34):
            dorso += [(dente + 26, base - 3), (dente + 34, base - 9)]
        dorso += [(fim + 12, base - 2), (fim + 2, base + 14), (x - 12, base + 14)]
        p.setBrush(QColor("#12151d"))
        p.setPen(QPen(QColor("#3a4052"), 1.2))
        p.drawPath(_caminho(dorso))
        fenda = [(x - 8, base + 4)]
        for c in centros:
            fenda += [(c - 5, base + 1), (c + 3, base + 8)]
        fenda.append((fim, base + 4))
        p.setPen(QPen(QColor("#4a5064"), 1.3))
        p.drawPolyline(_poligono(fenda))
        _brilho(p, trecho(fenda, min(1, (centros[agora] - x + 8) / (fim - x + 8))), tema.MENTA, 2)

    def _pintar_aporte(self, p: QPainter, centro: float, topo: float) -> None:
        """A etiqueta com o que falta guardar neste mês."""
        texto = f"+ {reais(self._plano.falta_no_mes)}"
        fonte = p.font()
        fonte.setPixelSize(13)
        fonte.setWeight(fonte.Weight.Medium)
        p.setFont(fonte)
        larg = p.fontMetrics().horizontalAdvance(texto) + 18
        x = min(max(2, centro - larg / 2), self.width() - larg - 8)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(tema.LIMAO))
        p.drawRoundedRect(QRectF(x, max(2, topo - 36), larg, 24), 9, 9)
        _texto(p, x + 9, max(2, topo - 36) + 17, texto, 13, tema.BOTAO_TEXTO, True)

    def _pintar_meses(self, p: QPainter, y: float, centros: list[float], agora: int) -> None:
        """Os meses, pulando de tantos em tantos para não encostar um no outro."""
        com_ano = meses_de_diferenca(self.espinhos[0].mes, self.espinhos[-1].mes) > 11
        ultimo, vaga = len(centros) - 1, centros[1] - centros[0] if len(centros) > 2 else self.width()
        largura = 48 if com_ano else 26
        salto = max(1, -(-(largura + 10) // int(max(1, vaga))))
        for i, (e, c) in enumerate(zip(self.espinhos, centros, strict=True)):
            if i != ultimo and ((i - agora) % salto or centros[ultimo] - c < largura + 8):
                continue
            nome = MESES_CURTOS[e.mes.month - 1] + (f"/{e.mes.year % 100:02}" if com_ano else "")
            _texto(p, c, y, nome, 13, tema.LIMAO if i == agora else DETALHE, i == agora, alinhar="centro")


class LinhaMeta(QPushButton):
    """Uma meta da lista: foto ou ícone, nome, dez lascas de progresso, quanto falta e quando. Clicar escolhe a meta."""

    def __init__(self, m: Meta, valor: str, detalhe: str, selecionada: bool, foto: Path | None = None):
        super().__init__()
        self.id_meta = m.id
        self.valor, self.detalhe = valor, detalhe
        self._nome, self._progresso, self._apagada = m.nome, m.progresso, m.estado != "ativa"
        self.setCheckable(True)
        self.setChecked(selecionada)
        self.setFixedHeight(66)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(m.descricao or m.nome)
        self.setAccessibleName(f"{m.nome}, {int(m.progresso * 100)}%, {'' if self._apagada or m.restante == 0 else 'faltam '}{valor}, {detalhe}")
        self._simbolo = (
            foto_arredondada(QPixmap(str(foto)), 32, 9) if foto
            else logos.pixmap_de_contorno(icone_da_meta(m), tema.LIMAO if selecionada else LILAS, 18)
        )
        self._com_foto = foto is not None

    def nextCheckState(self) -> None:
        """A escolhida continua marcada: quem muda a seleção é a aba."""

    def paintEvent(self, evento) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, marcada = self.width(), self.isChecked()
        p.setPen(QPen(QColor(tema.LIMAO), 1) if self.hasFocus() else Qt.PenStyle.NoPen)
        p.setBrush(QColor("#2a2f2c" if marcada else "#242732" if self.underMouse() else "#1c1e25"))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)
        if self._com_foto:
            p.drawPixmap(12, 17, self._simbolo)
        else:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#2d303d"))
            p.drawRoundedRect(QRectF(12, 17, 32, 32), 9, 9)
            p.drawPixmap(19, 24, self._simbolo)
        fim, x = w - 12, 58
        usado = _texto(p, fim, 28, self.valor, 16, tema.MENTA if self._progresso >= 1 else tema.TEXTO, True, alinhar="direita")
        _texto(p, x, 28, self._nome, 16, tema.LIMAO if marcada else APOIO if self._apagada else tema.TEXTO, True, fim - usado - 16 - x)
        usado = _texto(p, fim, 51, self.detalhe, 13, DETALHE, alinhar="direita")
        lasca = (min(fim - usado - 20, w - 172) - x) / 10
        cheia = QColor(DETALHE if self._apagada else tema.MENTA)
        for k in range(10):
            lx = x + k * lasca
            corte = _caminho([(lx + 4, 42), (lx + lasca, 42), (lx + lasca - 4, 50), (lx, 50)])
            p.fillPath(corte, QColor("#373b4a"))
            parte = min(1, self._progresso * 10 - k)
            if parte > 0:
                p.save()
                p.setClipRect(QRectF(lx, 40, lasca * parte, 12), Qt.ClipOperation.IntersectClip)
                p.fillPath(corte, cheia)
                p.restore()
        p.end()


class SobraMetas(QWidget):
    """A sobra média do mês, dividida entre o que as metas pedem e o que fica livre."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(178)
        self._resumo: ResumoMetas | None = None
        self.linhas = ("", "")

    def definir(self, r: ResumoMetas) -> None:
        self._resumo = r
        falta = r.comprometido - r.sobra
        nas_metas = f"{reais(r.comprometido)} nas metas"
        if r.meses_usados == 0:
            self.linhas = ("Aparece depois do primeiro mês completo", "")
        elif falta > 0:
            self.linhas = (nas_metas, f"faltam {reais(falta)}")
        else:
            self.linhas = (nas_metas, f"{reais(r.livre)} livres")
        self.valor = formatar_brl(r.sobra) if r.meses_usados else "—"
        self.setAccessibleName(". ".join(t for t in ("Sobra por mês", self.valor, *self.linhas) if t))
        self.setToolTip("O que costuma sobrar no mês, quanto as metas pedem e o que fica livre para novas metas")
        self.update()

    def paintEvent(self, evento) -> None:
        r, w = self._resumo, self.width()
        if r is None:
            return
        p = _cartao(self, "Sobra por mês", "coins", f"Média de {plural_meses(r.meses_usados)}" if r.meses_usados else "")
        _texto(p, 26, 92, self.valor, 26, medio=True, largura=w - 52)
        fracao = min(1, r.comprometido / r.sobra) if r.sobra > 0 else 0
        x, fim = 26, w - 26
        corte = x + (fim - x) * fracao
        partes = [(x, fim, "#373b4a")] if r.sobra <= 0 else [(x, corte, LILAS), (corte + 4, fim, tema.MENTA)]
        for a, b, cor in partes:
            if b - a > 8:
                inicio, final = 0 if a == x else 3, 0 if b == fim else 3
                p.fillPath(_caminho([(a + inicio, 110), (b + final, 110), (b - final, 120), (a - inicio, 120)]), QColor(cor))
        usado = _texto(p, x, 148, self.linhas[0], 14, LILAS if r.meses_usados else APOIO, largura=w - 52)
        cor = tema.VERMELHO if r.comprometido > r.sobra else tema.MENTA
        _texto(p, fim, 148, self.linhas[1], 14, cor, largura=fim - x - usado - 12, alinhar="direita")
        p.end()
