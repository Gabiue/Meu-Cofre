"""Aba "Metas" (docs/design/telas.md, F7): juntar dinheiro pra algo, com a conta de quanto cabe no mês.

Topo: quatro blocos (guardado, sobra média real, quanto as metas pedem por mês e quanto sobra pra novas metas).
Depois, a sugestão de reserva de emergência (enquanto não houver uma) e, lado a lado (empilhados em janela
estreita), a lista de metas em ordem de prioridade e o detalhe da escolhida: anel de progresso, quanto falta e
até quando, se cabe na sobra, o ritmo real dos últimos meses, Guardar e Retirar, o menu "⋯" (Editar, subir/descer,
Concluir, Arquivar) e a evolução mês a mês contra a linha ideal. Por último, o simulador "Comprar agora ou parcelar?".
Guardar e retirar abrem um formulário na própria meta. `alterado(mensagem)` avisa a janela principal.

No tema Grandark a meta escolhida abre a tela (`MetaGrandark`, com a `Crista` no lugar do gráfico) e a lista fica ao lado
da sobra do mês e do simulador. Os dados e as ações são os mesmos.
"""

import sqlite3
from collections.abc import Callable
from datetime import date
from pathlib import Path

from PySide6.QtCore import QDate, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QBoxLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from meu_cofre import cadastros, metas
from meu_cofre.lancamentos import formatar_brl, para_centavos
from meu_cofre.metas import Meta, Plano
from meu_cofre.ui import logos, tema
from meu_cofre.ui.componentes import (
    BlocoResposta,
    BotaoMenu,
    BarraProgresso,
    BotaoPrimario,
    BotaoSecundario,
    CampoData,
    CampoLista,
    Cartao,
    GradeResponsiva,
    NumeroDestaque,
    Pilula,
    RotuloElidido,
    _repolir,
)
from meu_cofre.ui.ciclos import APOIO, LILAS
from meu_cofre.ui.crista import Crista, LinhaMeta, SobraMetas, icone_da_meta
from meu_cofre.ui.dialogo_meta import (
    foto_arredondada,
    DialogoMeta,
    explicacao_viabilidade,
    mes_ano,
    pilula_viabilidade,
    plural_meses,
    reais,
    texto_atrasos,
)
from meu_cofre.ui.graficos import MESES, MESES_CURTOS, EstadoVazio
from meu_cofre.ui.grandark import margem_lateral

LARGURA_MINIMA_NUMERO = 220  # cada número num bloco próprio: abaixo disso, 2 × 2
LARGURA_MINIMA_BLOCO = 300
LARGURA_TEXTOS = 440  # Grandark: a coluna de textos ao lado da crista
LARGURA_LADO_A_LADO = 1100  # abaixo disso, o detalhe da meta desce pra baixo da lista
PARCELAS_PADRAO = 10


def _rotulo(texto: str, nome: str) -> QLabel:
    rotulo = QLabel(texto)
    rotulo.setObjectName(nome)
    return rotulo


def _acao(texto: str, perigo: bool = False, largura: int = 76) -> QPushButton:
    """Ação discreta da linha: texto com contorno só ao passar o mouse."""
    botao = QPushButton(texto)
    botao.setObjectName("BotaoAcao")
    botao.setProperty("perigo", perigo)
    botao.setCursor(Qt.CursorShape.PointingHandCursor)
    botao.setAutoDefault(False)
    botao.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    botao.setMinimumWidth(largura)
    return botao


def _compacto(botao: QPushButton) -> QPushButton:
    botao.setProperty("compacto", True)
    botao.setAutoDefault(False)
    botao.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    return botao


def texto_do_prazo(m: Meta, hoje: date) -> str:
    """Quanto falta e até quando, pro item da lista: "faltam 12 dias · meta para 23/11/2026", "pronta em jul/2027"."""
    v = m.viabilidade
    if m.estado != "ativa":
        return texto_do_plano(m, hoje)
    if v.situacao == "cumprida":
        return "valor atingido"
    if m.modo != "prazo":
        return f"pronta em {mes_ano(v.pedida)}"
    dias = (m.prazo - hoje).days
    if dias < 0:
        return f"prazo venceu em {m.prazo:%d/%m/%Y}"
    falta = f"faltam {dias} dias" if dias <= 60 else f"faltam {plural_meses(metas.meses_de_diferenca(hoje, m.prazo))}"
    return f"{falta} · meta para {m.prazo:%d/%m/%Y}"


def texto_do_ritmo(m: Meta, ritmo: int | None) -> tuple[str, str] | None:
    """(texto, variante da pílula) comparando o que entrou de fato por mês com o que o plano pede; None sem dado."""
    v = m.viabilidade
    if ritmo is None or v is None or v.situacao == "cumprida" or not v.necessario:
        return None
    texto = f"Você guardou em média {reais(ritmo)}/mês · o plano pede {reais(v.necessario)}"
    return texto, "bom" if ritmo >= v.necessario else "atencao"


class AnelProgresso(QLabel):
    """O percentual no centro de um anel: o arco cheio é o progresso (o texto é o próprio QLabel)."""

    LADO = 96

    def __init__(self, fracao: float, apagada: bool = False, parent: QWidget | None = None):
        super().__init__(f"{int(fracao * 100)}%", parent)
        self._fracao, self._apagada = fracao, apagada
        self.setObjectName("MetaAnel")
        self.setFixedSize(self.LADO, self.LADO)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)

    def paintEvent(self, evento) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        espessura = 9
        r = QRectF(self.rect()).adjusted(espessura, espessura, -espessura, -espessura)
        p.setPen(QPen(QColor(tema.BORDA), espessura))
        p.drawEllipse(r)
        if self._fracao > 0:
            caneta = QPen(QColor(tema.TEXTO_APAGADO if self._apagada else tema.VERDE), espessura)
            caneta.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(caneta)
            p.drawArc(r, 90 * 16, -int(self._fracao * 360 * 16))  # do topo, no sentido do relógio
        p.end()
        super().paintEvent(evento)


