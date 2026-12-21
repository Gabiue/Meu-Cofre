"""Prévia somente de leitura do Novo lançamento. As contas são calculadas pelo domínio."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QWidget

from meu_cofre import cadastros, lancamentos, previa_lancamento
from meu_cofre.lancamentos import formatar_brl as reais
from meu_cofre.ui import tema
from meu_cofre.ui.graficos import MESES, MESES_CURTOS


class Impacto(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(92)
        self.vazio = ""
        self.colunas = []
        self.faturas = {}
        self.categoria = None

    def indisponivel(self):
        self.colunas = []
        self.setToolTip("")
        self.setAccessibleName("Prévia indisponível")
        self.update()

    def atualizar(self, d, valor):
        self.vazio = "Conta indisponível"
        self.colunas = []
        self.faturas = {}
        self.categoria = None
        dia = d.data.date().toPython()
        if d.transferencia:
            self.vazio = "Escolha contas diferentes para ver os saldos."
            if d.de.currentData() != d.para.currentData() and d.de.currentData() and d.para.currentData():
                for campo, quantia in ((d.de, -valor), (d.para, valor)):
                    saldo = cadastros.saldo_da_conta(d.conn, campo.currentData(), dia)
                    self.colunas.append((campo.currentText(), saldo, saldo + quantia))
        elif d.codigo_metodo == "cartao" and d.cartao.currentData():
            n = 1 if d.entrada else d.parcelas.currentData()
            total, self.faturas = previa_lancamento.previa_fatura(
                d.conn, d.cartao.currentData(), dia, -valor if d.entrada else valor, n
            )
            ref = next(iter(self.faturas))
            mes = MESES[int(ref[-2:]) - 1]
            self.colunas.append((f"Fatura de {mes} · {ref[:4]}", total, total + self.faturas[ref]))
        else:
            conta_id = lancamentos.conta_do_metodo(d.conn, d.codigo_metodo, d.conta.currentData())
            if conta_id:
                nome = cadastros.obter_conta(d.conn, conta_id)["nome"]
                saldo = cadastros.saldo_da_conta(d.conn, conta_id, dia)
                self.colunas.append((f"Saldo · {nome}", saldo, saldo + (valor if d.entrada else -valor)))
                if d.categoria.currentData():
                    atual, media = previa_lancamento.historico_categoria(d.conn, d.categoria.currentData(), dia)
                    self.categoria = (d.categoria.currentText(), MESES[dia.month - 1], atual, atual + valor, media)
        resumo = [f"{nome}: {reais(antes)} → {reais(depois)}" for nome, antes, depois in self.colunas]
        resumo.extend(f"{ref}: {reais(parte)}" for ref, parte in self.faturas.items())
        if self.categoria:
            nome, mes, _, novo, media = self.categoria
            resumo.append(f"{nome} em {mes}: {reais(novo)}")
            if media is not None:
                resumo.append(f"Média dos meses com movimento nos três meses anteriores: {reais(media)}")
        self.setAccessibleName(". ".join(resumo))
        self.setToolTip("\n".join(resumo))
        self.update()

    def paintEvent(self, evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        metade = self.width() // 2
        apoio = "#bcbdd0"

        def barra(x, y, largura, altura, cor, raio=2):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(cor))
            p.drawRoundedRect(QRectF(x, y, largura, altura), raio, raio)

        def texto(x, y, s, espaco, tamanho=14, cor=apoio, medio=False, direita=False):
            fonte = QFont(self.font())
            fonte.setPixelSize(tamanho)
            fonte.setWeight(QFont.Weight.Medium if medio else QFont.Weight.Normal)
            p.setFont(fonte)
            p.setPen(QColor(cor))
            s = p.fontMetrics().elidedText(s, Qt.TextElideMode.ElideRight, int(espaco))
            p.drawText(QPointF(x - (p.fontMetrics().horizontalAdvance(s) if direita else 0), y), s)
            return p.fontMetrics().horizontalAdvance(s)

        barra(0, 0, self.width(), self.height(), "#232630", 14)
        if not self.colunas:
            texto(21, 51, self.vazio, self.width() - 42)
            p.end()
            return
        barra(metade, 16, 1, 60, "#3b3e4b")
        for i, (titulo, anterior, novo) in enumerate(self.colunas):
            x = 21 + i * metade
            largura = metade - 42
            texto(x, 29, titulo, largura)
            if len(reais(anterior)) + len(reais(novo)) > 26 or largura < 260:
                texto(x, 51, reais(anterior), largura)
                texto(x, 75, reais(novo), largura, 17, tema.LIMAO, True)
            else:
                usado = texto(x, 65, reais(anterior), largura / 2 - 14, 18)
                texto(x + usado + 8, 65, "→", 24, 19)
                texto(x + usado + 35, 65, reais(novo), largura - usado - 35, 20, tema.LIMAO, True)
        x = metade + 21
        if self.faturas:
            refs = list(self.faturas)
            passo = (largura + 12) // min(3, len(refs))
            for i, ref in enumerate(refs[:3]):
                titulo = MESES_CURTOS[int(ref[-2:]) - 1].capitalize()
                if i == 2 and len(refs) > 3:
                    titulo += f"  +{len(refs) - 3}"
                texto(x, 29, titulo, passo - 8)
                texto(x, 56, reais(self.faturas[ref]), passo - 8, 15, tema.TEXTO, True)
                barra(x, 66, passo - 12, 4, tema.MENTA if i else tema.LIMAO)
                x += passo
        elif self.categoria:
            nome, mes, atual, novo, media = self.categoria
            texto(x, 29, nome, largura - 88)
            texto(x + largura, 29, mes.capitalize(), 85, 13, apoio, direita=True)
            escala = largura / (max(novo, media or 0, 1) * 1.2)
            barra(x, 44, largura, 5, "#3c4050")
            barra(x, 44, novo * escala, 5, tema.LIMAO)
            barra(x, 44, atual * escala, 5, tema.MENTA)
            if media:
                barra(x + media * escala, 40, 2, 13, "#c5bbf1")
            texto(x, 73, reais(novo), largura * .46, 15, tema.TEXTO, True)
            texto(x + largura, 73, f"Média de {reais(media)}" if media else "Sem histórico", largura * .54, 14, direita=True)
        elif len(self.colunas) == 1:
            texto(x, 40, "Escolha uma categoria para", largura)
            texto(x, 60, "comparar com os meses anteriores.", largura)
        p.end()
