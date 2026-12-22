"""O que os diálogos do tema Grandark têm em comum: o estilo, as peças pequenas, a janela sem borda e a sombra atrás dela."""

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from meu_cofre.ui import logos
from meu_cofre.ui.nucleo import animar, transicao

LILAS = "#c5bbf1"
APOIO = "#bcbdd0"

ESTILO = """
#PainelLancamento { background: #1c1e25; border: 1px solid #414553; border-radius: 23px; }
#PainelLancamento QScrollArea, #DialogoCorpo { background: transparent; }
#TituloNovo { font-size: 20px; font-weight: 500; }
#Segmentado { background: #121518; border: 1px solid transparent; border-radius: 18px; }
#Segmentado:focus { border-color: #e5ed7d; }
#SegmentadoOpcao { font-size: 14px; font-weight: 400; padding: 0 10px; min-height: 30px; border-radius: 15px; }
#SegmentadoOpcao:checked, #Categoria { color: #e5ed7d; background: #343930; border: 1px solid #555e44; border-radius: 15px; }
#Moeda { font-size: 29px; font-weight: 500; color: #d6d8df; padding-top: 19px; }
#Dialogo QLineEdit#CampoValor, #Dialogo QLineEdit#Descricao {
    background: transparent; padding: 0; border: none; font-size: 58px; font-weight: 500; }
#Dialogo QLineEdit#Descricao { font-size: 19px; font-weight: 400; min-height: 30px; }
#Dialogo QLineEdit#Descricao:focus { border-bottom: 1px solid #e5ed7d; }
#Linha { border-bottom: 1px solid #30323b; }
#Legenda, #Ajuda, #CampoInfo, #Secundario { color: #bcbdd0; font-size: 14px; }
#Legenda { font-size: 15px; }
#Dialogo QComboBox, #Dialogo QDateEdit { background: transparent; border: 1px solid transparent;
    font-size: 15px; font-weight: 500; min-height: 30px; border-radius: 10px; padding: 0 6px; }
#Dialogo QComboBox#Categoria { color: #e5ed7d; background: #343930; border: 1px solid #555e44;
    border-radius: 15px; padding: 0 9px; font-size: 14px; }
#Dialogo QComboBox:hover, #Dialogo QDateEdit:hover, #Secundario:hover { background: #303340; }
#Dialogo QComboBox:focus, #Dialogo QDateEdit:focus, #Dialogo QComboBox#Categoria:focus, #Secundario:focus { border-color: #e5ed7d; }
#Dialogo QComboBox[erro="true"] { border-color: #f07a68; }
#Sugestao { color: #bcbdd0; background: #262933; border: 1px solid #333641; border-radius: 15px;
    padding: 0 10px; font-size: 14px; min-height: 30px; }
#Sugestao:hover { color: #e5ed7d; background: #343930; }
#Recente { border: 1px solid transparent; border-radius: 12px; background: transparent; }
#Recente:checked, #Recente:hover { background: #2b3030; border-color: #40483e; }
#Tecla { color: #bcbdd0; background: #282b35; border: 1px solid #3a3d49; border-radius: 5px;
    font-size: 12px; padding: 0 6px; min-height: 21px; max-height: 21px; }
#Secundario { background: transparent; border-radius: 8px; padding: 4px; border: 1px solid transparent; }
#Rodape { border-top: 1px solid #31343e; }
#BotaoPrimario { border-radius: 20px; padding: 0 18px; min-height: 40px; font-size: 16px; font-weight: 600; }
#Marcador { font-size: 14px; color: #bcbdd0; }
#AvisoSalvo { font-size: 14px; }
"""


def _rotulo(texto, nome="Ajuda"):
    r = QLabel(texto)
    r.setTextFormat(Qt.TextFormat.PlainText)
    r.setObjectName(nome)
    return r


def _icone(nome, cor=LILAS, tamanho=19):
    r = QLabel()
    r.setPixmap(logos.pixmap_de_contorno(logos.interface(nome), cor, tamanho))
    return r


def _botao(texto="", nome="Secundario"):
    b = QPushButton(texto)
    b.setAutoDefault(False)
    b.setObjectName(nome)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    return b


def _linha(pai=None, margem=0, espaco=8):
    linha = QHBoxLayout(pai)
    linha.setContentsMargins(margem, 0, margem, 0)
    linha.setSpacing(espaco)
    return linha


def _flexivel(campo):
    campo.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
    campo.setMinimumWidth(0)


class Moldura(QObject):
    """Veste um diálogo que tem `_rolagem`. Quem herda monta o conteúdo."""

    def __init__(self, dialogo):
        super().__init__(dialogo)
        self.d = dialogo
        self.sombra = None

    def moldar(self, raiz, corpo):
        """Põe a rolagem dentro do painel e devolve a coluna dele, onde entra o rodapé."""
        d = self.d
        d.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        d.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        d.setStyleSheet(ESTILO)
        painel = QFrame()
        painel.setObjectName("PainelLancamento")
        raiz.removeWidget(d._rolagem)
        raiz.addWidget(painel)
        coluna = QVBoxLayout(painel)
        coluna.setContentsMargins(1, 1, 1, 1)
        coluna.setSpacing(0)
        coluna.addWidget(d._rolagem, 1)
        d._rolagem.viewport().setAutoFillBackground(False)
        corpo.setAutoFillBackground(False)
        self.entrada = QGraphicsOpacityEffect(painel)
        painel.setGraphicsEffect(self.entrada)
        self.entrada.setEnabled(False)
        self.aparecer = transicao(self, 180, self.entrada.setOpacity)
        self.aparecer.finished.connect(lambda: self.entrada.setEnabled(False))
        return coluna

    def mostrar(self):
        """A entrada suave e a sombra sobre a janela inteira."""
        if animar():
            self.entrada.setOpacity(0)
            self.entrada.setEnabled(True)
            self.aparecer.start()
        if self.d.parentWidget():
            janela = self.d.parentWidget().window()
            self.sombra = QWidget(janela)
            self.sombra.setStyleSheet("background: rgba(4, 6, 10, 177)")
            self.sombra.setGeometry(janela.rect())
            self.sombra.show()
            self.sombra.raise_()
            self.d.finished.connect(self._tirar_sombra)
            janela.installEventFilter(self)

    def _tirar_sombra(self):
        self.sombra.parentWidget().removeEventFilter(self)
        self.sombra.hide()
        self.sombra.deleteLater()
        self.sombra = None

    def eventFilter(self, obj, evento):
        if evento.type() == QEvent.Type.Resize and self.sombra and obj == self.sombra.parentWidget():
            self.sombra.setGeometry(obj.rect())
        return False
