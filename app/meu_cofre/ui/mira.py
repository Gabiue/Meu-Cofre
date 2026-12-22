"""Peças da aba Investimentos no tema Grandark. Os dados vêm da aba.

A `Mira` é o olho no centro: cada um dos 100 traços do anel é 1% do patrimônio, na cor do tipo. Em volta, seis widgets
resumem um assunto cada. O escolhido acende, o olho olha para ele e o `CartaoDetalhe` abre o assunto.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from math import cos, hypot, pi, sin
from random import Random

from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QPushButton, QToolTip, QWidget

from meu_cofre.investimentos import MesInvestido, ProgressoAporte
from meu_cofre.lancamentos import formatar_brl
from meu_cofre.ui import logos, tema
from meu_cofre.ui.cartao_acao import brl_com_sinal
from meu_cofre.ui.ciclos import APOIO, FAIXA, LILAS, _cartao, _texto
from meu_cofre.ui.dialogo_meta import reais
from meu_cofre.ui.graficos import MESES, MESES_CURTOS, brl_curto, nome_do_mes, ticks_bonitos
from meu_cofre.ui.lamina import DETALHE, _caminho, _poligono
from meu_cofre.ui.nucleo import animar
from meu_cofre.ui.orbita import desenhar_olho

PATRIMONIO, TIPOS, APORTE, RENDIMENTO, PROVENTOS, PREVISAO = range(6)
ASSUNTOS = (  # título, ícone
    ("Patrimônio por mês", "chart-line"), ("Tipos de investimento", "tag"), ("Aporte do mês", "coins"),
    ("Rendimento", "trending-up"), ("Proventos", "gift"), ("Previsão", "target"),
)
CORES_DOS_TIPOS = {"renda_fixa": tema.MENTA, "acao": LILAS, "tesouro": tema.LIMAO, "fii": "#8f9fcf"}
TRILHO, FIO = "#373b4a", "#8b90a8"
ALTURA, ALTURA_ESTREITA, ALTURA_DETALHE = 418, 698, 452
BARRAS = 6  # meses nos gráficos de barras
MAIORES = 6  # investimentos no cartão Rendimento


@dataclass(frozen=True)
class DadosCarteira:
    hoje: date
    total: int
    tipos: list[tuple[str, str, int]]  # tipo, nome, centavos, na ordem da lista
    meses: list[MesInvestido]
    progresso: ProgressoAporte
    rende: int  # renda fixa e Tesouro no ano
    pct_cdi: float | None
    ganhos: list[tuple[str, int]]  # investimento, resultado desde o começo; o maior primeiro
    recebidos: int  # proventos no ano
    proventos: list[tuple[date, int]]
    estimados: list[tuple[date, int]]  # os próximos 12 meses
    previsao: dict
    nota: str
    dica: str
    alerta: bool  # a nota fala de um dado que falta

    @property
    def fatias(self) -> list[tuple[str, str, int]]:
        return [t for t in self.tipos if t[2] > 0]


def _pct(parte: float, total: float) -> str:
    """Uma parte pequena não some no arredondamento, nem a grande vira o todo."""
    x = 100 * parte / total
    return "<1%" if 0 < x < 0.5 else ">99%" if 99.5 <= x < 100 else f"{x:.0f}%"


def _cdi(d: DadosCarteira) -> str:
    return f"{d.pct_cdi:.0f}% do CDI" if d.pct_cdi is not None else ""


def variacao(d: DadosCarteira) -> int:
    return d.total - d.meses[-2].patrimonio


def resumos(d: DadosCarteira) -> list[tuple[str, str]]:
    """(valor, apoio) de cada widget, na ordem de `ASSUNTOS`."""
    p, n = d.progresso, len(d.fatias)
    maior = max(d.fatias, key=lambda t: t[2], default=None)
    return [
        (brl_com_sinal(variacao(d)), f"em {MESES[d.hoje.month - 1]}"),
        (f"{n} {'tipo' if n == 1 else 'tipos'}", f"{maior[1]} é {_pct(maior[2], sum(t[2] for t in d.fatias))}" if maior else "nada aplicado ainda"),
        (formatar_brl(p.aportado), f"de {reais(p.meta)}" if p.meta else "sem meta definida"),
        (brl_com_sinal(d.rende), f"{_cdi(d)} no ano" if d.pct_cdi is not None else "renda fixa no ano"),
        (formatar_brl(d.recebidos), f"recebidos em {d.hoje.year}"),
        (formatar_brl(d.previsao["total"]), "em 31 de dezembro"),
    ]


# --- Traços compartilhados ---------------------------------------------------------------------------


def _lasca(x: float, y: float, larg: float, alto: float) -> QPainterPath:
    c = min(3, larg / 2)
    return _caminho([(x + c, y), (x + larg, y), (x + larg - c, y + alto), (x, y + alto)])


def _barra(p: QPainter, x: float, y: float, larg: float, alto: float, parte: float, cor: str) -> None:
    p.fillPath(_lasca(x, y, larg, alto), QColor(TRILHO))
    if parte > 0:
        p.fillPath(_lasca(x, y, max(8, larg * min(1, parte)), alto), QColor(cor))


def _linha(p: QPainter, pontos, cor: str, larg: float) -> None:
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(cor), larg, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.drawPolyline(_poligono(pontos))


def _ponto(p: QPainter, x: float, y: float, raio: float, cor: str) -> None:
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(cor))
    p.drawEllipse(QPointF(x, y), raio, raio)


def _conta(d: DadosCarteira) -> list[tuple[str, str, int, str]]:
    """As parcelas da previsão de 31/12: (nome, apoio, centavos, cor)."""
    v = d.previsao
    rendimento = v["rendimento_projetado"] + v["rendimento_dos_aportes"]
    linhas = [("Patrimônio hoje", "", v["patrimonio_hoje"], tema.MENTA)]
    if v["meta"] is not None:
        linhas.append(("Aportes planejados", "pela meta do mês", v["aportes_planejados"], tema.LIMAO))
    linhas.append(("Rendimento", "com as taxas de hoje", rendimento, LILAS))
    if v["proventos_projetados"]:
        linhas.append(("Proventos", "pelo histórico", v["proventos_projetados"], "#8f9fcf"))
    return linhas


# --- O olho e os widgets --------------------------------------------------------------------------------


class WidgetResumo(QPushButton):
    """Um assunto da carteira: título, valor, apoio e um gráfico pequeno. Clicar abre o assunto no cartão de baixo."""

    def __init__(self, assunto: int, pai: QWidget):
        super().__init__(pai)
        self.assunto = assunto
        self.valor = self.apoio = ""
        self._dados: DadosCarteira | None = None
        self.setCheckable(True)
        self.setAutoExclusive(True)  # as setas do teclado passam de um para outro
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def definir(self, d: DadosCarteira, valor: str, apoio: str) -> None:
        self._dados, self.valor, self.apoio = d, valor, apoio
        self.setAccessibleName(f"{ASSUNTOS[self.assunto][0]}: {valor}, {apoio}")
        self.setToolTip(f"{valor} {apoio}")
        self.update()

    def paintEvent(self, evento) -> None:
        if self._dados is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h, c = self.width() - 1.6, self.height() - 1.6, 14
        marcado, foco = self.isChecked(), self.hasFocus()
        p.translate(0.8, 0.8)
        forma = _caminho([(c, 0), (w, 0), (w, h - c), (w - c, h), (0, h), (0, c)])
        p.fillPath(forma, QColor("#343a31" if marcado else "#2b2f3d" if self.underMouse() else "#1c1e25"))
        borda = tema.LIMAO if marcado else tema.MENTA if foco else "#5b6076" if self.underMouse() else "#383c4b"
        p.setPen(QPen(QColor(borda), 1.6 if marcado or foco else 1))
        p.drawPath(forma)
        if marcado and foco:  # o contorno já é limão: o foco vira um segundo traço
            p.setPen(QPen(QColor(tema.MENTA), 1))
            p.drawPath(_caminho([(c + 2, 5), (w - 5, 5), (w - 5, h - c - 2), (w - c - 2, h - 5), (5, h - 5), (5, c + 2)]))
        titulo, icone = ASSUNTOS[self.assunto]
        p.drawPixmap(16, 16, logos.pixmap_de_contorno(logos.interface(icone), tema.LIMAO if marcado else LILAS, 19))
        _texto(p, 44, 31, titulo, 14, tema.LIMAO if marcado else APOIO, True, w - 54)
        usado = _texto(p, 18, 65, self.valor, 19 if w < 300 else 21, medio=True, largura=w - 36)
        usado = max(usado, _texto(p, 18, 88, self.apoio, 13, DETALHE, largura=w - 36))
        largura = 66 if w < 300 else 92
        if 18 + usado + 12 <= w - largura - 18:  # valor comprido: o número vale mais que o desenho
            self._mini(p, w - largura - 18, 46, largura, 38, tema.LIMAO if marcado else tema.MENTA)
        p.end()

    def _mini(self, p: QPainter, x: float, y: float, w: float, h: float, cor: str) -> None:
        d = self._dados
        if self.assunto in (PATRIMONIO, PREVISAO):
            futuro = self.assunto == PREVISAO
            valores = [m.patrimonio for m in d.meses[-4 if futuro else 0:]] + ([d.previsao["total"]] if futuro else [])
            maior = max(valores)
            if maior <= 0:
                return
            pontos = [(x + w * k / (len(valores) - 1), y + h - h * max(0, v) / maior) for k, v in enumerate(valores)]
            _linha(p, pontos[:-1] if futuro else pontos, cor, 2)
            if futuro:
                p.setPen(QPen(QColor(cor), 2, Qt.PenStyle.DotLine))
                p.drawLine(QPointF(*pontos[-2]), QPointF(*pontos[-1]))
            _ponto(p, *pontos[-1], 3.5, cor)
        elif self.assunto == TIPOS:
            total = sum(t[2] for t in d.fatias)
            for tipo, _nome, centavos in d.fatias:
                larg = w * centavos / total
                p.fillPath(_lasca(x, y + h - 12, max(2, larg - 2), 10), QColor(CORES_DOS_TIPOS[tipo]))
                x += larg
        elif self.assunto == APORTE:
            if d.progresso.meta:
                _barra(p, x, y + h - 12, w, 10, d.progresso.aportado / d.progresso.meta, cor)
        else:
            rende = self.assunto == RENDIMENTO
            valores = [v for _n, v in d.ganhos[:MAIORES]] if rende else [v for _m, v in d.proventos]
            maior = max(map(abs, valores), default=0)
            if not maior:
                return
            negativo = min(valores) < 0
            base, util = (y + h / 2, h / 2) if negativo else (y + h, h)
            passo = w / len(valores)
            for k, v in enumerate(valores):
                alto = max(2, util * abs(v) / maior)
                p.fillRect(QRectF(x + k * passo, base - (alto if v >= 0 else 0), max(2, passo - 4), alto), QColor(cor if v >= 0 else tema.VERMELHO))


class Mira(QWidget):
    """O patrimônio com o olho no centro e os seis widgets em volta."""

    escolhido = Signal(int)

    def __init__(self):
        super().__init__()
        self._dados: DadosCarteira | None = None
        self._estreita = False
        self.assunto = PATRIMONIO
        self.widgets = [WidgetResumo(i, self) for i in range(6)]
        self.widgets[self.assunto].setChecked(True)
        for w in self.widgets:
            w.toggled.connect(lambda marcado, i=w.assunto: self._escolher(i) if marcado else None)
        self._olhar = QVariantAnimation(self, duration=260, startValue=QPointF(), endValue=QPointF())
        self._olhar.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._olhar.valueChanged.connect(lambda _v: self.update())
        sorte = Random(413)
        self._estrelas = [(sorte.uniform(0, 2 * pi), sorte.uniform(1.15, 2.5), sorte.uniform(0.4, 1.1)) for _ in range(46)]
        self.setFixedHeight(ALTURA)

    def definir(self, d: DadosCarteira) -> None:
        self._dados = d
        for w, (valor, apoio) in zip(self.widgets, resumos(d), strict=True):
            w.definir(d, valor, apoio)
        partes = ", ".join(f"{nome} {_pct(c, sum(t[2] for t in d.fatias))}" for _t, nome, c in d.fatias)
        self.setAccessibleName(f"Patrimônio hoje: {formatar_brl(d.total)}. {partes}")
        self.update()

    def dispor(self, estreita: bool) -> None:
        self._estreita = estreita
        self.setFixedHeight(ALTURA_ESTREITA if estreita else ALTURA)
        self._posicionar()

    def _escolher(self, assunto: int) -> None:
        self.assunto = assunto
        self._mirar(animar() and self.isVisible())
        self.escolhido.emit(assunto)

    # --- Medidas ---------------------------------------------------------------------
    @property
    def raio(self) -> int:
        return 92 if self._estreita else 122

    @property
    def centro(self) -> QPointF:
        return QPointF(self.width() / 2, 118 if self._estreita else 158)

    def _posicionar(self) -> None:
        w = self.width()
        if self._estreita:
            larg = (w - 48 - 12) // 2
            for i, widget in enumerate(self.widgets):
                widget.setGeometry(24 + (i % 2) * (larg + 12), 330 + (i // 2) * 116, larg, 104)
        else:
            larg = int(min(340, (w - 58 - 2 * self.raio - 160) / 2))
            for i, widget in enumerate(self.widgets):
                widget.setGeometry(26 if i < 3 else w - 26 - larg, 26 + (i % 3) * 124, larg, 112)
        self._mirar(False)

    def _mirar(self, suave: bool) -> None:
        delta = QRectF(self.widgets[self.assunto].geometry()).center() - self.centro
        destino = QPointF(4.2 * delta.x(), 4 * delta.y()) / max(100, hypot(delta.x(), delta.y()))
        self._olhar.stop()
        self._olhar.setStartValue(self._olhar.currentValue() if suave else destino)
        self._olhar.setEndValue(destino)
        if suave:
            self._olhar.start()
        else:
            self._olhar.setCurrentTime(self._olhar.duration())
        self.update()

    def resizeEvent(self, evento) -> None:
        super().resizeEvent(evento)
        self._posicionar()

    def hideEvent(self, evento) -> None:
        self._olhar.stop()
        self._olhar.setCurrentTime(self._olhar.duration())
        super().hideEvent(evento)

    def event(self, evento) -> bool:
        if evento.type() == QEvent.Type.ToolTip and self._dados is not None:
            d, delta = self._dados, QPointF(evento.pos()) - self.centro
            if hypot(delta.x(), delta.y()) <= self.raio:
                total = sum(t[2] for t in d.fatias)
                texto = "\n".join(f"{nome}: {_pct(c, total)}, {formatar_brl(c)}" for _t, nome, c in d.fatias)
            else:
                texto = d.dica
            QToolTip.showText(evento.globalPos(), texto, self)
            return True
        return super().event(evento)

    # --- Desenho ---------------------------------------------------------------------
    def paintEvent(self, evento) -> None:
        d = self._dados
        if d is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        faixa = QPainterPath()
        faixa.addRoundedRect(QRectF(self.rect()), 19, 19)
        p.setClipPath(faixa)
        p.fillPath(faixa, QColor(FAIXA))
        self._pintar_ceu(p)
        if not self._estreita:
            for w in sorted(self.widgets, key=lambda w: w.isChecked()):  # o fio aceso por cima
                self._pintar_fio(p, w)
        self._pintar_olho(p, d)
        cx, base = self.centro.x(), self.centro.y() + self.raio
        livre = self.width() - 48 if self._estreita else self.widgets[3].x() - self.widgets[0].geometry().right() - 90
        _texto(p, cx, base + 34, "Patrimônio hoje", 16, "#daebe3", True, alinhar="centro")
        valor = formatar_brl(d.total)
        _texto(p, cx, base + 78, valor, 40 if len(valor) < 15 else 32, medio=True, largura=livre + 60, alinhar="centro")
        _texto(p, cx, base + 103 if self._estreita else base + 108, d.nota, 13, tema.LIMAO if d.alerta else DETALHE, largura=livre, alinhar="centro")
        p.end()

    def _pintar_ceu(self, p: QPainter) -> None:
        c, r = self.centro, self.raio
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor("#17c5bef9"), 1))
        for vezes in (1.28, 1.62, 2.0, 2.42):
            p.drawEllipse(c, r * vezes, r * vezes)
        for angulo, longe, tamanho in self._estrelas:
            dx = longe * r * cos(angulo)
            if sin(angulo) < 0.45 or abs(dx) > 170:  # nada atrás do número
                _ponto(p, c.x() + dx, c.y() + longe * r * sin(angulo), tamanho, "#a0e8fff0")

    def _pintar_fio(self, p: QPainter, w: WidgetResumo) -> None:
        lado = -1 if w.assunto < 3 else 1
        ponta = QPointF(w.x() + w.width() if lado < 0 else w.x(), w.y() + w.height() / 2)
        angulo = (w.assunto % 3 - 1) * 0.62
        sai = self.centro + QPointF(lado * cos(angulo), sin(angulo)) * self.raio * 1.03
        if abs(sai.y() - ponta.y()) < 8:
            sai.setY(ponta.y())
        pontos = [(sai.x(), sai.y()), (ponta.x() - lado * 34, ponta.y()), (ponta.x(), ponta.y())]
        aceso = w.isChecked()
        if aceso:
            _linha(p, pontos, "#28" + tema.LIMAO[1:], 6)
        _linha(p, pontos, tema.LIMAO if aceso else "#82" + FIO[1:], 1.8 if aceso else 1.1)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(tema.LIMAO if aceso else FIO))
        x, y = ponta.x(), ponta.y()
        p.drawPolygon(_poligono([(x - 5, y), (x, y - 5), (x + 5, y), (x, y + 5)]))

    def _pintar_olho(self, p: QPainter, d: DadosCarteira) -> None:
        r, total = self.raio, sum(t[2] for t in d.fatias)
        p.save()
        p.translate(self.centro)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#1c1e2b"))
        p.drawEllipse(QPointF(), r, r)
        fins, soma = [], 0
        for tipo, _nome, centavos in d.fatias:
            soma += centavos
            fins.append((100 * soma / total, CORES_DOS_TIPOS[tipo]))
        for k in range(100):
            angulo = 2 * pi * (k + 0.5) / 100 - pi / 2
            direcao = QPointF(cos(angulo), sin(angulo))
            cor = next((cor for fim, cor in fins if k + 0.5 <= fim), fins[-1][1] if fins else "#484b5b")
            p.setPen(QPen(QColor(cor), r * 0.028, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(direcao * r * 0.78, direcao * r * 0.91)
        p.scale(r / 78, r / 78)
        desenhar_olho(p, 1 if total else 0, self._olhar.currentValue())
        p.restore()


# --- O cartão que troca --------------------------------------------------------------------------------------


class CartaoDetalhe(QWidget):
    """O assunto escolhido na `Mira`. `meta_pedida`: o botão da meta de aporte."""

    meta_pedida = Signal()

    def __init__(self):
        super().__init__()
        self._dados: DadosCarteira | None = None
        self.assunto = PATRIMONIO
        self._dicas: list[tuple[QRectF, str]] = []
        self.setFixedHeight(ALTURA_DETALHE)
        self.botao_meta = QPushButton("Alterar meta", self)
        self.botao_meta.setObjectName("BotaoLink")
        self.botao_meta.setCursor(Qt.CursorShape.PointingHandCursor)
        self.botao_meta.setToolTip("Quanto você quer aportar por mês: ela guia o progresso do mês e a previsão de 31/12")
        self.botao_meta.clicked.connect(self.meta_pedida)
        self.botao_meta.hide()

    def definir(self, d: DadosCarteira) -> None:
        self._dados = d
        self.botao_meta.setText("Alterar meta" if d.progresso.meta else "Definir meta")
        self.mostrar(self.assunto)

    def mostrar(self, assunto: int) -> None:
        self.assunto = assunto
        if self._dados is None:
            return
        self.botao_meta.setVisible(assunto in (APORTE, PREVISAO))
        self._posicionar_botao()
        valor, apoio, _cor = self.cabecalho()
        self.setAccessibleName(f"{ASSUNTOS[assunto][0]}: {valor}, {apoio}")
        self.setAccessibleDescription(". ".join(self.descricao()))
        self.update()

    def _posicionar_botao(self) -> None:
        self.botao_meta.adjustSize()
        self.botao_meta.move(self.width() - 18 - self.botao_meta.width(), 24)

    def resizeEvent(self, evento) -> None:
        super().resizeEvent(evento)
        self._posicionar_botao()

    # --- Textos ------------------------------------------------------------------------
    def cabecalho(self) -> tuple[str, str, str | None]:
        """(valor, apoio, cor do valor)."""
        d = self._dados

        def tom(centavos: int) -> str | None:
            return tema.MENTA if centavos > 0 else tema.VERMELHO if centavos < 0 else None

        if self.assunto == PATRIMONIO:
            antes, agora = d.meses[-2].mes, d.meses[-1].mes
            return brl_com_sinal(variacao(d)), f"de {MESES[antes.month - 1]} para {MESES[agora.month - 1]}", tom(variacao(d))
        if self.assunto == TIPOS:
            return formatar_brl(sum(t[2] for t in d.fatias)), f"em {resumos(d)[TIPOS][0]}", None
        if self.assunto == APORTE:
            prog = d.progresso
            situacao = {
                "sem_meta": "sem meta definida", "faltando": f"faltam {reais(prog.falta)} para a meta",
                "batida": "meta batida", "passou": f"passou {reais(prog.aportado - (prog.meta or 0))} da meta",
            }[prog.situacao]
            return formatar_brl(prog.aportado), situacao, None
        if self.assunto == RENDIMENTO:
            return brl_com_sinal(d.rende), f"renda fixa e Tesouro em {d.hoje.year}" + (f", {_cdi(d)}" if _cdi(d) else ""), tom(d.rende)
        if self.assunto == PROVENTOS:
            futuro = sum(v for _m, v in d.estimados)
            return formatar_brl(d.recebidos), f"em {d.hoje.year}" + (f", cerca de {reais(futuro)} nos próximos 12 meses" if futuro else ""), None
        meta = d.previsao["meta"]
        return formatar_brl(d.previsao["total"]), "em 31/12, cumprindo a meta de aporte" if meta is not None else "em 31/12, sem contar novos aportes", None

    def descricao(self) -> list[str]:
        """Os números do cartão em texto, para o leitor de tela."""
        d = self._dados
        if self.assunto == PATRIMONIO:
            return [f"{nome_do_mes(m.mes.year, m.mes.month)}: {formatar_brl(m.patrimonio)}" for m in d.meses]
        if self.assunto == TIPOS:
            return [f"{nome}: {formatar_brl(c)}" for _t, nome, c in d.fatias]
        if self.assunto == APORTE:
            return [f"{nome_do_mes(m.mes.year, m.mes.month)}: {brl_com_sinal(m.aportes)}" for m in d.meses[-BARRAS:]]
        if self.assunto == RENDIMENTO:
            return [f"{nome}: {brl_com_sinal(v)}" for nome, v in d.ganhos]
        if self.assunto == PROVENTOS:
            return [f"{nome_do_mes(m.year, m.month)}: {formatar_brl(v)}" for m, v in d.proventos]
        return [f"{nome}: {formatar_brl(v)}" for nome, _a, v, _c in _conta(d)]

    def event(self, evento) -> bool:
        if evento.type() == QEvent.Type.ToolTip:
            texto = next((t for area, t in self._dicas if area.contains(QPointF(evento.pos()))), "")
            QToolTip.showText(evento.globalPos(), texto, self)
            return True
        return super().event(evento)

    # --- Desenho ---------------------------------------------------------------------
    def paintEvent(self, evento) -> None:
        d = self._dados
        if d is None:
            return
        self._dicas = []
        titulo, icone = ASSUNTOS[self.assunto]
        p = _cartao(self, titulo, icone, "")
        w = self.width() - 52
        valor, apoio, cor = self.cabecalho()
        usado = _texto(p, 26, 90, valor, 26, cor, True, w)
        _texto(p, 26 + usado + 14, 90, apoio, 14, APOIO, largura=w - usado - 14)
        desenho: Callable = (self._patrimonio, self._tipos, self._aportes, self._ganhos, self._proventos, self._previsao)[self.assunto]
        desenho(p, d, 26, w)
        p.end()

    def _nada(self, p: QPainter, texto: str) -> None:
        _texto(p, self.width() / 2, 260, texto, 15, APOIO, largura=self.width() - 52, alinhar="centro")

    def _eixo(self, p: QPainter, x: float, w: float, topo: float, alto: float, valores: list[int]) -> Callable[[float], float]:
        """As linhas de valor; devolve a função que leva centavos à altura na tela."""
        marcas = ticks_bonitos(min(0, *valores), max(0, *valores), 3)
        menor, maior = marcas[0], marcas[-1]

        def altura(v: float) -> float:
            return topo + alto * (maior - v) / (maior - menor)

        for m in marcas:
            p.setPen(QPen(QColor("#5b6076" if not m and menor < 0 else "#30323c"), 1))
            p.drawLine(QPointF(x + 60, altura(m)), QPointF(x + w, altura(m)))
            _texto(p, x + 52, altura(m) + 4, brl_curto(m).replace("R$ ", "") if m else "0", 13, DETALHE, alinhar="direita")
        return altura

    def _patrimonio(self, p: QPainter, d: DadosCarteira, x: float, w: float) -> None:
        if not any(m.patrimonio for m in d.meses):
            return self._nada(p, "Seu patrimônio aparece aqui depois do primeiro aporte")
        topo, alto, n = 128, 260, len(d.meses)
        altura = self._eixo(p, x, w, topo, alto, [m.patrimonio for m in d.meses])
        passo = (w - 104) / (n - 1)
        pontos = [(x + 82 + passo * k, altura(m.patrimonio)) for k, m in enumerate(d.meses)]
        luz = QLinearGradient(0, topo, 0, topo + alto)
        luz.setColorAt(0, QColor(147, 216, 188, 80))
        luz.setColorAt(1, QColor(147, 216, 188, 4))
        p.fillPath(_caminho([*pontos, (pontos[-1][0], altura(0)), (pontos[0][0], altura(0))]), luz)
        _linha(p, pontos, tema.MENTA, 2.4)
        salto = -(-34 // int(max(1, passo)))
        for k, (m, (px, py)) in enumerate(zip(d.meses, pontos, strict=True)):
            agora = k == n - 1
            _ponto(p, px, py, 5 if agora else 3.5, tema.LIMAO if agora else tema.MENTA)
            if (n - 1 - k) % salto == 0:
                _texto(p, px, topo + alto + 24, MESES_CURTOS[m.mes.month - 1], 13, tema.LIMAO if agora else DETALHE, alinhar="centro")
            self._dicas.append((QRectF(px - passo / 2, topo, passo, alto + 30), f"{nome_do_mes(m.mes.year, m.mes.month)}: {formatar_brl(m.patrimonio)}"))

    def _barras(self, p: QPainter, x: float, w: float, itens: list[tuple[date, int, bool]], agora: date, meta: int | None = None) -> None:
        """`itens`: (mês, centavos, previsto). O previsto é só contorno."""
        topo, alto = 146, 242
        altura = self._eixo(p, x, w, topo, alto, [v for _m, v, _f in itens] + [meta or 0])
        passo, zero = (w - 64) / len(itens), altura(0)
        larg = min(64, passo * 0.56)
        for k, (mes, v, previsto) in enumerate(itens):
            centro, y, atual = x + 64 + passo * (k + 0.5), altura(v), mes == agora and not previsto
            a, cor = centro - larg / 2, tema.VERMELHO if v < 0 else tema.LIMAO if atual else tema.MENTA
            if v:
                c = min(12, abs(y - zero), larg / 2) * (1 if v > 0 else -1)
                forma = _caminho([(a, zero), (a, y + c), (a + abs(c), y), (a + larg, y), (a + larg, zero)])
                if previsto:
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.setPen(QPen(QColor(cor), 1.2, Qt.PenStyle.DashLine))
                    p.drawPath(forma)
                else:
                    luz, fraca = QLinearGradient(0, y, 0, zero), QColor(cor)
                    fraca.setAlpha(110)
                    luz.setColorAt(0, QColor(cor))
                    luz.setColorAt(1, fraca)
                    p.fillPath(forma, luz)
                sobe = y - 9
                if meta and 0 < v < meta and altura(meta) > y - 28:  # o rótulo sai de cima da linha da meta
                    sobe = altura(meta) - 9
                _texto(p, centro, sobe if v > 0 else y + 18, brl_curto(v).replace("R$ ", ""), 13, medio=True, largura=passo - 4, alinhar="centro")
            _texto(p, centro, topo + alto + 24, MESES_CURTOS[mes.month - 1], 13, tema.LIMAO if atual else DETALHE, largura=passo, alinhar="centro")
            sufixo = " previstos" if previsto else ""
            self._dicas.append((QRectF(centro - passo / 2, topo, passo, alto + 30), f"{nome_do_mes(mes.year, mes.month)}: {brl_com_sinal(v) if v < 0 else formatar_brl(v)}{sufixo}"))
        if meta:
            p.setPen(QPen(QColor(LILAS), 1.4, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(x + 60, altura(meta)), QPointF(x + w, altura(meta)))
            _texto(p, x + w, altura(meta) - 7, "meta", 13, LILAS, alinhar="direita")

    def _aportes(self, p: QPainter, d: DadosCarteira, x: float, w: float) -> None:
        por_ativo = " · ".join(f"{nome} {reais(v)}" for nome, v in d.progresso.por_ativo)
        _texto(p, x, 116, por_ativo, 13, DETALHE, largura=w)
        self._dicas.append((QRectF(x, 100, w, 22), por_ativo.replace(" · ", "\n")))
        itens = [(m.mes, m.aportes, False) for m in d.meses[-BARRAS:]]
        if not any(v for _m, v, _f in itens):
            return self._nada(p, "Nenhum aporte nos últimos 6 meses")
        self._barras(p, x, w, itens, d.meses[-1].mes, d.progresso.meta)

    def _proventos(self, p: QPainter, d: DadosCarteira, x: float, w: float) -> None:
        itens = [(m, v, False) for m, v in d.proventos] + [(m, v, True) for m, v in d.estimados if m > d.proventos[-1][0]][:BARRAS]
        if not any(v for _m, v, _f in itens):
            return self._nada(p, "Dividendos, JCP e rendimentos de ações e FIIs aparecem aqui")
        if any(v for _m, v, previsto in itens if previsto):
            _texto(p, x, 116, "Tracejado: estimativa pelo que cada cota pagou nos últimos 12 meses", 13, DETALHE, largura=w)
        self._barras(p, x, w, itens, d.proventos[-1][0])

    def _linhas(self, p: QPainter, x: float, w: float, itens: list[tuple[str, str, float, str, str, str | None]]) -> None:
        """(nome, apoio, parte de 0 a 1, cor, valor, cor do valor)."""
        for k, (nome, apoio, parte, cor, valor, tinta) in enumerate(itens):
            y = 134 + k * 74
            livre = w - _texto(p, x + w, y + 16, valor, 16, tinta, True, alinhar="direita") - 16
            usado = _texto(p, x, y + 16, nome, 16, medio=True, largura=livre)
            _texto(p, x + usado + 12, y + 16, apoio, 14, DETALHE, largura=livre - usado - 12)
            _barra(p, x, y + 28, w, 8, parte, cor)

    def _tipos(self, p: QPainter, d: DadosCarteira, x: float, w: float) -> None:
        total = sum(t[2] for t in d.fatias)
        if not total:
            return self._nada(p, "Cadastre um investimento para ver a divisão")
        self._linhas(p, x, w, [(nome, _pct(c, total), c / total, CORES_DOS_TIPOS[t], formatar_brl(c), None) for t, nome, c in d.fatias])

    def _previsao(self, p: QPainter, d: DadosCarteira, x: float, w: float) -> None:
        total = d.previsao["total"] or 1
        self._linhas(p, x, w, [
            (nome, apoio, max(0, v) / total, cor, brl_com_sinal(v) if k else formatar_brl(v), (tema.VERMELHO if v < 0 else cor) if k else None)
            for k, (nome, apoio, v, cor) in enumerate(_conta(d))
        ])

    def _ganhos(self, p: QPainter, d: DadosCarteira, x: float, w: float) -> None:
        if not d.ganhos:
            return self._nada(p, "O rendimento aparece aqui depois do primeiro aporte")
        maiores = sorted(d.ganhos, key=lambda g: -abs(g[1]))[:MAIORES]
        lista = [g for g in d.ganhos if g in maiores][:MAIORES]
        fora = len(d.ganhos) - len(lista)
        _texto(p, x, 124, "Cada investimento desde o começo" + (f" · mais {fora} na lista" if fora else ""), 13, DETALHE, largura=w)
        maior = max(abs(v) for _n, v in lista) or 1
        zero, util = x + w * 0.56, w * 0.18
        for k, (nome, v) in enumerate(lista):
            y, cor = 144 + k * 48, tema.VERMELHO if v < 0 else tema.MENTA
            _texto(p, x, y + 18, nome, 15, medio=True, largura=w * 0.36)
            larg = util * abs(v) / maior
            p.fillRect(QRectF(zero if v >= 0 else zero - larg, y + 5, larg, 16), QColor(cor))
            _texto(p, x + w, y + 18, brl_com_sinal(v), 15, cor if v else APOIO, True, largura=w * 0.25, alinhar="direita")
            self._dicas.append((QRectF(x, y, w, 28), f"{nome}: {brl_com_sinal(v)}"))
        p.setPen(QPen(QColor("#5b6076"), 1))
        p.drawLine(QPointF(zero, 142), QPointF(zero, 146 + 48 * len(lista) - 14))


# --- A lista -------------------------------------------------------------------------------------------------


class TituloGrupo(QWidget):
    """O tipo e o subtotal, com a cor dele no anel."""

    def __init__(self, tipo: str, nome: str, centavos: int):
        super().__init__()
        self._tipo, self._nome, self._valor = tipo, nome, formatar_brl(centavos)
        self.setFixedHeight(34)
        self.setAccessibleName(f"{nome}: {self._valor}")

    def paintEvent(self, evento) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillPath(_caminho([(12, 25), (19, 12), (25, 12), (18, 25)]), QColor(CORES_DOS_TIPOS[self._tipo]))
        usado = _texto(p, self.width() - 40, 23, self._valor, 13, DETALHE, alinhar="direita")
        _texto(p, 34, 23, self._nome, 14, APOIO, True, self.width() - 90 - usado)
        p.end()


class CabecaInvestimento(QPushButton):
    """A linha de um investimento: ícone, nome, valor e rentabilidade. Clicar abre o cartão dele embaixo."""

    def __init__(self, icone: str, nome: str, apoio: str, valor: str, pct: float | None, rentabilidade: str):
        super().__init__()
        self._icone, self._nome, self._apoio, self._valor = icone, nome, apoio, valor
        self._pct, self._rentabilidade = pct, rentabilidade
        self.setCheckable(True)
        self.setFixedHeight(58)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(", ".join(t for t in (nome, apoio, valor, rentabilidade) if t))
        self.setToolTip(" · ".join(t for t in (nome, apoio) if t))

    def paintEvent(self, evento) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, aberta = self.width(), self.isChecked()
        p.setPen(QPen(QColor(tema.LIMAO), 1) if self.hasFocus() else Qt.PenStyle.NoPen)
        p.setBrush(QColor("#242732") if self.underMouse() and not aberta else Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#2d303d"))
        p.drawRoundedRect(QRectF(12, 13, 32, 32), 9, 9)
        p.drawPixmap(19, 20, logos.pixmap_de_contorno(logos.interface(self._icone), LILAS, 18))
        p.drawPixmap(w - 28, 21, logos.pixmap_de_contorno(logos.interface("chevron-down" if aberta else "chevron-right"), APOIO, 16))
        fim = w - 40
        usado = _texto(p, fim, 26, self._valor, 16, medio=True, alinhar="direita")
        _texto(p, 58, 26, self._nome, 16, tema.LIMAO if aberta else None, True, fim - usado - 70)
        cor = DETALHE if not self._pct else tema.MENTA if self._pct > 0 else tema.VERMELHO
        usado = _texto(p, fim, 46, self._rentabilidade, 14, cor, alinhar="direita")
        _texto(p, 58, 46, self._apoio, 13, DETALHE, largura=fim - usado - 70)
        p.end()
