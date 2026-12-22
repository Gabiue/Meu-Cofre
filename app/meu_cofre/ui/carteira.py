"""Os cartões desenhados como uma carteira (aba Cartões)."""

import math

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget

from meu_cofre.ui import tema


class Carteira(QWidget):
    """Os cartões desenhados como uma carteira: o escolhido na frente, os outros empilhados atrás.

    Clicar num de trás (ou ← / →) o traz pra frente: ele sobe da pilha, passa por cima e desce na frente, e os da
    frente recuam uma posição. `cartoes` é uma lista de (id, nome, rodapé); a cor de cada um vem de
    `tema.CORES_CARTAO`, pela posição na lista. Emite `escolhido(id)`.
    """

    escolhido = Signal(int)
    LARGURA, ALTURA = 210, 132
    PASSO_X, PASSO_Y = 22, 16  # deslocamento de cada cartão de trás
    SUBIDA = 34  # quanto o cartão sobe ao ser puxado
    DURACAO_MS = 420

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._cartoes: list[tuple[int, str, str]] = []
        self._ordem: list[int] = []  # ids, da frente pra trás
        self._de: list[int] = []  # ordem antes da animação
        self._t = 1.0
        self._anim = QVariantAnimation(self, startValue=0.0, endValue=1.0, duration=self.DURACAO_MS)
        self._anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._anim.valueChanged.connect(self._passo)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)

    def definir(self, cartoes: list[tuple[int, str, str]], atual: int) -> None:
        """Troca a lista sem animar (ao recarregar). A mesma lista com o mesmo da frente não interrompe a animação."""
        if cartoes == self._cartoes and atual == self.atual():
            return
        self._cartoes = cartoes
        ids = [c[0] for c in cartoes]
        i = ids.index(atual)
        self._ordem = ids[i:] + ids[:i]
        self._anim.stop()
        self._t = 1.0
        self._dimensionar(max(len(ids), 1))
        self.update()

    def _dimensionar(self, n: int) -> None:
        self.setFixedSize(self.LARGURA + self.PASSO_X * (n - 1) + 4, self.ALTURA + self.PASSO_Y * (n - 1) + self.SUBIDA + 4)

    def atual(self) -> int | None:
        return self._ordem[0] if self._ordem else None

    def clicar(self, cartao_id: int) -> None:
        """Traz o cartão pra frente (animando) e avisa."""
        if not self._ordem or cartao_id == self._ordem[0]:
            return
        ids = [c[0] for c in self._cartoes]
        i = ids.index(cartao_id)
        self._de = self._ordem
        self._ordem = ids[i:] + ids[:i]
        self._t = 0.0
        self._anim.start()
        self.escolhido.emit(cartao_id)

    def _passo(self, valor) -> None:
        self._t = float(valor)
        self.update()

    # --- Geometria -------------------------------------------------------------------
    def _canto(self, posicao: float) -> QPointF:
        """Canto superior esquerdo na posição (0 = frente; fracionária durante a animação)."""
        n = len(self._ordem)
        return QPointF(2 + self.PASSO_X * posicao, 2 + self.SUBIDA + self.PASSO_Y * (n - 1 - posicao))

    def _desenho(self) -> list[tuple[float, int, QRectF]]:
        """(profundidade, id, retângulo) de cada cartão, do fundo pra frente."""
        itens = []
        for cid in self._ordem:
            depois = self._ordem.index(cid)
            antes = self._de.index(cid) if self._t < 1 and self._de else depois
            pos = antes + (depois - antes) * self._t
            canto = self._canto(pos)
            profundidade = pos
            if depois == 0 and antes > 0:  # o puxado: sobe, passa por cima e desce na frente
                canto.setY(canto.y() - math.sin(math.pi * self._t) * self.SUBIDA)
                profundidade = antes if self._t < 0.5 else -1
            itens.append((profundidade, cid, QRectF(canto.x(), canto.y(), self.LARGURA, self.ALTURA)))
        return sorted(itens, key=lambda x: -x[0])

    def _cartao_em(self, ponto: QPointF) -> int | None:
        for _p, cid, ret in reversed(self._desenho()):
            if ret.contains(ponto):
                return cid
        return None

    # --- Eventos ---------------------------------------------------------------------
    def mousePressEvent(self, evento) -> None:
        cid = self._cartao_em(evento.position())
        if cid is not None:
            self.clicar(cid)

    def mouseMoveEvent(self, evento) -> None:
        cid = self._cartao_em(evento.position())
        clicavel = cid is not None and cid != self.atual()
        self.setCursor(Qt.CursorShape.PointingHandCursor if clicavel else Qt.CursorShape.ArrowCursor)
        nome = next((c[1] for c in self._cartoes if c[0] == cid), "")
        self.setToolTip(f"Ver {nome}" if clicavel else "")

    def keyPressEvent(self, evento) -> None:
        passo = {Qt.Key.Key_Right: 1, Qt.Key.Key_Left: -1}.get(evento.key())
        if passo and len(self._ordem) > 1:
            ids = [c[0] for c in self._cartoes]
            self.clicar(ids[(ids.index(self._ordem[0]) + passo) % len(ids)])
        else:
            super().keyPressEvent(evento)

    def paintEvent(self, evento) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cores = {c[0]: tema.CORES_CARTAO[i % len(tema.CORES_CARTAO)] for i, c in enumerate(self._cartoes)}
        dados = {c[0]: c for c in self._cartoes}
        for profundidade, cid, ret in self._desenho():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(cores[cid]))
            p.drawRoundedRect(ret, 12, 12)
            if profundidade > 0.5:  # os de trás ficam mais apagados
                p.setBrush(QColor(0, 0, 0, 70))
                p.drawRoundedRect(ret, 12, 12)
            _cid, nome, rodape = dados[cid]
            p.setBrush(QColor(255, 255, 255, 60))  # chip genérico (não é logo de ninguém)
            p.drawRoundedRect(QRectF(ret.x() + 16, ret.y() + 46, 30, 22), 4, 4)
            p.setPen(QColor("#ffffff"))
            fonte = QFont(self.font())
            fonte.setPixelSize(14)
            fonte.setWeight(QFont.Weight.DemiBold)
            p.setFont(fonte)
            texto = QRectF(ret.x() + 16, ret.y() + 12, ret.width() - 32, 22)
            p.drawText(texto, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       p.fontMetrics().elidedText(nome, Qt.TextElideMode.ElideRight, int(texto.width())))
            fonte.setPixelSize(12)
            fonte.setWeight(QFont.Weight.Normal)
            p.setFont(fonte)
            p.drawText(QRectF(ret.x() + 16, ret.bottom() - 32, ret.width() - 32, 20),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, rodape)
        if self.hasFocus() and self._ordem:
            ret = next(r for _p, c, r in self._desenho() if c == self._ordem[0])
            p.setPen(QPen(QColor(tema.VERDE), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(ret.adjusted(-3, -3, 3, 3), 14, 14)