class GraficoEvolucao(QWidget):
    """Guardado no fim de cada mês (linha cheia) e onde deveria estar pelo plano (tracejada), de 0 ao alvo.

    A linha ideal: no modo mensal, o mensal acumulado desde o primeiro mês; no modo prazo, uma reta de zero até o
    alvo no mês do prazo.
    """

    ALTURA = 150

    def __init__(
        self, pontos: list[tuple[date, int]], alvo: int, prazo: date | None = None, mensal: int | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self._pontos, self._alvo, self._prazo, self._mensal = pontos, alvo, prazo, mensal
        self.setFixedHeight(self.ALTURA)

    def ideal(self, i: int) -> int | None:
        """Quanto o plano pedia guardado no fim do i-ésimo mês (sem plano: None)."""
        if self._mensal:
            return min(self._alvo, self._mensal * (i + 1))
        if self._prazo is None:
            return None
        total = metas.meses_ate_prazo(self._pontos[0][0], self._prazo)  # a mesma conta do plano mensal
        return min(self._alvo, round(self._alvo * (i + 1) / total))

    def paintEvent(self, evento) -> None:
        if not self._pontos:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        esq, dir_, topo, base = 44.0, self.width() - 12.0, 8.0, self.height() - 22.0
        n = len(self._pontos)
        fonte = QFont(self.font())
        fonte.setPixelSize(tema.PX_RODAPE)
        p.setFont(fonte)

        def x(i: int) -> float:
            return esq + (dir_ - esq) * (i / (n - 1) if n > 1 else 0.5)

        def y(c: int) -> float:
            return base - (base - topo) * min(max(c / self._alvo, 0), 1)

        p.setPen(QColor(tema.TEXTO_APAGADO))
        for frac, rotulo in ((0, "0%"), (0.5, "50%"), (1, "100%")):
            yy = base - (base - topo) * frac
            p.drawText(QRectF(0, yy - 8, esq - 8, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, rotulo)
            p.setPen(QPen(QColor(tema.BORDA), 1))
            p.drawLine(QPointF(esq, yy), QPointF(dir_, yy))
            p.setPen(QColor(tema.TEXTO_APAGADO))
        for i in sorted({0, n // 2, n - 1}):
            mes = self._pontos[i][0]
            p.drawText(QRectF(x(i) - 30, base + 4, 60, 16), Qt.AlignmentFlag.AlignCenter, f"{MESES_CURTOS[mes.month - 1]}")
        ideais = [self.ideal(i) for i in range(n)]
        if ideais[0] is not None:
            caneta = QPen(QColor(tema.DOURADO), 1.5, Qt.PenStyle.DashLine)
            p.setPen(caneta)
            p.drawPolyline([QPointF(x(i), y(c)) for i, c in enumerate(ideais)])
        p.setPen(QPen(QColor(tema.VERDE), 2))
        reais_ = [QPointF(x(i), y(c)) for i, (_m, c) in enumerate(self._pontos)]
        p.drawPolyline(reais_)
        p.setBrush(QColor(tema.VERDE))
        p.setPen(QPen(QColor(tema.CARTAO), 2))
        p.drawEllipse(reais_[-1], 5, 5)


class ItemMeta(QFrame):
    """Uma meta na lista: inicial, nome, percentual, barra, quanto já tem e quanto falta. Clicar escolhe a meta."""

    clicado = Signal(int)

    def __init__(
        self, m: Meta, hoje: date, selecionada: bool, foto: Path | None = None, parent: QWidget | None = None
    ):
        super().__init__(parent)
        self.id_meta = m.id
        encerrada = m.estado != "ativa"
        self.setObjectName("MetaItem")
        self.setProperty("selecionada", selecionada)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        marcador = QLabel()
        marcador.setObjectName("ItemMarcador")
        marcador.setProperty("tipo", "saida")
        marcador.setFixedSize(40, 40)
        marcador.setAlignment(Qt.AlignmentFlag.AlignCenter)
        marcador.setPixmap(logos.pixmap_de_contorno(logos.interface("target"), tema.DOURADO, 20))
        if foto is not None:  # a foto no lugar do alvo
            marcador.setPixmap(foto_arredondada(QPixmap(str(foto)), 40, 8))
            marcador.setProperty("tipo", "foto")
        self.marcador = marcador
        self.nome = RotuloElidido(m.nome, "MetaNome")
        self.nome.setProperty("encerrada", encerrada)
        self.percentual = _rotulo(f"{int(m.progresso * 100)}%", "MetaPct")
        self.percentual.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        topo = QHBoxLayout()
        topo.addWidget(self.nome, 1)
        topo.addWidget(self.percentual)
        self.barra = BarraProgresso(m.progresso, apagada=encerrada)
        self.valores = RotuloElidido(f"{reais(m.guardado)} de {reais(m.valor_alvo_centavos)} · {texto_do_prazo(m, hoje)}", "ItemDetalhe")
        textos = QVBoxLayout()
        textos.setSpacing(6)
        textos.addLayout(topo)
        if m.descricao:
            textos.addWidget(RotuloElidido(m.descricao, "ItemDetalhe"))
        textos.addWidget(self.barra)
        textos.addWidget(self.valores)
        linha = QHBoxLayout(self)
        linha.setContentsMargins(12, 12, 12, 12)
        linha.setSpacing(12)
        linha.addWidget(marcador, 0, Qt.AlignmentFlag.AlignTop)
        linha.addLayout(textos, 1)

    def mouseReleaseEvent(self, evento) -> None:
        if evento.button() == Qt.MouseButton.LeftButton:
            self.clicado.emit(self.id_meta)
        super().mouseReleaseEvent(evento)


def texto_do_plano(m: Meta, hoje: date) -> str:
    """"R$ 250/mês até mar/2027" (ou o estado, se a meta já foi encerrada ou cumprida)."""
    v = m.viabilidade
    if m.estado == "arquivada":
        return "arquivada"
    if m.estado == "concluida":
        return f"concluída em {m.concluida_em:%d/%m/%Y}"
    if v.situacao == "cumprida":
        return "valor atingido: já dá pra concluir"
    if m.modo == "prazo":
        if (m.prazo.year, m.prazo.month) < (hoje.year, hoje.month):
            return f"prazo venceu em {mes_ano(m.prazo)} · faltam {reais(m.restante)}"
        return f"{reais(v.necessario)}/mês até {mes_ano(m.prazo)}"
    return f"{reais(m.mensal_centavos)}/mês · pronta em {mes_ano(v.pedida)}"


# --- Guardar e retirar: formulário na meta ---------------------------------------------------------


class FormMovimento(QFrame):
    """"Guardar" ou "Retirar": valor, conta e data. Emite `confirmado(centavos, id da conta, data)`."""

    confirmado = Signal(int, int, date)
    cancelado = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("FormMeta")
        grade = QGridLayout(self)
        p = 2 * tema.ESPACO
        grade.setContentsMargins(p, p, p, p)
        grade.setHorizontalSpacing(2 * tema.ESPACO)
        grade.setVerticalSpacing(4)
        for c in range(3):
            grade.setColumnStretch(c, 1)

        self.titulo = _rotulo("", "NumeroRotulo")
        self.titulo.setWordWrap(True)
        grade.addWidget(self.titulo, 0, 0, 1, 3)
        self.valor = QLineEdit()
        self.valor.setObjectName("CampoValor")
        self.valor.setPlaceholderText("0,00")
        self.conta = CampoLista()
        self.data = CampoData()
        self.rotulo_conta = _rotulo("", "CampoRotulo")
        for coluna, (rotulo, campo) in enumerate(
            ((_rotulo("Valor (R$)", "CampoRotulo"), self.valor), (self.rotulo_conta, self.conta), (_rotulo("Data", "CampoRotulo"), self.data))
        ):
            grade.addWidget(rotulo, 1, coluna)
            grade.addWidget(campo, 2, coluna)
        self.erro = _rotulo("", "CampoErro")
        self.erro.setWordWrap(True)
        self.erro.setFixedHeight(22)
        grade.addWidget(self.erro, 3, 0, 1, 3)

        botoes = QHBoxLayout()
        botoes.setSpacing(tema.ESPACO)
        botoes.addStretch(1)
        self.botao_cancelar = _compacto(BotaoSecundario("Cancelar"))
        self.botao_cancelar.clicked.connect(self.cancelado.emit)
        self.botao_confirmar = _compacto(BotaoPrimario("Guardar"))
        self.botao_confirmar.clicked.connect(self.confirmar)
        botoes.addWidget(self.botao_cancelar)
        botoes.addWidget(self.botao_confirmar)
        grade.addLayout(botoes, 4, 0, 1, 3)

        self.valor.returnPressed.connect(self.confirmar)
        self.valor.textChanged.connect(lambda _t: self._limpar_erro())

    def preparar(
        self, titulo: str, rotulo_conta: str, botao: str, valor_centavos: int | None, hoje: date, contas: list[tuple[int, str]]
    ) -> None:
        self.titulo.setText(titulo)
        self.rotulo_conta.setText(rotulo_conta)
        self.botao_confirmar.setText(botao)
        self.valor.setText(formatar_brl(valor_centavos).removeprefix("R$ ") if valor_centavos else "")
        self.conta.clear()
        for id_, nome in contas:
            self.conta.addItem(nome, id_)
        self.conta.setCurrentIndex(max(self.conta.findText("Inter"), 0))
        self.data.setDate(QDate(hoje.year, hoje.month, hoje.day))
        self._limpar_erro()

    def confirmar(self) -> bool:
        try:
            centavos = para_centavos(self.valor.text()) if self.valor.text().strip() else 0
        except ValueError:
            self.mostrar_erro("Valor inválido. Use só números, como 150,00.")
            return False
        if centavos <= 0:
            self.mostrar_erro("Digite um valor maior que zero.")
            return False
        if self.conta.currentData() is None:
            self.mostrar_erro("Escolha a conta.")
            return False
        self.confirmado.emit(centavos, int(self.conta.currentData()), self.data.date().toPython())
        return True

    def mostrar_erro(self, texto: str) -> None:
        self.erro.setText(texto)
        self.valor.setProperty("erro", True)
        _repolir(self.valor)

    def _limpar_erro(self) -> None:
        if self.erro.text():
            self.erro.setText("")
            self.valor.setProperty("erro", False)
            _repolir(self.valor)


# --- Uma meta ----------------------------------------------------------------------------------


class CartaoMeta(QFrame):
    """O detalhe da meta escolhida: anel, quanto tem e quanto falta, plano, se cabe na sobra, ritmo, ações e evolução."""

    guardar = Signal(int)
    retirar = Signal(int)
    editar = Signal(int)
    mover = Signal(int, int)  # id, passo (-1 sobe, +1 desce)
    concluir = Signal(int)
    arquivar = Signal(int)
    reativar = Signal(int)
    movimento = Signal(int, str, int, int, date)  # id, "guardar" | "retirar", centavos, conta, data

    def __init__(
        self, m: Meta, hoje: date, sobra: int, posicao: int = 0, total: int = 1,
        evolucao: list[tuple[date, int]] | None = None, ritmo: int | None = None, foto: Path | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.meta = m
        self.id_meta = m.id
        self._tipo_form: str | None = None
        self.form = FormMovimento()
        self.form.setVisible(False)
        self.form.cancelado.connect(self.fechar_form)
        self.form.confirmado.connect(self._confirmado)
        self._montar_menu(posicao, total, m.estado != "ativa")
        self._acoes = self._montar_acoes(m, m.estado != "ativa", m.viabilidade)
        self._montar(m, hoje, sobra, evolucao, ritmo, foto)

    def _montar(
        self, m: Meta, hoje: date, sobra: int, evolucao: list[tuple[date, int]] | None, ritmo: int | None, foto: Path | None
    ) -> None:
        self.setObjectName("MetaCard")
        encerrada = m.estado != "ativa"
        v = m.viabilidade

        self.nome = RotuloElidido(m.nome, "MetaNome")
        self.nome.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)  # a pílula fica colada no nome
        self.nome.setProperty("encerrada", encerrada)
        self.pilula_reserva = Pilula("reserva")
        self.pilula_reserva.setVisible(m.reserva)
        if encerrada:
            texto, variante = ("concluída", "feito") if m.estado == "concluida" else ("arquivada", "neutra")
        else:
            texto, variante = pilula_viabilidade(v)
        self.pilula = Pilula(texto, variante)
        if v is not None and v.situacao in ("parcial", "nao_cabe"):
            self.pilula.setToolTip(explicacao_viabilidade(v, sobra))
        linha_nome = QHBoxLayout()
        linha_nome.setSpacing(tema.ESPACO)
        linha_nome.addWidget(self.nome)
        linha_nome.addWidget(self.pilula_reserva)
        linha_nome.addStretch(1)
        linha_nome.addWidget(self.pilula)
        linha_nome.addWidget(self.botao_menu)
        self.descricao = RotuloElidido(m.descricao, "MetaInfo")
        self.descricao.setVisible(bool(m.descricao))
        cabeca = QVBoxLayout()
        cabeca.setSpacing(2)
        cabeca.addLayout(linha_nome)
        cabeca.addWidget(self.descricao)
        topo = QHBoxLayout()
        topo.setSpacing(2 * tema.ESPACO)
        self.foto = QLabel()
        self.foto.setVisible(foto is not None)
        if foto is not None:
            self.foto.setPixmap(foto_arredondada(QPixmap(str(foto)), 72, 10))
        topo.addWidget(self.foto, 0, Qt.AlignmentFlag.AlignTop)
        topo.addLayout(cabeca, 1)

        self.percentual = AnelProgresso(m.progresso, apagada=encerrada)
        self.guardado = _rotulo(f"{formatar_brl(m.guardado)} de {formatar_brl(m.valor_alvo_centavos)}", "MetaGuardado")
        self.barra = BarraProgresso(m.progresso, apagada=encerrada)
        self.plano = RotuloElidido(texto_do_plano(m, hoje), "MetaInfo")
        self.prazo = RotuloElidido(texto_do_prazo(m, hoje), "MetaInfo")
        # no modo mensal o plano já diz "pronta em ..."; o prazo só acrescenta no modo prazo
        self.prazo.setVisible(not encerrada and m.modo == "prazo" and v is not None and v.situacao != "cumprida")
        numeros = QVBoxLayout()
        numeros.setSpacing(6)
        numeros.addStretch(1)
        numeros.addWidget(self.guardado)
        numeros.addWidget(self.barra)
        numeros.addWidget(self.plano)
        numeros.addWidget(self.prazo)
        numeros.addStretch(1)
        valores = QHBoxLayout()
        valores.setSpacing(3 * tema.ESPACO)
        valores.addWidget(self.percentual)
        valores.addLayout(numeros, 1)
        self.pilula_ritmo = Pilula("")
        ritmo_txt = texto_do_ritmo(m, ritmo)
        self.ritmo = _rotulo(ritmo_txt[0] if ritmo_txt else "", "MetaInfo")
        self.ritmo.setWordWrap(True)
        if ritmo_txt:
            self.pilula_ritmo.definir("no ritmo" if ritmo_txt[1] == "bom" else "abaixo do plano", ritmo_txt[1])
        linha_ritmo = QHBoxLayout()
        linha_ritmo.setSpacing(tema.ESPACO)
        linha_ritmo.addWidget(self.pilula_ritmo)
        linha_ritmo.addWidget(self.ritmo, 1)
        self.pilula_ritmo.setVisible(bool(ritmo_txt))
        self.ritmo.setVisible(bool(ritmo_txt))
        self.grafico = GraficoEvolucao(
            evolucao or [], m.valor_alvo_centavos,
            prazo=m.prazo if m.modo == "prazo" else None, mensal=m.mensal_centavos if m.modo != "prazo" else None,
        )
        self.titulo_grafico = _rotulo("Evolução", "SimTitulo")
        tem_historia = len(evolucao or []) > 1  # um mês só não faz linha
        self.grafico.setVisible(tem_historia)
        self.titulo_grafico.setVisible(tem_historia)

        self.detalhe = _rotulo("", "MetaDetalhe")
        self.detalhe.setWordWrap(True)
        if v is not None and v.situacao in ("parcial", "nao_cabe"):
            self.detalhe.setText(explicacao_viabilidade(v, sobra))
        self.detalhe.setVisible(bool(self.detalhe.text()))

        p = 2 * tema.ESPACO
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(p, p, p, p)
        coluna.setSpacing(tema.ESPACO)
        coluna.addLayout(topo)
        coluna.addLayout(valores)
        coluna.addWidget(self.detalhe)
        coluna.addLayout(linha_ritmo)
        coluna.addWidget(self.form)
        coluna.addLayout(self._acoes)
        coluna.addSpacing(tema.ESPACO)
        coluna.addWidget(self.titulo_grafico)
        coluna.addWidget(self.grafico)

    def _montar_menu(self, posicao: int, total: int, encerrada: bool) -> BotaoMenu:
        """Editar, prioridade, Concluir e Arquivar num menu "⋯": à vista ficam só Guardar e Retirar."""
        self.botao_menu = BotaoMenu(f"Ações de {self.meta.nome}", "Editar, mudar a prioridade, concluir ou arquivar", self)
        self.botao_editar = self.botao_menu.acao("Editar", lambda: self.editar.emit(self.id_meta))
        self.botao_sobe = self.botao_menu.acao("Mais prioridade", lambda: self.mover.emit(self.id_meta, -1))
        self.botao_sobe.setEnabled(posicao > 0)
        self.botao_desce = self.botao_menu.acao("Menos prioridade", lambda: self.mover.emit(self.id_meta, +1))
        self.botao_desce.setEnabled(posicao < total - 1)
        self.botao_menu.separador()
        self.acao_concluir = self.botao_menu.acao("Concluir", lambda: self.concluir.emit(self.id_meta))
        self.botao_arquivar = self.botao_menu.acao("Arquivar", lambda: self.arquivar.emit(self.id_meta))
        self.botao_menu.setVisible(not encerrada)
        return self.botao_menu

    def _montar_acoes(self, m: Meta, encerrada: bool, v) -> QHBoxLayout:
        linha = QHBoxLayout()
        linha.setSpacing(tema.ESPACO)
        cumprida = v is not None and v.situacao == "cumprida"

        self.botao_guardar = _compacto(BotaoSecundario("Guardar") if cumprida else BotaoPrimario("Guardar"))
        self.botao_guardar.clicked.connect(lambda: self.guardar.emit(self.id_meta))
        self.botao_retirar = _compacto(BotaoSecundario("Retirar"))
        self.botao_retirar.setEnabled(m.guardado > 0)
        self.botao_retirar.setToolTip("" if m.guardado > 0 else "Não há nada guardado nessa meta")
        self.botao_retirar.clicked.connect(lambda: self.retirar.emit(self.id_meta))
        # cumprida: concluir vira a ação principal, à vista (o menu também tem)
        self.botao_concluir = _compacto(BotaoPrimario("Concluir"))
        self.botao_concluir.clicked.connect(lambda: self.concluir.emit(self.id_meta))
        self.botao_reativar = _acao("Reativar")
        self.botao_reativar.clicked.connect(lambda: self.reativar.emit(self.id_meta))

        if encerrada:
            linha.addWidget(self.botao_retirar)
            linha.addStretch(1)
            linha.addWidget(self.botao_reativar)
            for w in (self.botao_guardar, self.botao_concluir):
                w.setVisible(False)
                linha.addWidget(w)
            self.botao_retirar.setVisible(m.guardado > 0)
        else:
            self.botao_reativar.setVisible(False)
            linha.addWidget(self.botao_guardar)
            linha.addWidget(self.botao_retirar)
            linha.addWidget(self.botao_concluir)
            self.botao_concluir.setVisible(cumprida)
            linha.addStretch(1)
        return linha

    # --- Formulário de guardar/retirar -------------------------------------------------------
    def abrir_form(self, tipo: str, hoje: date, contas: list[tuple[int, str]]) -> None:
        """`tipo`: "guardar" ou "retirar"."""
        self._tipo_form = tipo
        if tipo == "guardar":
            self.form.preparar(f"Guardar em {self.meta.nome}", "Tirar de", "Guardar", self._sugerido(), hoje, contas)
        else:
            self.form.preparar(
                f"Retirar de {self.meta.nome} · {formatar_brl(self.meta.guardado)} guardados", "Devolver pra", "Retirar", None, hoje, contas
            )
        self.form.setVisible(True)
        self.form.valor.setFocus()
        self.form.valor.selectAll()

    def _sugerido(self) -> int | None:
        v = self.meta.viabilidade
        return v.necessario if v is not None and v.necessario else None

    def fechar_form(self) -> None:
        self._tipo_form = None
        self.form.setVisible(False)

    @property
    def tipo_form(self) -> str | None:
        return self._tipo_form

    def _confirmado(self, centavos: int, conta_id: int, data: date) -> None:
        self.movimento.emit(self.id_meta, self._tipo_form, centavos, conta_id, data)


class MetaGrandark(CartaoMeta):
    """A meta escolhida no tema Grandark: quanto falta, a parte deste mês e a crista de espinhos até o alvo."""

    def __init__(self, *args, plano: Plano | None = None, anterior: int | None = None, sobra_conhecida: bool = True, **kwargs):
        self._plano, self._anterior, self._sobra_conhecida = plano, anterior, sobra_conhecida
        super().__init__(*args, **kwargs)

    def _montar(self, m, hoje, sobra, evolucao, ritmo, foto) -> None:
        self.setObjectName("MetaGrandark")
        self.foto = QLabel()
        self.foto.setPixmap(
            foto_arredondada(QPixmap(str(foto)), 44, 10) if foto else logos.pixmap_de_contorno(icone_da_meta(m), LILAS, 22)
        )
        self.nome = RotuloElidido(m.nome, "MetaNome")
        self.descricao = RotuloElidido(m.descricao, "MetaDescricao")
        self.descricao.setVisible(bool(m.descricao))
        nomes = QVBoxLayout()
        nomes.setSpacing(0)
        nomes.addWidget(self.nome)
        nomes.addWidget(self.descricao)
        cabeca = QHBoxLayout()
        cabeca.setSpacing(10)
        cabeca.addWidget(self.foto)
        cabeca.addLayout(nomes, 1)

        rotulo, valor, linhas = textos_da_meta(m, self._plano, ritmo, hoje)
        v = m.viabilidade
        if v is not None and self._sobra_conhecida and v.situacao == "parcial":
            linhas.append((f"Sua sobra só cobre {reais(v.alocado)} por mês desta meta", tema.LIMAO))
        elif v is not None and self._sobra_conhecida and v.situacao == "nao_cabe":
            linhas.append(("Sua sobra não cobre esta meta agora", tema.VERMELHO))
        self.valor = _rotulo(valor, "MetaValor")
        self.valor.setProperty("longo", len(valor) > 14)
        self.linhas = []
        textos = QVBoxLayout()
        textos.setSpacing(3)
        textos.addLayout(cabeca)
        textos.addSpacing(8)
        textos.addWidget(_rotulo(rotulo, "MetaRotulo"))
        textos.addWidget(self.valor)
        for i, (texto, cor) in enumerate(linhas):
            linha = _rotulo(texto, "MetaLinha")
            linha.setProperty("principal", i == 0)
            linha.setStyleSheet(f"color: {cor}")
            linha.setWordWrap(True)
            if v is not None and i == len(linhas) - 1 and v.situacao in ("parcial", "nao_cabe"):
                linha.setToolTip(explicacao_viabilidade(v, sobra))
            self.linhas.append(linha)
            textos.addWidget(linha)
        textos.addStretch(1)
        textos.addSpacing(8)

        # com o formulário aberto os botões somem, mas o lugar deles fica
        self.acoes = QWidget()
        politica = self.acoes.sizePolicy()
        politica.setRetainSizeWhenHidden(True)
        self.acoes.setSizePolicy(politica)
        self.acoes.setLayout(self._acoes)
        self._acoes.setContentsMargins(0, 0, 0, 0)
        self._acoes.setSpacing(10)
        self._acoes.insertWidget(0, self.botao_concluir)
        if m.estado == "ativa":
            self._acoes.insertWidget(self._acoes.count() - 1, self.botao_menu)
        else:
            self._acoes.insertWidget(1, self.botao_retirar)
            self._acoes.insertWidget(2, self.botao_reativar)
        self.botao_concluir.setText("Concluir meta")
        if m.estado == "ativa" and m.restante == 0:
            self.botao_guardar.setText("Guardar mais")
        self.botao_reativar.setObjectName("BotaoSecundario")
        for botao in (self.botao_guardar, self.botao_retirar, self.botao_concluir, self.botao_reativar, self.botao_menu):
            botao.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        textos.addWidget(self.acoes)
        self._textos = QWidget()
        self._textos.setLayout(textos)

        self.crista = Crista(evolucao, m.valor_alvo_centavos, self._plano, m.guardado, self._anterior)
        agora = self.crista.texto_do_espinho(self.crista.agora)
        self.crista.setAccessibleName(f"Caminho até a meta de {formatar_brl(m.valor_alvo_centavos)}. {agora}")
        heroi = QFrame()
        heroi.setObjectName("MetaHeroi")
        self._heroi = QBoxLayout(QBoxLayout.Direction.LeftToRight, heroi)
        self._heroi.setContentsMargins(0, 0, 0, 0)
        self._heroi.setSpacing(0)
        self._heroi.addWidget(self._textos)
        self._heroi.addWidget(self.crista, 1)
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(20)
        coluna.addWidget(heroi)
        coluna.addWidget(self.form)
        self.form.layout().setContentsMargins(26, 18, 26, 18)

    def dispor(self, estreita: bool) -> None:
        self._heroi.setDirection(QBoxLayout.Direction.TopToBottom if estreita else QBoxLayout.Direction.LeftToRight)
        self._textos.setMinimumWidth(0 if estreita else LARGURA_TEXTOS)
        self._textos.setMaximumWidth(16777215 if estreita else LARGURA_TEXTOS)
        self._textos.layout().setContentsMargins(24 if estreita else 29, 24, 24 if estreita else 0, 0 if estreita else 34)
        self.crista.setMinimumHeight(256 if estreita else 336)
        self.crista.setMaximumHeight(256 if estreita else 16777215)

    def _sugerido(self) -> int | None:
        return self._plano.falta_no_mes or None

    def abrir_form(self, tipo: str, hoje: date, contas: list[tuple[int, str]]) -> None:
        super().abrir_form(tipo, hoje, contas)
        self.acoes.setVisible(False)

    def fechar_form(self) -> None:
        tipo = self._tipo_form
        super().fechar_form()
        self.acoes.setVisible(True)
        (self.botao_retirar if tipo == "retirar" else self.botao_guardar).setFocus()


def _mes_por_extenso(d: date) -> str:
    return f"{MESES[d.month - 1]} de {d.year}"


def vestir_cartao(cartao: Cartao, icone: str, grandark: bool) -> None:
    """Margens e ícone do cabeçalho do tema em uso. O cabeçalho só pode ter os textos (e o ícone posto aqui)."""
    p, cabecalho = tema.PADDING_CARTAO, cartao.layout().itemAt(0).layout()
    cartao.layout().setContentsMargins(*((26, 18, 26, 14) if grandark else (p, p, p, p)))
    cartao.layout().setSpacing(7 if grandark else 2 * tema.ESPACO)
    if grandark:
        simbolo = QLabel()
        simbolo.setPixmap(logos.pixmap_de_contorno(logos.interface(icone), LILAS, 22))
        cabecalho.insertWidget(0, simbolo)
    elif cabecalho.count() > 1:
        simbolo = cabecalho.takeAt(0).widget()
        simbolo.hide()
        simbolo.deleteLater()


def textos_da_meta(m: Meta, plano: Plano | None, ritmo: int | None, hoje: date) -> tuple[str, str, list[tuple[str, str]]]:
    """Grandark: (rótulo, valor em destaque, [(linha, cor)]) da meta escolhida."""
    guardado = f"Guardado {formatar_brl(m.guardado)} de {formatar_brl(m.valor_alvo_centavos)}"
    if m.estado != "ativa":
        return "Guardado", formatar_brl(m.guardado), [
            (texto_do_plano(m, hoje).capitalize(), APOIO), (f"A meta era juntar {formatar_brl(m.valor_alvo_centavos)}", APOIO)]
    if m.restante == 0:
        return "Você juntou", formatar_brl(m.guardado), [
            ("Valor atingido", tema.MENTA), (f"A meta era juntar {formatar_brl(m.valor_alvo_centavos)}. Já dá para concluir", APOIO)]
    mes, falta = MESES[hoje.month - 1], reais(plano.falta_no_mes)
    depois = f"{reais(plano.por_mes)} por mês"
    if m.modo != "prazo":
        ate = f"{depois}, pronta em {_mes_por_extenso(plano.fim)}"
    elif metas.meses_de_diferenca(hoje, plano.fim) == 1:
        ate = f"{reais(plano.por_mes)} em {_mes_por_extenso(plano.fim)}"
    else:
        ate = f"{depois} até {_mes_por_extenso(plano.fim)}"
    if m.modo == "prazo" and (m.prazo.year, m.prazo.month) < (hoje.year, hoje.month):
        linhas = [(f"O prazo venceu em {_mes_por_extenso(m.prazo)}", tema.VERMELHO), ("Complete o valor ou escolha outro prazo em Editar", APOIO)]
    elif plano.falta_no_mes and not plano.por_mes:
        linhas = [(f"Guarde {falta} em {mes} para completar a meta", tema.LIMAO), ("É o último mês do plano", APOIO)]
    elif plano.falta_no_mes:
        linhas = [(f"Guarde {falta} em {mes} para seguir no plano", tema.LIMAO), (f"Depois, {ate}", APOIO)]
    else:
        linhas = [(f"A parte de {mes} já está guardada", tema.MENTA), (f"Agora, {ate}", APOIO)]
    if ritmo is not None and ritmo > 0:
        guardado += f", em média {reais(ritmo)} por mês"
    return "Faltam", formatar_brl(m.restante), [*linhas, (guardado, APOIO)]


def textos_da_linha(m: Meta, plano: Plano | None, hoje: date) -> tuple[str, str]:
    """Grandark: (valor, detalhe) da meta na lista."""
    if m.estado == "concluida":
        return "Concluída", f"em {m.concluida_em:%d/%m/%Y}"
    if m.estado == "arquivada":
        return "Arquivada", f"{reais(m.guardado)} guardados"
    if m.restante == 0:
        return "Pronta", "Valor atingido"
    if m.modo != "prazo":
        detalhe = f"Pronta em {mes_ano(plano.fim)}"
    else:
        vencida = (m.prazo.year, m.prazo.month) < (hoje.year, hoje.month)
        detalhe = f"{'Venceu em' if vencida else 'Até'} {mes_ano(m.prazo)}"
    return formatar_brl(m.restante), detalhe


# --- Comprar agora ou parcelar? --------------------------------------------------------------------


class _BlocoSimulacao(QFrame):
    """Um dos dois lados da comparação: título, frase principal, linhas de apoio e uma pílula."""

    def __init__(self, titulo: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("SimBloco")
        p = 2 * tema.ESPACO
        self.coluna = QVBoxLayout(self)
        self.coluna.setContentsMargins(p, p, p, p)
        self.coluna.setSpacing(6)
        self.titulo = _rotulo(titulo, "SimTitulo")
        self.destaque = _rotulo("", "SimDestaque")
        self.destaque.setWordWrap(True)
        self.pilula = Pilula("", "neutra")
        self.linhas = QVBoxLayout()
        self.linhas.setSpacing(4)
        self.coluna.addWidget(self.titulo)
        self.coluna.addWidget(self.destaque)
        self.coluna.addWidget(self.pilula, 0, Qt.AlignmentFlag.AlignLeft)
        self.coluna.addLayout(self.linhas)
        self.coluna.addStretch(1)

    def definir(self, destaque: str, linhas: list[str], pilula: tuple[str, str] | None = None) -> None:
        self.destaque.setText(destaque)
        if pilula:
            self.pilula.definir(*pilula)
        self.pilula.setVisible(pilula is not None)
        while self.linhas.count():
            widget = self.linhas.takeAt(0).widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        for texto in linhas:
            rotulo = _rotulo(texto, "SimDetalhe")
            rotulo.setWordWrap(True)
            self.linhas.addWidget(rotulo)


class Simulador(Cartao):
    """"Comprar agora ou parcelar?": valor, parcelas e acréscimo; mostra À vista × Parcelado lado a lado."""

    criar_meta = Signal(int, int)  # valor da compra, sugestão de mensal (0 se não há sobra livre)

    def __init__(self, conn: sqlite3.Connection, hoje: Callable[[], date], parent: QWidget | None = None):
        super().__init__("Comprar agora ou parcelar?", parent=parent)
        self.conn = conn
        self._hoje = hoje
        self._valor_atual: int | None = None
        self._mensal_sugerido = 0

        entrada = QFrame()
        entrada.setObjectName("FormMeta")
        self._grade = grade = QGridLayout(entrada)
        grade.setHorizontalSpacing(2 * tema.ESPACO)
        grade.setVerticalSpacing(4)
        self.valor = QLineEdit()
        self.valor.setObjectName("CampoValor")
        self.valor.setPlaceholderText("0,00")
        self.parcelas = CampoLista()
        for n in range(1, metas.MAX_PARCELAS + 1):
            self.parcelas.addItem(f"{n}x", n)
        self.parcelas.setCurrentIndex(self.parcelas.findData(PARCELAS_PADRAO))
        self.acrescimo = QLineEdit()
        self.acrescimo.setPlaceholderText("0,00")
        self.acrescimo.setToolTip("Quanto o parcelado custa a mais no total (juros, taxas). Deixe vazio se não tem.")
        self._campos = [
            (_rotulo("Valor da compra (R$)", "CampoRotulo"), self.valor),
            (_rotulo("Parcelas", "CampoRotulo"), self.parcelas),
            (_rotulo("Acréscimo do parcelado (R$)", "CampoRotulo"), self.acrescimo),
        ]
        for rotulo, campo in self._campos:
            rotulo.setBuddy(campo)
        self.erro = _rotulo("", "CampoErro")
        self.erro.setWordWrap(True)
        self.erro.setVisible(False)
        self.corpo.addWidget(entrada)

        self.dica = _rotulo("Digite o valor da compra pra comparar.", "CartaoSubtitulo")
        self.corpo.addWidget(self.dica)

        self.a_vista = _BlocoSimulacao("À vista")
        self.botao_criar = _compacto(BotaoSecundario("Criar como meta"))
        self.botao_criar.setToolTip("Junta o dinheiro antes de comprar: cria uma meta com esse valor")
        self.botao_criar.clicked.connect(self._pedir_meta)
        self.a_vista.coluna.insertWidget(self.a_vista.coluna.count() - 1, self.botao_criar, 0, Qt.AlignmentFlag.AlignLeft)
        self.parcelado = _BlocoSimulacao("Parcelado")
        self.blocos = GradeResponsiva(largura_minima_item=LARGURA_MINIMA_BLOCO, espaco=3 * tema.ESPACO)
        self.blocos.adicionar(self.a_vista)
        self.blocos.adicionar(self.parcelado)
        self.corpo.addWidget(self.blocos)
        self.nota = _rotulo("", "CampoDica")
        self.nota.setWordWrap(True)
        self.corpo.addWidget(self.nota)

        self.dispor_campos(False)
        self.valor.textChanged.connect(lambda _t: self.simular())
        self.acrescimo.textChanged.connect(lambda _t: self.simular())
        self.parcelas.currentIndexChanged.connect(lambda _i: self.simular())
        self.simular()

    def dispor_campos(self, grandark: bool) -> None:
        """Os três campos lado a lado; no Grandark, que tem menos largura, o acréscimo desce."""
        p = 0 if grandark else 2 * tema.ESPACO
        self._grade.setContentsMargins(p, p, p, p)
        for coluna, (rotulo, campo) in enumerate(self._campos):
            linha, col, largura = (2, 0, 2) if grandark and coluna == 2 else (0, coluna, 1)
            self._grade.addWidget(rotulo, linha, col, 1, largura)
            self._grade.addWidget(campo, linha + 1, col, 1, largura)
            self._grade.setColumnStretch(coluna, 0 if grandark and coluna == 2 else 1)
        for bloco in (self.a_vista, self.parcelado):
            bloco.coluna.setContentsMargins(*((0, 14, 0, 14) if grandark else [2 * tema.ESPACO] * 4))
        self._grade.addWidget(self.erro, 4, 0, 1, 2 if grandark else 3)

    def _centavos(self, campo: QLineEdit, rotulo: str) -> int | None:
        """Centavos do campo (vazio = 0); None e mensagem de erro se não é número."""
        texto = campo.text().strip()
        if not texto:
            return 0
        try:
            return para_centavos(texto)
        except ValueError:
            self.erro.setText(f"{rotulo}: use só números, como 1.500,00.")
            return None

    def simular(self) -> None:
        """Recalcula tudo a cada mudança nos campos; sem um valor válido, mostra só a dica."""
        self.erro.setText("")
        valor = self._centavos(self.valor, "Valor da compra")
        acrescimo = self._centavos(self.acrescimo, "Acréscimo")
        pronto = bool(valor) and valor > 0 and acrescimo is not None and acrescimo >= 0
        if valor is not None and valor < 0 or acrescimo is not None and acrescimo < 0:
            self.erro.setText("Os valores não podem ser negativos.")
        self.erro.setVisible(bool(self.erro.text()))
        self.dica.setVisible(not pronto)
        self.blocos.setVisible(pronto)
        self.nota.setVisible(False)
        self._valor_atual = valor if pronto else None
        if not pronto:
            return
        s = metas.simular_compra(self.conn, self._hoje(), valor, self.parcelas.currentData(), acrescimo)
        self._mostrar_a_vista(s["a_vista"])
        self._mostrar_parcelado(s["parcelado"], s["parcelas"], valor)
        self.nota.setText("Ainda sem um mês completo de lançamentos: a sobra aparece depois dele e os prazos podem mudar." if s["estimativa"] else "")
        self.nota.setVisible(s["estimativa"])

    def _mostrar_a_vista(self, a: dict) -> None:
        self._mensal_sugerido = a["guardando_por_mes"]
        if a["cabe_agora"]:
            self.a_vista.definir(
                "Cabe no Livre agora", [f"Livre até o fim do mês: {formatar_brl(a['livre_agora'])}"], ("dá pra pagar já", "bom")
            )
        elif a["meses"] is not None:
            self.a_vista.definir(
                f"≈ {plural_meses(a['meses'])} guardando",
                [f"{reais(a['guardando_por_mes'])} por mês da sobra livre · pronto em {mes_ano(a['mes_previsto'])}"],
                ("juntando antes", "neutra"),
            )
        else:
            self.a_vista.definir(
                "Sem sobra livre pra juntar",
                ["A sobra média está toda comprometida com metas, ou não é positiva."],
                ("não cabe agora", "ruim"),
            )

    def _mostrar_parcelado(self, p: dict, parcelas: int, valor: int) -> None:
        total = f"total {formatar_brl(p['total_centavos'])}"
        if p["acrescimo_centavos"]:
            total += f" (+{reais(p['acrescimo_centavos'])})"
        linhas = [
            f"até {mes_ano(p['mes_final'])} · {total}",
            f"Sobra média: {reais(p['sobra_antes'])} → {reais(p['sobra_depois'])} por mês até lá",
        ]
        if p["sobra_depois"] < 0:
            pilula = ("a parcela passa da sua sobra", "ruim")
        elif p["atrasos"]:
            pilula = ("atrasa suas metas", "atencao")
            linhas.append(f"Atrasa: {texto_atrasos(p['atrasos'])}")
        else:
            pilula = ("não atrasa nenhuma meta", "bom")
        if p["sobra_depois"] < 0 and p["atrasos"]:
            linhas.append(f"Atrasa: {texto_atrasos(p['atrasos'])}")
        self.parcelado.definir(f"{parcelas}x de {formatar_brl(p['parcela_centavos'])}", linhas, pilula)

    def _pedir_meta(self) -> None:
        if self._valor_atual:
            self.criar_meta.emit(self._valor_atual, self._mensal_sugerido)

    def limpar(self) -> None:
        self.valor.clear()
        self.acrescimo.clear()


# --- A aba --------------------------------------------------------------------------------------


class AbaMetas(QScrollArea):
    """Conteúdo da aba. `hoje` é uma função (a janela principal pode fixar a data nos testes)."""

    alterado = Signal(str)

    def __init__(self, conn: sqlite3.Connection, hoje: Callable[[], date] = date.today, parent: QWidget | None = None):
        super().__init__(parent)
        self.conn = conn
        self._hoje = hoje
        self._mostrar_encerradas = False
        self._sobra = 0
        self._selecionada: int | None = None
        self._detalhe: CartaoMeta | None = None
        self.dialogo: DialogoMeta | None = None
        self._grandark: bool | None = None
        self.setObjectName("MetasGrandark")

        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        conteudo = QWidget()
        conteudo.setObjectName("Conteudo")
        coluna = QVBoxLayout(conteudo)
        m = 3 * tema.ESPACO
        self._coluna = coluna
        self._montar_grandark(coluna)
        self._resumo = self._montar_resumo()
        coluna.addWidget(self._resumo)
        self._cartao_reserva = self._montar_reserva()
        coluna.addWidget(self._cartao_reserva)
        self._corpo = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._corpo.setSpacing(m)
        self._corpo.addWidget(self._montar_lista(), 2, Qt.AlignmentFlag.AlignTop)
        self._lado_detalhe = QVBoxLayout()
        self._corpo.addLayout(self._lado_detalhe, 3)
        self._corpo.addWidget(self._lateral, 0, Qt.AlignmentFlag.AlignTop)
        coluna.addLayout(self._corpo)
        self.simulador = Simulador(conn, hoje)
        self.simulador.criar_meta.connect(self._criar_do_simulador)
        coluna.addWidget(self.simulador)
        coluna.addStretch(1)
        self.setWidget(conteudo)
        self.recarregar()

    # --- Montagem --------------------------------------------------------------------
    def _montar_grandark(self, coluna: QVBoxLayout) -> None:
        """As peças do tema Grandark: título com o total guardado, a meta escolhida e a coluna da sobra."""
        self._titulo = QWidget()
        linha = QHBoxLayout(self._titulo)
        linha.setContentsMargins(0, 0, 0, 0)
        self.total_guardado = _rotulo("", "TotalGuardado")
        linha.addWidget(_rotulo("Metas", "TituloCiclos"))
        linha.addStretch(1)
        linha.addWidget(self.total_guardado)
        coluna.addWidget(self._titulo)
        self._topo = QVBoxLayout()
        coluna.addLayout(self._topo)
        self.sobra = SobraMetas()
        self._lateral = QWidget()
        self._lado = QVBoxLayout(self._lateral)
        self._lado.setContentsMargins(0, 0, 0, 0)
        self._lado.setSpacing(20)
        self._lado.addWidget(self.sobra)

    def _montar_resumo(self) -> BlocoResposta:
        self._guardado = NumeroDestaque("Guardado", "", "")
        self._sobra_media = NumeroDestaque("Sobra média por mês", "", "")
        self._comprometido = NumeroDestaque("Comprometido com metas", "", "")
        self._livre = NumeroDestaque("Livre pra novas metas", "", "", destaque=True)  # verde: o que ainda está disponível
        apoios = [self._guardado, self._sobra_media, self._comprometido]
        return BlocoResposta(self._livre, apoios, largura_minima_apoio=LARGURA_MINIMA_NUMERO)

    def _montar_reserva(self) -> Cartao:
        cartao = Cartao("Sugestão")
        linha = QHBoxLayout()
        linha.setSpacing(3 * tema.ESPACO)
        textos = QVBoxLayout()
        textos.setSpacing(2)
        self.reserva_texto = _rotulo("", "ReservaTexto")
        self.reserva_texto.setWordWrap(True)
        self.reserva_apoio = _rotulo("", "ReservaApoio")
        self.reserva_apoio.setWordWrap(True)
        textos.addWidget(self.reserva_texto)
        textos.addWidget(self.reserva_apoio)
        linha.addLayout(textos, 1)
        self.botao_reserva = BotaoPrimario("Criar meta")
        self.botao_reserva.setProperty("discreto", True)  # Grandark: o botão limão é o da meta escolhida
        self.botao_reserva.clicked.connect(self._criar_reserva)
        linha.addWidget(self.botao_reserva, 0, Qt.AlignmentFlag.AlignVCenter)
        cartao.corpo.addLayout(linha)
        self._reserva_alvo = 0
        return cartao

    def _montar_lista(self) -> Cartao:
        self._cartao_lista = Cartao("Suas metas", "Em ordem de prioridade: a de cima recebe a sobra primeiro")
        self._lista = QVBoxLayout()
        self._lista.setSpacing(tema.ESPACO)
        self._cartao_lista.corpo.addLayout(self._lista)
        self.botao_nova = QPushButton("Nova meta")
        self.botao_nova.setObjectName("NovaMeta")
        self.botao_nova.setCursor(Qt.CursorShape.PointingHandCursor)
        self.botao_nova.setToolTip("Criar uma meta")
        self.botao_nova.clicked.connect(lambda: self.nova_meta())
        self._cartao_lista.corpo.addWidget(self.botao_nova)
        self._vazio = EstadoVazio("lista", "Nenhuma meta ainda", "Crie uma pra começar: reserva, viagem, cadeira nova...")
        self._vazio.setMinimumHeight(200)
        self._cartao_lista.corpo.addWidget(self._vazio)
        self.botao_encerradas = QPushButton()
        self.botao_encerradas.setObjectName("BotaoLink")
        self.botao_encerradas.setCursor(Qt.CursorShape.PointingHandCursor)
        self.botao_encerradas.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.botao_encerradas.clicked.connect(lambda: self.mostrar_encerradas(not self._mostrar_encerradas))
        self._cartao_lista.corpo.addWidget(self.botao_encerradas, 0, Qt.AlignmentFlag.AlignLeft)
        self._rodape = QHBoxLayout()
        self._cartao_lista.corpo.addLayout(self._rodape)
        return self._cartao_lista

    # --- Grandark ---------------------------------------------------------------------
    def _aplicar_tema(self) -> None:
        """Os mesmos cartões servem aos dois arranjos: ao trocar de tema, mudam de lugar."""
        ativo = tema.modo_atual == "grandark"
        if ativo == self._grandark:
            return
        self._grandark = ativo
        self._titulo.setVisible(ativo)
        self._lateral.setVisible(ativo)
        self._resumo.setVisible(not ativo)
        for cartao, icone in ((self._cartao_lista, "target"), (self._cartao_reserva, "pig-money"), (self.simulador, "shopping-bag")):
            vestir_cartao(cartao, icone, ativo)
        if ativo:
            self._lado.addWidget(self._cartao_reserva)
            self._lado.addWidget(self.simulador)
            self._rodape.addWidget(self.botao_nova)
            self._rodape.addWidget(self.botao_encerradas)
            self._rodape.addStretch(1)
        else:
            self._coluna.insertWidget(self._coluna.indexOf(self._resumo) + 1, self._cartao_reserva)
            self._coluna.insertWidget(self._coluna.indexOf(self._corpo) + 1, self.simulador)
            self._cartao_lista.corpo.insertWidget(1, self.botao_nova)
            self._cartao_lista.corpo.addWidget(self.botao_encerradas, 0, Qt.AlignmentFlag.AlignLeft)
            while self._rodape.count():
                self._rodape.takeAt(0)
        foco = Qt.FocusPolicy.StrongFocus if ativo else Qt.FocusPolicy.NoFocus
        for botao in (self.botao_encerradas, self.simulador.botao_criar):
            botao.setFocusPolicy(foco)
        self.simulador.dispor_campos(ativo)
        self._dispor(self.viewport().width())

    def _dispor(self, largura: int) -> None:
        m, estreita = 3 * tema.ESPACO, largura < LARGURA_LADO_A_LADO
        self._corpo.setDirection(QBoxLayout.Direction.TopToBottom if estreita else QBoxLayout.Direction.LeftToRight)
        margem = margem_lateral(largura)
        self._coluna.setContentsMargins(*((margem, 25, margem, 40) if self._grandark else (m, m, m, m)))
        for layout in (self._coluna, self._corpo):
            layout.setSpacing(20 if self._grandark else m)
        for i, peso in enumerate((0 if estreita else 13, 0, 0 if estreita else 8) if self._grandark else (2, 3, 0)):
            self._corpo.setStretch(i, peso)
        if isinstance(self._detalhe, MetaGrandark):
            self._detalhe.dispor(estreita)

    def _plano_da(self, m: Meta, hoje: date) -> Plano | None:
        return metas.plano(m, metas.evolucao(self.conn, m.id, hoje), hoje) if m.estado == "ativa" else None

    # --- Dados ------------------------------------------------------------------------
    def recarregar(self) -> None:
        hoje = self._hoje()
        self._aplicar_tema()
        r = metas.resumo(self.conn, hoje)
        self._sobra, self._sobra_conhecida = r.sobra, r.meses_usados > 0
        lista = metas.listar(self.conn, hoje, incluir_arquivadas=True)
        ativas = [m for m in lista if m.estado == "ativa"]
        encerradas = [m for m in lista if m.estado != "ativa"]

        self._carregar_numeros(r, len(ativas))
        self._carregar_reserva(hoje)

        self._esvaziar()
        visiveis = ativas + (encerradas if self._mostrar_encerradas else [])
        if self._selecionada not in {m.id for m in visiveis}:
            self._selecionada = visiveis[0].id if visiveis else None
        for m in ativas:
            self._lista.addWidget(self._montar_item(m, hoje))
        if self._mostrar_encerradas and encerradas:
            self._lista.addWidget(_rotulo("Concluídas e arquivadas", "GrupoNome"))
            for m in encerradas:
                self._lista.addWidget(self._montar_item(m, hoje))
        self._mostrar_detalhe(hoje, ativas, visiveis)
        self._vazio.setVisible(not lista)
        self.botao_nova.setProperty("principal", not lista)  # Grandark: sem metas, criar é a ação da tela
        _repolir(self.botao_nova)
        self.botao_encerradas.setVisible(bool(encerradas))
        self.botao_encerradas.setText(
            "Esconder concluídas e arquivadas" if self._mostrar_encerradas else f"Mostrar concluídas e arquivadas ({len(encerradas)})"
        )
        self._cartao_lista.subtitulo.setText(
            "Em ordem de prioridade: a de cima recebe a sobra primeiro" if ativas else "Nenhuma meta ativa por enquanto"
        )
        self.simulador.simular()

    def _carregar_numeros(self, r: metas.ResumoMetas, n_ativas: int) -> None:
        self._guardado.definir(formatar_brl(r.guardado), "nas caixinhas, fora do Em conta")
        # sem mês completo a sobra é 0 e `estimativa` vale True (as duas coisas andam juntas)
        apoio = "aparece depois do primeiro mês completo" if r.meses_usados == 0 else f"média dos últimos {plural_meses(r.meses_usados)}"
        self._sobra_media.definir(formatar_brl(r.sobra), apoio)
        self._comprometido.definir(
            formatar_brl(r.comprometido), "por mês · nenhuma meta ativa" if not n_ativas else f"por mês · {n_ativas} {'meta ativa' if n_ativas == 1 else 'metas ativas'}"
        )
        self._livre.definir(formatar_brl(r.livre), "por mês, depois das metas")
        self.sobra.definir(r)
        self.total_guardado.setText(f"{formatar_brl(r.guardado)} guardados")

    def _carregar_reserva(self, hoje: date) -> None:
        alvo, gasto, meses = metas.reserva_sugerida(self.conn, hoje)
        self._reserva_alvo = alvo
        visivel = not metas.tem_reserva(self.conn) and alvo > 0
        self._cartao_reserva.setVisible(visivel)
        if visivel:
            self.reserva_texto.setText(f"Reserva de emergência: {formatar_brl(alvo)}")
            self.reserva_apoio.setText(
                f"{metas.MESES_DA_RESERVA} meses dos seus gastos essenciais ({reais(gasto)}/mês), "
                f"com base em {plural_meses(meses)} de lançamentos"
            )

    def _esvaziar(self) -> None:
        while self._lista.count():
            widget = self._lista.takeAt(0).widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

    def _montar_item(self, m: Meta, hoje: date) -> ItemMeta | LinhaMeta:
        foto = metas.caminho_imagem(self.conn, m)
        if self._grandark:
            linha = LinhaMeta(m, *textos_da_linha(m, self._plano_da(m, hoje), hoje), m.id == self._selecionada, foto)
            linha.clicked.connect(lambda: self._escolher_na_lista(m.id))
            return linha
        item = ItemMeta(m, hoje, m.id == self._selecionada, foto)
        item.clicado.connect(self.selecionar)
        return item

    def _escolher_na_lista(self, meta_id: int) -> None:
        """A lista é refeita: o foco do teclado passa para a linha nova."""
        self.selecionar(meta_id)
        linha = next(i for i in self.itens() if i.id_meta == meta_id)
        linha.show()  # o layout só a mostraria depois, e o foco se perderia
        linha.setFocus()

    def _mostrar_detalhe(self, hoje: date, ativas: list[Meta], visiveis: list[Meta]) -> None:
        """Refaz o painel da meta escolhida (só um existe por vez: o formulário aberto fecha ao trocar de meta)."""
        antes = self._detalhe.meta if self._detalhe is not None else None
        if self._detalhe is not None:
            self._detalhe.hide()
            self._detalhe.setParent(None)
            self._detalhe.deleteLater()
            self._detalhe = None
        m = next((x for x in visiveis if x.id == self._selecionada), None)
        if m is None:
            return
        posicao = next((i for i, x in enumerate(ativas) if x.id == m.id), 0)
        anterior = antes.guardado if antes is not None and antes.id == m.id else None
        self._detalhe = self._montar_cartao(m, hoje, posicao, len(ativas), anterior)
        if self._grandark:
            self._detalhe.dispor(self.viewport().width() < LARGURA_LADO_A_LADO)
            self._topo.addWidget(self._detalhe)
        else:
            self._lado_detalhe.addWidget(self._detalhe, 0, Qt.AlignmentFlag.AlignTop)

    def selecionar(self, meta_id: int) -> None:
        if meta_id != self._selecionada:
            self._selecionada = meta_id
            self.recarregar()

    def _montar_cartao(self, m: Meta, hoje: date, posicao: int = 0, total: int = 1, anterior: int | None = None) -> CartaoMeta:
        evolucao = metas.evolucao(self.conn, m.id, hoje)
        dados = dict(evolucao=evolucao, ritmo=metas.ritmo_medio(self.conn, m.id, hoje), foto=metas.caminho_imagem(self.conn, m))
        if self._grandark:
            if m.concluida_em:  # a crista para no mês em que a meta foi concluída
                fim = m.concluida_em.replace(day=1)
                dados["evolucao"] = [e for e in evolucao if e[0] <= fim] or evolucao[-1:]
            cartao = MetaGrandark(
                m, hoje, self._sobra, posicao, total, plano=self._plano_da(m, hoje), anterior=anterior,
                sobra_conhecida=self._sobra_conhecida, **dados,
            )
        else:
            cartao = CartaoMeta(m, hoje, self._sobra, posicao, total, **dados)
        cartao.guardar.connect(lambda i: self.abrir_form(i, "guardar"))
        cartao.retirar.connect(lambda i: self.abrir_form(i, "retirar"))
        cartao.editar.connect(self.editar_meta)
        cartao.mover.connect(self.mover)
        cartao.concluir.connect(self.concluir)
        cartao.arquivar.connect(self.arquivar)
        cartao.reativar.connect(self.reativar)
        cartao.movimento.connect(self._movimento)
        return cartao

    def itens(self) -> list[ItemMeta | LinhaMeta]:
        """As metas da lista, na ordem em que aparecem."""
        return [w for i in range(self._lista.count()) if isinstance(w := self._lista.itemAt(i).widget(), (ItemMeta, LinhaMeta))]

    def cartao_da_meta(self, meta_id: int) -> CartaoMeta | None:
        """Escolhe a meta (como clicar nela) e devolve o detalhe dela."""
        if meta_id not in {i.id_meta for i in self.itens()}:
            return None
        self.selecionar(meta_id)
        return self._detalhe

    # --- Ações ------------------------------------------------------------------------------
    def mostrar_encerradas(self, mostrar: bool) -> None:
        self._mostrar_encerradas = mostrar
        self.recarregar()

    def _contas_do_formulario(self) -> list[tuple[int, str]]:
        return [(c["id"], c["nome"]) for c in cadastros.contas_por_tipo(self.conn, ("corrente", "dinheiro"))]

    def abrir_form(self, meta_id: int, tipo: str) -> None:
        """Escolhe a meta e abre o formulário de guardar/retirar no detalhe dela."""
        cartao = self.cartao_da_meta(meta_id)
        if cartao is not None:
            cartao.abrir_form(tipo, self._hoje(), self._contas_do_formulario())

    def _movimento(self, meta_id: int, tipo: str, centavos: int, conta_id: int, data: date) -> None:
        cartao = self._detalhe
        try:
            nome = metas.obter(self.conn, meta_id).nome
            if tipo == "guardar":
                metas.guardar(self.conn, meta_id, centavos, conta_id, data)
                mensagem = f"Guardado {formatar_brl(centavos)} em {nome}"
            else:
                metas.retirar(self.conn, meta_id, centavos, conta_id, data)
                mensagem = f"Retirado {formatar_brl(centavos)} de {nome}"
        except ValueError as erro:
            if cartao is not None:
                cartao.form.mostrar_erro(str(erro))
            return
        self._avisar(mensagem)
        if self._grandark and self._detalhe is not None:
            self._detalhe.show()
            self._detalhe.botao_guardar.setFocus()

    def mover(self, meta_id: int, passo: int) -> None:
        metas.mover_prioridade(self.conn, meta_id, passo)
        self._avisar(f"Prioridade alterada: {metas.obter(self.conn, meta_id).nome}")

    def concluir(self, meta_id: int) -> None:
        meta = metas.obter(self.conn, meta_id)
        metas.concluir(self.conn, self._hoje(), meta_id)
        resto = f" Ainda há {formatar_brl(meta.guardado)} guardados nela: use Retirar." if meta.guardado else ""
        self._avisar(f"Meta concluída: {meta.nome}.{resto}")

    def arquivar(self, meta_id: int) -> None:
        meta = metas.obter(self.conn, meta_id)
        metas.arquivar(self.conn, meta_id)
        resto = f" Ainda há {formatar_brl(meta.guardado)} guardados nela." if meta.guardado else ""
        self._avisar(f"Meta arquivada: {meta.nome}.{resto}")

    def reativar(self, meta_id: int) -> None:
        try:
            metas.reativar(self.conn, meta_id)
        except ValueError as erro:
            self.alterado.emit(str(erro))
            return
        self._avisar(f"Meta reativada: {metas.obter(self.conn, meta_id).nome}")

    def _avisar(self, mensagem: str) -> None:
        self.recarregar()
        self.alterado.emit(mensagem)

    # --- Diálogos ---------------------------------------------------------------------------
    def _abrir_dialogo(self, meta_id: int | None, **sugestao) -> DialogoMeta | None:
        try:
            dialogo = DialogoMeta(self.conn, meta_id, parent=self, hoje=self._hoje(), **sugestao)
        except ValueError:  # a meta sumiu
            self.recarregar()
            return None
        dialogo.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialogo.gravado.connect(self._avisar)
        dialogo.finished.connect(lambda _codigo: setattr(self, "dialogo", None))
        self.dialogo = dialogo
        dialogo.open()
        return dialogo

    def nova_meta(self, **sugestao) -> DialogoMeta | None:
        """O botão "Nova meta". `sugestao`: nome, valor_centavos, mensal_centavos, reserva (pré-preenchem o diálogo)."""
        return self._abrir_dialogo(None, **sugestao)

    def editar_meta(self, meta_id: int) -> DialogoMeta | None:
        return self._abrir_dialogo(meta_id)

    def _criar_reserva(self) -> None:
        self.nova_meta(nome="Reserva de emergência", valor_centavos=self._reserva_alvo, reserva=True)

    def _criar_do_simulador(self, valor_centavos: int, mensal_centavos: int) -> None:
        self.nova_meta(valor_centavos=valor_centavos, mensal_centavos=mensal_centavos or None)

    def resizeEvent(self, evento) -> None:
        self._dispor(evento.size().width())
        super().resizeEvent(evento)
