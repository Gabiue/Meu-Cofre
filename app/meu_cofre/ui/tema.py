"""Tema visual: tokens da direção visual (docs/design/direcao-visual.md) em um lugar só.

Tudo que é cor, tamanho de texto ou raio de canto mora aqui. Os componentes e a janela
só referenciam estas constantes (ou as propriedades do QSS global gerado por `gerar_qss`).
"""

from functools import cache
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

# --- Superfícies e texto (paleta "gelo e ardósia", 10/11/2026) ---------------------
FUNDO = "#eef2f4"
CARTAO = "#ffffff"
CARTAO_ELEVADO = "#f4f7f8"  # hover, diálogos
BORDA = "#dce3e7"
TEXTO = "#1f3038"
TEXTO_SECUNDARIO = "#5d6b72"
TEXTO_APAGADO = "#667479"  # >= 4.5:1 no branco
TEXTO_DESABILITADO = "#a9b4ba"

# --- Destaques de interface (os nomes VERDE* ficaram: é o destaque único, verde-petróleo) --
VERDE = "#0d7480"
VERDE_HOVER = "#0b6570"
VERDE_PRESSIONADO = "#095862"
VERDE_SUAVE = "rgba(13, 116, 128, 0.10)"  # fundo de pílulas e seleção
VERDE_SUAVE_BORDA = "rgba(13, 116, 128, 0.35)"
DOURADO = "#a16207"  # atenção e previsão
DOURADO_SUAVE = "rgba(161, 98, 7, 0.10)"
DOURADO_SUAVE_BORDA = "rgba(161, 98, 7, 0.40)"
VERMELHO = "#b93a2b"  # status "ruim"
VERMELHO_HOVER = "#a33224"
VERMELHO_SUAVE = "rgba(185, 58, 43, 0.10)"
VERMELHO_SUAVE_BORDA = "rgba(185, 58, 43, 0.40)"
TEXTO_SOBRE_VERDE = "#ffffff"  # texto em cima do botão primário (e do de perigo)

# --- Cores de gráfico com várias séries (ordem fixa; "Outros" sempre por último) --
# validadas no validador do dataviz sobre o branco (faixa de luz, croma, daltonismo, contraste)
SERIES = ["#008ca3", "#d0501f", "#3a5fd9", "#c27c00", "#c2407a"]
SERIE_OUTROS = "#8a979d"

# --- Botão principal: no claro é o verde-petróleo; no escuro, off-white (o verde fica pros dados) --
BOTAO_FUNDO, BOTAO_HOVER, BOTAO_PRESSIONADO, BOTAO_TEXTO = VERDE, VERDE_HOVER, VERDE_PRESSIONADO, TEXTO_SOBRE_VERDE

# --- Tema escuro "Meia-noite" (#57): preto azulado; texto de 6,3:1 a 15,8:1 nos cartões; séries validadas no
# dataviz sobre #0f1216. Só o que muda em relação ao claro; `usar_modo` troca os valores acima.
ESCURO = {
    "FUNDO": "#07080a", "CARTAO": "#0f1216", "CARTAO_ELEVADO": "#171b21", "BORDA": "#232a33",
    "TEXTO": "#e8ecf1", "TEXTO_SECUNDARIO": "#a3acb8", "TEXTO_APAGADO": "#8d97a4", "TEXTO_DESABILITADO": "#4a525c",
    "VERDE": "#3fb6c4", "VERDE_HOVER": "#55c2ce", "VERDE_PRESSIONADO": "#34a3b0",
    "VERDE_SUAVE": "rgba(63, 182, 196, 0.14)", "VERDE_SUAVE_BORDA": "rgba(63, 182, 196, 0.40)",
    "DOURADO": "#e0a83a", "DOURADO_SUAVE": "rgba(224, 168, 58, 0.12)", "DOURADO_SUAVE_BORDA": "rgba(224, 168, 58, 0.40)",
    "VERMELHO": "#f07a68", "VERMELHO_HOVER": "#f38d7d",
    "VERMELHO_SUAVE": "rgba(240, 122, 104, 0.12)", "VERMELHO_SUAVE_BORDA": "rgba(240, 122, 104, 0.40)",
    "TEXTO_SOBRE_VERDE": "#07080a",
    "SERIES": ["#1fa3b8", "#e0602c", "#5b7fe8", "#c28408", "#d4558c"], "SERIE_OUTROS": "#8d97a4",
    "BOTAO_FUNDO": "#e8ecf1", "BOTAO_HOVER": "#ffffff", "BOTAO_PRESSIONADO": "#cfd6de", "BOTAO_TEXTO": "#07080a",
    # o 1º cartão da carteira era da cor do fundo escuro: um ardósia mais claro (texto branco ainda > 10:1)
    "CORES_CARTAO": ["#2c3c44", "#0d6470", "#7a4f0e", "#34408a", "#6b2f4a", "#3d4f2a"],
}
LIMAO = "#e5ed7d"
MENTA = "#93d8bc"
GRANDARK = {
    **ESCURO,
    "FUNDO": "#101214", "CARTAO": "#191c1f", "CARTAO_ELEVADO": "#23272a", "BORDA": "#2b3033",
    "TEXTO": "#f4f2eb", "TEXTO_SECUNDARIO": "#bfc1c7", "TEXTO_APAGADO": "#a3a6ad",
    "VERDE": MENTA, "VERDE_HOVER": "#bcfadb", "VERDE_PRESSIONADO": "#7bdbb1",
    "VERDE_SUAVE": "rgba(156, 233, 196, 0.12)", "VERDE_SUAVE_BORDA": "rgba(156, 233, 196, 0.38)",
    "BOTAO_FUNDO": LIMAO, "BOTAO_HOVER": "#f0f6a1", "BOTAO_PRESSIONADO": "#dadd66",
}
MODOS = ("sistema", "claro", "escuro", "grandark")
modo_atual = "claro"  # "sistema" já resolvido


def usar_modo(escuro: bool) -> None:  # o CLARO (os valores definidos no módulo) é montado no fim do arquivo
    """Troca as cores do módulo. Quem lê `tema.X` na hora de pintar já acompanha; o QSS vem de `aplicar_tema`."""
    global modo_atual
    globals().update(ESCURO if escuro else CLARO)
    modo_atual = "escuro" if escuro else "claro"


# --- Cartões da carteira (aba Cartões): cor por cartão, na ordem de cadastro; texto branco >= 6,8:1 ----
# cores do próprio app, nunca as do banco (não imitar marca)
CORES_CARTAO = ["#1f3038", "#0d6470", "#7a4f0e", "#34408a", "#6b2f4a", "#3d4f2a"]

# --- Forma e ritmo (grade de 8px) ----------------------------------------------------
ESPACO = 8
RAIO_CARTAO = 8
PADDING_CARTAO = 20

# --- Tipografia (px) -----------------------------------------------------------------
FAMILIAS_PREFERIDAS = ("IBM Plex Sans", "Inter", "Noto Sans", "Segoe UI")
PX_TEXTO = 14
PX_TITULO_CARTAO = 11
PX_RODAPE = 12
PX_NUMERO = 26
PX_NUMERO_HEROI = 40  # o "Livre até o fim do mês", a resposta da tela inicial
PX_MARCA = 22
PX_TITULO_DIALOGO = 18
PX_VALOR = 22


# um arquivo por peso: do arquivo variável o Qt só enxerga o Regular, e negrito/seminegrito somem (OFL)
FONTES_EMBUTIDAS = [
    Path(__file__).with_name("fontes") / f"IBMPlexSans-{peso}.ttf" for peso in ("Regular", "Medium", "SemiBold", "Bold")
]


@cache
def _fonte_embutida_carregada() -> bool:
    return all(QFontDatabase.addApplicationFont(str(f)) != -1 for f in FONTES_EMBUTIDAS)  # uma vez por processo


def familia_da_fonte() -> str:
    """A fonte embutida (a mesma cara e as mesmas medidas em Linux e Windows); sem ela, a primeira preferida instalada."""
    if _fonte_embutida_carregada():
        return "IBM Plex Sans"
    instaladas = set(QFontDatabase.families())
    for familia in FAMILIAS_PREFERIDAS:
        if familia in instaladas:
            return familia
    return QApplication.font().family()


def fonte_base(familia: str) -> QFont:
    """Fonte do app: tamanho em px e algarismos tabulares quando o Qt suporta."""
    fonte = QFont(familia)
    fonte.setPixelSize(PX_TEXTO)
    if hasattr(QFont, "Tag"):  # Qt 6.7+
        fonte.setFeature(QFont.Tag("tnum"), 1)
    return fonte


def gerar_qss(familia: str) -> str:
    """QSS global. Componentes se diferenciam por objectName e pela propriedade `variante`."""
    return f"""
* {{ font-family: "{familia}"; color: {TEXTO}; }}
QMainWindow, QScrollArea, #Conteudo {{ background: {FUNDO}; }}
QLabel {{ background: transparent; }}
QToolTip {{ background: {CARTAO_ELEVADO}; color: {TEXTO}; border: 1px solid {BORDA}; padding: 4px 8px; }}

/* Cabeçalho da janela */
#Cabecalho {{ background: {CARTAO}; border-bottom: 1px solid {BORDA}; }}
#Marca {{ font-size: {PX_MARCA}px; font-weight: 700; }}

/* Cartão */
#Cartao {{ background: {CARTAO}; border: 1px solid {BORDA}; border-radius: {RAIO_CARTAO}px; }}
#CartaoTitulo {{ font-size: {PX_TEXTO + 2}px; font-weight: 600; color: {TEXTO}; }}
#CartaoSubtitulo {{ font-size: {PX_RODAPE}px; color: {TEXTO_APAGADO}; }}

/* Número em destaque */
#NumeroRotulo {{ font-size: {PX_RODAPE + 1}px; font-weight: 500; color: {TEXTO_SECUNDARIO}; }}
#NumeroValor {{ font-size: {PX_NUMERO}px; font-weight: 600; color: {TEXTO}; }}
#NumeroValor[destaque="true"] {{ color: {VERDE}; }}
#NumeroValor[heroi="true"] {{ font-size: {PX_NUMERO_HEROI}px; }}
#NumeroApoio {{ font-size: {PX_RODAPE}px; color: {TEXTO_APAGADO}; }}

/* Pílula */
#Pilula {{ font-size: {PX_RODAPE}px; font-weight: 600; padding: 0 10px; border-radius: 12px;
          background: {VERDE_SUAVE}; border: 1px solid {VERDE_SUAVE_BORDA}; color: {TEXTO}; }}
#Pilula[variante="neutra"] {{ background: transparent; border: none; padding: 0; color: {TEXTO_SECUNDARIO}; }}
#Pilula[variante="bom"] {{ background: {VERDE_SUAVE}; border: 1px solid {VERDE_SUAVE_BORDA}; color: {VERDE}; }}
#Pilula[variante="feito"] {{ background: transparent; border: none; padding: 0; color: {VERDE}; }}
#Pilula[variante="atencao"] {{ background: {DOURADO_SUAVE}; border: 1px solid {DOURADO_SUAVE_BORDA}; color: {DOURADO}; }}
#Pilula[variante="ruim"] {{ background: {VERMELHO_SUAVE}; border: 1px solid {VERMELHO_SUAVE_BORDA}; color: {VERMELHO}; }}
/* neutra e feito são texto simples, sem caixa: a pílula fica pro que pede atenção ou é resultado */
#Pilula[icone="true"] {{ padding-left: 27px; }} /* o ícone é desenhado em x = 9 (Pilula.paintEvent) */
#Pilula[icone="true"][variante="feito"], #Pilula[icone="true"][variante="neutra"] {{ padding-left: 18px; }} /* e em x = 0 */

/* Botões */
QPushButton#BotaoPrimario {{ background: {BOTAO_FUNDO}; color: {BOTAO_TEXTO}; border: 1px solid {BOTAO_FUNDO};
    border-radius: 6px; padding: 0 20px; min-height: 40px; font-size: {PX_TEXTO}px; font-weight: 700; }}
QPushButton#BotaoPrimario:hover {{ background: {BOTAO_HOVER}; border-color: {BOTAO_HOVER}; }}
QPushButton#BotaoPrimario:pressed {{ background: {BOTAO_PRESSIONADO}; }}
QPushButton#BotaoSecundario {{ background: transparent; color: {TEXTO}; border: 1px solid {BORDA};
    border-radius: 6px; padding: 0 20px; min-height: 40px; font-size: {PX_TEXTO}px; font-weight: 600; }}
QPushButton#BotaoSecundario:hover {{ background: {CARTAO_ELEVADO}; border-color: {TEXTO_APAGADO}; }}
QPushButton#BotaoSecundario:disabled {{ color: {TEXTO_DESABILITADO}; border-color: {BORDA}; background: transparent; }}
QPushButton:focus {{ outline: none; }}

/* Segmentado */
#Segmentado {{ background: {FUNDO}; border: 1px solid {BORDA}; border-radius: 8px; }}
#Segmentado:focus {{ border: 1px solid {VERDE}; }}
#SegmentadoOpcao {{ background: transparent; color: {TEXTO_SECUNDARIO}; border: none; border-radius: 6px;
    padding: 0 14px; min-height: 26px; font-size: {PX_RODAPE + 1}px; font-weight: 600; }}
#SegmentadoOpcao:hover {{ color: {TEXTO}; }}
#SegmentadoOpcao:checked {{ background: {CARTAO}; color: {TEXTO}; border: 1px solid {BORDA}; }}
#SegmentadoOpcao:disabled {{ color: {TEXTO_DESABILITADO}; }}
#SegmentadoOpcao:checked:disabled {{ background: {VERDE_SUAVE}; color: {TEXTO_DESABILITADO}; }}

/* Item de lançamento */
#ItemLancamento {{ background: transparent; border: none; border-radius: 6px; }}
#ItemLancamento:hover {{ background: {CARTAO_ELEVADO}; }}
#ItemMarcador {{ border-radius: 6px; font-size: 13px; font-weight: 600; }}
#ItemMarcador[tipo="entrada"] {{ background: {VERDE_SUAVE}; color: {VERDE}; }}
#ItemMarcador[tipo="saida"] {{ background: {CARTAO_ELEVADO}; border: 1px solid {BORDA}; color: {TEXTO_SECUNDARIO}; }}
#ItemMarcador[tipo="logo"] {{ background: {CARTAO}; border: 1px solid {BORDA}; }}
#ItemMarcador[tipo="foto"] {{ background: transparent; border: none; }}
#FotoMeta {{ background: {FUNDO}; border: 1px dashed {BORDA}; border-radius: 10px; color: {TEXTO_APAGADO};
    font-size: {PX_RODAPE}px; }}
#ItemMarcador[tipo="meta"] {{ background: {BORDA}; color: {DOURADO}; font-size: 14px; }}
#ItemMarcador[tipo="transferencia"] {{ background: {BORDA}; color: {TEXTO_SECUNDARIO}; font-size: 15px; }}
#ItemDescricao {{ font-size: {PX_TEXTO}px; font-weight: 600; color: {TEXTO}; }}
#ItemDetalhe {{ font-size: {PX_RODAPE}px; color: {TEXTO_APAGADO}; }}
#ItemValor {{ font-size: {PX_TEXTO}px; font-weight: 600; color: {TEXTO}; }}
#ItemData {{ font-size: {PX_RODAPE}px; color: {TEXTO_APAGADO}; }}

/* Navegação de mês */
QPushButton#BotaoMes {{ background: transparent; border: 1px solid {BORDA}; border-radius: 14px;
    min-width: 28px; max-width: 28px; min-height: 28px; max-height: 28px; font-size: 16px; font-weight: 700;
    color: {TEXTO_SECUNDARIO}; padding: 0; }}
QPushButton#BotaoMes:hover {{ background: {CARTAO_ELEVADO}; color: {TEXTO}; }}
QPushButton#BotaoMes:disabled {{ color: {BORDA}; border-color: {BORDA}; background: transparent; }}
#MesRotulo {{ font-size: {PX_TEXTO + 1}px; font-weight: 600; color: {TEXTO}; min-width: 150px; }}

/* Estado vazio (gráficos e lista) */
#VazioTitulo {{ font-size: {PX_TEXTO + 1}px; font-weight: 600; color: {TEXTO_SECUNDARIO}; }}
#VazioDica {{ font-size: {PX_RODAPE}px; color: {TEXTO_APAGADO}; }}

/* Legenda da rosca */
#LegendaNome {{ font-size: {PX_TEXTO}px; color: {TEXTO}; }}
#LegendaValor {{ font-size: {PX_TEXTO}px; font-weight: 600; color: {TEXTO}; }}
#LegendaPct {{ font-size: {PX_RODAPE}px; color: {TEXTO_APAGADO}; }}

/* Diálogo de lançamento */
#Dialogo {{ background: {CARTAO_ELEVADO}; border: 1px solid {BORDA}; }}
#Dialogo QScrollArea, #DialogoCorpo {{ background: transparent; }}
#DialogoTitulo {{ font-size: {PX_TITULO_DIALOGO}px; font-weight: 700; }}
#DialogoDetalhe {{ font-size: {PX_RODAPE}px; color: {TEXTO_SECUNDARIO}; }}
#CampoRotulo {{ font-size: {PX_RODAPE}px; font-weight: 600; color: {TEXTO_SECUNDARIO}; }}
#CampoDica {{ font-size: {PX_RODAPE}px; color: {VERDE}; }}
#CampoInfo {{ font-size: {PX_RODAPE + 1}px; color: {TEXTO_SECUNDARIO}; }}
#CampoErro {{ font-size: {PX_RODAPE}px; font-weight: 600; color: {VERMELHO}; }}
#AvisoSalvo {{ font-size: {PX_TEXTO}px; font-weight: 600; color: {VERDE}; }}
#ConfirmaTexto {{ font-size: {PX_TEXTO}px; font-weight: 600; color: {TEXTO}; }}
#Dialogo QLineEdit, #Dialogo QComboBox, #Dialogo QDateEdit, #FormPagamento QLineEdit, #FormPagamento QComboBox, #FormPagamento QDateEdit, #FormMeta QLineEdit, #FormMeta QComboBox, #FormMeta QDateEdit {{
    background: {FUNDO}; color: {TEXTO}; border: 1px solid {BORDA}; border-radius: 8px;
    padding: 0 12px; min-height: 38px; selection-background-color: {VERDE}; selection-color: {TEXTO_SOBRE_VERDE}; }}
#Dialogo QLineEdit:hover, #Dialogo QComboBox:hover, #Dialogo QDateEdit:hover, #FormPagamento QLineEdit:hover, #FormPagamento QComboBox:hover, #FormPagamento QDateEdit:hover, #FormMeta QLineEdit:hover, #FormMeta QComboBox:hover, #FormMeta QDateEdit:hover {{ border-color: {TEXTO_APAGADO}; }}
#Dialogo QLineEdit:focus, #Dialogo QComboBox:focus, #Dialogo QDateEdit:focus, #FormPagamento QLineEdit:focus, #FormPagamento QComboBox:focus, #FormPagamento QDateEdit:focus, #FormMeta QLineEdit:focus, #FormMeta QComboBox:focus, #FormMeta QDateEdit:focus {{ border-color: {VERDE}; }}
#Dialogo QLineEdit[erro="true"], #Dialogo QComboBox[erro="true"], #FormPagamento QLineEdit[erro="true"], #FormMeta QLineEdit[erro="true"] {{ border-color: {VERMELHO}; }}
#Dialogo QPlainTextEdit {{ background: {FUNDO}; color: {TEXTO}; border: 1px solid {BORDA}; border-radius: 8px;
    padding: 6px 10px; selection-background-color: {VERDE}; selection-color: {TEXTO_SOBRE_VERDE}; }}
#Dialogo QPlainTextEdit:focus {{ border-color: {VERDE}; }}
#Dialogo QLineEdit#CampoValor, #FormPagamento QLineEdit#CampoValor, #FormMeta QLineEdit#CampoValor {{ font-size: {PX_VALOR}px; font-weight: 700; min-height: 44px; }}
#Dialogo QComboBox::drop-down, #Dialogo QDateEdit::drop-down, #FormPagamento QComboBox::drop-down, #FormPagamento QDateEdit::drop-down, #FormMeta QComboBox::drop-down, #FormMeta QDateEdit::drop-down {{ width: 30px; border: none; background: transparent; }}
#Dialogo QComboBox::down-arrow, #Dialogo QDateEdit::down-arrow, #FormPagamento QComboBox::down-arrow, #FormPagamento QDateEdit::down-arrow, #FormMeta QComboBox::down-arrow, #FormMeta QDateEdit::down-arrow {{ image: none; width: 0; height: 0; }}
QComboBox QAbstractItemView, QListView#CompletarPopup {{
    background: {CARTAO_ELEVADO}; color: {TEXTO}; border: 1px solid {BORDA}; border-radius: 8px;
    padding: 4px; outline: none; selection-background-color: {VERDE_SUAVE}; selection-color: {VERDE}; }}
QComboBox QAbstractItemView::item, QListView#CompletarPopup::item {{ min-height: 30px; padding: 0 8px; border-radius: 6px; }}
QComboBox QAbstractItemView::item:selected, QListView#CompletarPopup::item:selected {{
    background: {VERDE_SUAVE}; color: {VERDE}; }}
QCalendarWidget QWidget {{ background: {CARTAO_ELEVADO}; color: {TEXTO}; }}
QCalendarWidget QToolButton {{ background: transparent; color: {TEXTO}; border: none; border-radius: 6px;
    padding: 4px 8px; font-weight: 600; }}
QCalendarWidget QToolButton:hover {{ background: {BORDA}; }}
QCalendarWidget QMenu {{ background: {CARTAO_ELEVADO}; border: 1px solid {BORDA}; }}
QCalendarWidget QSpinBox {{ background: {FUNDO}; border: 1px solid {BORDA}; border-radius: 6px; }}
QCalendarWidget QAbstractItemView:enabled {{ background: {CARTAO_ELEVADO}; color: {TEXTO};
    selection-background-color: {VERDE}; selection-color: {TEXTO_SOBRE_VERDE}; outline: none; }}
QCalendarWidget QAbstractItemView:disabled {{ color: {TEXTO_APAGADO}; }}
QPushButton#BotaoPerigo {{ background: {VERMELHO}; color: {TEXTO_SOBRE_VERDE}; border: 1px solid {VERMELHO};
    border-radius: 6px; padding: 0 20px; min-height: 40px; font-size: {PX_TEXTO}px; font-weight: 700; }}
QPushButton#BotaoPerigo:hover {{ background: {VERMELHO_HOVER}; border-color: {VERMELHO_HOVER}; }}
QPushButton#BotaoSecundario[perigo="true"] {{ color: {VERMELHO}; border-color: {VERMELHO_SUAVE_BORDA}; }}
QPushButton#BotaoSecundario[perigo="true"]:hover {{ background: {VERMELHO_SUAVE}; border-color: {VERMELHO}; }}

/* Janela "Contas e cartões" */
#Dialogo[tela="contas"] {{ background: {FUNDO}; }}
#ContaNome {{ font-size: {PX_TEXTO + 1}px; font-weight: 600; color: {TEXTO}; }}
#ContaNome[inativo="true"] {{ color: {TEXTO_APAGADO}; }}
#ContaDetalhe {{ font-size: {PX_RODAPE + 1}px; color: {TEXTO_SECUNDARIO}; }}
#ContaValor {{ font-size: {PX_TEXTO + 2}px; font-weight: 700; color: {TEXTO}; }}
#Separador {{ background: {BORDA}; border: none; }}
#FormCartao {{ background: {CARTAO_ELEVADO}; border: 1px solid {BORDA}; border-radius: 10px; }}
QPushButton#BotaoLink {{ background: transparent; border: none; padding: 6px 0; color: {TEXTO_SECUNDARIO};
    font-size: {PX_RODAPE + 1}px; font-weight: 600; }}
QPushButton#BotaoLink:hover {{ color: {TEXTO}; }}
QPushButton#BotaoSecundario[compacto="true"], QPushButton#BotaoPrimario[compacto="true"],
QPushButton#BotaoPerigo[compacto="true"] {{ min-height: 32px; padding: 0 14px; font-size: {PX_RODAPE + 1}px; border-radius: 8px; }}

/* Marcador (caixinha de marcar) */
QCheckBox#Marcador {{ spacing: 10px; font-size: {PX_TEXTO}px; font-weight: 600; color: {TEXTO}; }}
QCheckBox#Marcador:disabled {{ color: {TEXTO_DESABILITADO}; }}
QCheckBox#Marcador::indicator {{ width: 20px; height: 20px; border: 1px solid {TEXTO_APAGADO}; border-radius: 6px; background: {FUNDO}; }}
QCheckBox#Marcador::indicator:hover {{ border-color: {TEXTO_SECUNDARIO}; }}
QCheckBox#Marcador::indicator:checked {{ background: {VERDE}; border-color: {VERDE}; }}
QCheckBox#Marcador::indicator:disabled {{ border-color: {BORDA}; background: transparent; }}
QCheckBox#Marcador::indicator:checked:disabled {{ background: {BORDA}; border-color: {BORDA}; }}

/* Aba "Assinaturas/fixos" */
#GrupoNome {{ font-size: {PX_TITULO_CARTAO}px; font-weight: 600; color: {TEXTO_SECUNDARIO}; }}
#GrupoSubtotal {{ font-size: {PX_RODAPE + 1}px; font-weight: 600; color: {TEXTO_SECUNDARIO}; }}
#LinhaRecorrente {{ background: transparent; border: none; border-radius: 10px; }}
#LinhaRecorrente:hover {{ background: {CARTAO_ELEVADO}; }}
QToolButton#BotaoMenu {{ background: transparent; border: 1px solid transparent; border-radius: 6px;
    min-width: 32px; min-height: 32px; font-size: 18px; font-weight: 700; color: {TEXTO_SECUNDARIO}; }}
QToolButton#BotaoMenu:hover {{ background: {CARTAO_ELEVADO}; border-color: {BORDA}; color: {TEXTO}; }}
QToolButton#BotaoMenu::menu-indicator {{ image: none; width: 0; }}
QMenu {{ background: {CARTAO}; border: 1px solid {BORDA}; border-radius: 8px; padding: 4px; }}
QMenu::item {{ padding: 6px 24px 6px 12px; border-radius: 6px; color: {TEXTO}; }}
QMenu::item:selected {{ background: {CARTAO_ELEVADO}; }}
QMenu::item:disabled {{ color: {TEXTO_DESABILITADO}; background: transparent; }} /* ex.: "Mais prioridade" na 1ª meta */
QMenu::separator {{ height: 1px; background: {BORDA}; margin: 4px 6px; }}
QPushButton#BotaoAcao {{ background: transparent; border: 1px solid transparent; border-radius: 8px; padding: 0 12px;
    min-height: 30px; font-size: {PX_RODAPE + 1}px; font-weight: 600; color: {TEXTO_SECUNDARIO}; }}
QPushButton#BotaoAcao:hover {{ background: {CARTAO_ELEVADO}; border-color: {BORDA}; color: {TEXTO}; }}
QPushButton#BotaoAcao:disabled {{ color: {TEXTO_DESABILITADO}; background: transparent; border-color: transparent; }}
QPushButton#BotaoAcao[perigo="true"]:hover {{ background: {VERMELHO_SUAVE}; border-color: {VERMELHO_SUAVE_BORDA}; color: {VERMELHO}; }}
#RecorrenteNome {{ font-size: {PX_TEXTO + 1}px; font-weight: 600; color: {TEXTO}; }}
#RecorrenteNome[apagada="true"] {{ color: {TEXTO_APAGADO}; }}
#RecorrenteValor {{ font-size: {PX_TEXTO + 2}px; font-weight: 700; color: {TEXTO}; }}
#RecorrenteValor[apagada="true"] {{ color: {TEXTO_APAGADO}; }}

/* Aba "Cartões" */
#FormPagamento {{ background: {CARTAO_ELEVADO}; border: 1px solid {BORDA}; border-radius: 10px; }}
#FaturaCard {{ background: transparent; border: 1px solid {BORDA}; border-radius: 10px; }}
#FaturaCabecalho {{ background: transparent; border: none; border-radius: 10px; }}
#FaturaCabecalho:hover {{ background: {CARTAO_ELEVADO}; }}
#FaturaSeta {{ font-size: {PX_RODAPE + 1}px; color: {TEXTO_APAGADO}; }}
#FaturaNome {{ font-size: {PX_TEXTO + 1}px; font-weight: 600; color: {TEXTO}; }}
#FaturaNome[paga="true"] {{ color: {TEXTO_SECUNDARIO}; }}
#FaturaTotal {{ font-size: {PX_TEXTO + 2}px; font-weight: 700; color: {TEXTO}; }}
#FaturaTotal[paga="true"] {{ color: {TEXTO_SECUNDARIO}; }}
#CompraData {{ font-size: {PX_RODAPE}px; color: {TEXTO_APAGADO}; }}
#CompraDescricao {{ font-size: {PX_TEXTO}px; font-weight: 600; color: {TEXTO}; }}
#CompraDescricao[paga="true"] {{ color: {TEXTO_SECUNDARIO}; }}
#CompraValor {{ font-size: {PX_TEXTO}px; font-weight: 600; color: {TEXTO}; }}
#CompraValor[paga="true"] {{ color: {TEXTO_SECUNDARIO}; }}
#CompraPago {{ font-size: {PX_RODAPE}px; color: {TEXTO_APAGADO}; }}
#ParcelaTag {{ font-size: {PX_RODAPE}px; font-weight: 700; padding: 1px 8px; border-radius: 9px;
    background: {VERDE_SUAVE}; border: 1px solid {VERDE_SUAVE_BORDA}; color: {VERDE}; }}

/* Aba "Metas" */
#FormMeta {{ background: {CARTAO_ELEVADO}; border: 1px solid {BORDA}; border-radius: 10px; }}
#MetaCard {{ background: {CARTAO}; border: 1px solid {BORDA}; border-radius: {RAIO_CARTAO}px; }}
#MetaItem {{ background: transparent; border: 1px solid {BORDA}; border-radius: 8px; }}
#MetaItem:hover {{ background: {CARTAO_ELEVADO}; }}
#MetaItem[selecionada="true"] {{ border: 2px solid {VERDE}; background: {VERDE_SUAVE}; }}
#MetaAnel {{ font-size: {PX_VALOR}px; font-weight: 700; color: {TEXTO}; }}
QPushButton#NovaMeta {{ background: transparent; border: 1px dashed {TEXTO_APAGADO}; border-radius: 8px;
    min-height: 48px; font-size: {PX_TEXTO}px; font-weight: 600; color: {TEXTO_SECUNDARIO}; }}
QPushButton#NovaMeta:hover {{ background: {CARTAO_ELEVADO}; color: {TEXTO}; border-color: {TEXTO_SECUNDARIO}; }}
#MetaNome {{ font-size: {PX_TEXTO + 2}px; font-weight: 700; color: {TEXTO}; }}
#MetaNome[encerrada="true"] {{ color: {TEXTO_SECUNDARIO}; }}
#MetaPct {{ font-size: {PX_TEXTO}px; font-weight: 700; color: {TEXTO}; min-width: 40px; }}
#MetaGuardado {{ font-size: {PX_VALOR}px; font-weight: 700; color: {TEXTO}; }}
#MetaInfo {{ font-size: {PX_RODAPE + 1}px; color: {TEXTO_SECUNDARIO}; }}
#MetaDetalhe {{ font-size: {PX_RODAPE}px; color: {TEXTO_APAGADO}; }}
#ReservaTexto {{ font-size: {PX_TEXTO + 1}px; font-weight: 600; color: {TEXTO}; }}
#ReservaApoio {{ font-size: {PX_RODAPE + 1}px; color: {TEXTO_SECUNDARIO}; }}
#SimBloco {{ background: transparent; border: 1px solid {BORDA}; border-radius: 10px; }}
#SimTitulo {{ font-size: {PX_TITULO_CARTAO}px; font-weight: 600; color: {TEXTO_SECUNDARIO}; }}
#SimDestaque {{ font-size: {PX_VALOR}px; font-weight: 700; color: {TEXTO}; }}
#SimDetalhe {{ font-size: {PX_RODAPE + 1}px; color: {TEXTO_SECUNDARIO}; }}
#PreviaMeta {{ background: {FUNDO}; border: 1px solid {BORDA}; border-radius: 10px; }}
#PreviaDestaque {{ font-size: {PX_TEXTO + 2}px; font-weight: 700; color: {TEXTO}; }}
#PreviaDetalhe {{ font-size: {PX_RODAPE + 1}px; color: {TEXTO_SECUNDARIO}; }}

/* Aba "Investimentos" */
#AtivoCard {{ background: transparent; border: 1px solid {BORDA}; border-radius: 10px; }}
#LinhaInvestimento {{ background: transparent; border: none; border-bottom: 1px solid {BORDA}; border-radius: 0; }}
#LinhaInvestimento #AtivoCard {{ border: none; background: {CARTAO_ELEVADO}; border-radius: 8px; }}
#LinhaInvestimentoCabeca:hover {{ background: {CARTAO_ELEVADO}; }}
#AtivoNome {{ font-size: {PX_TEXTO + 2}px; font-weight: 700; color: {TEXTO}; }}
#AtivoNome[encerrado="true"] {{ color: {TEXTO_SECUNDARIO}; }}
#AtivoInstituicao {{ font-size: {PX_RODAPE + 1}px; color: {TEXTO_APAGADO}; }}
#AtivoValor {{ font-size: {PX_TEXTO + 3}px; font-weight: 700; color: {TEXTO}; }}
#AtivoValor[tom="positivo"] {{ color: {VERDE}; }}
#AtivoValor[tom="negativo"] {{ color: {VERMELHO}; }}
#AtivoTicker {{ font-size: {PX_TEXTO + 5}px; font-weight: 800; color: {TEXTO}; letter-spacing: 1px; }}
#AtivoTicker[encerrado="true"] {{ color: {TEXTO_SECUNDARIO}; }}
#SeloTaxas {{ font-size: {PX_RODAPE}px; color: {TEXTO_APAGADO}; }}

/* Barra de rolagem fina */
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {BORDA}; border-radius: 3px; min-height: 32px; }}
QScrollBar::handle:vertical:hover {{ background: {TEXTO_APAGADO}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {BORDA}; border-radius: 3px; min-width: 32px; }}
QScrollBar::handle:horizontal:hover {{ background: {TEXTO_APAGADO}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QStatusBar {{ background: {FUNDO}; color: {TEXTO_APAGADO}; font-size: {PX_RODAPE}px; }}
QStatusBar::item {{ border: none; }}
"""


def _paleta() -> QPalette:
    p = QPalette()
    for papel, cor in (
        (QPalette.ColorRole.Window, FUNDO),
        (QPalette.ColorRole.WindowText, TEXTO),
        (QPalette.ColorRole.Base, CARTAO),
        (QPalette.ColorRole.AlternateBase, CARTAO_ELEVADO),
        (QPalette.ColorRole.Text, TEXTO),
        (QPalette.ColorRole.Button, CARTAO),
        (QPalette.ColorRole.ButtonText, TEXTO),
        (QPalette.ColorRole.ToolTipBase, CARTAO_ELEVADO),
        (QPalette.ColorRole.ToolTipText, TEXTO),
        (QPalette.ColorRole.PlaceholderText, TEXTO_APAGADO),
        (QPalette.ColorRole.Highlight, VERDE),
        (QPalette.ColorRole.HighlightedText, TEXTO_SOBRE_VERDE),
        (QPalette.ColorRole.Link, VERDE),
    ):
        p.setColor(papel, QColor(cor))
    return p


def sistema_escuro(app: QApplication) -> bool:
    """O sistema (GNOME, KDE, Windows) está no modo escuro? Sem como saber, não."""
    return app.styleHints().colorScheme() == Qt.ColorScheme.Dark


def aplicar_tema(app: QApplication, modo: str = "claro") -> None:
    """Fusion + paleta + fonte + QSS global, no `modo` escolhido. Pode ser chamada de novo
    com o app aberto: troca o tema na hora (quem monta gráfico com cor precisa recarregar; a janela faz isso)."""
    global modo_atual
    if modo == "grandark":
        globals().update(GRANDARK)
        modo_atual = modo
    else:
        usar_modo(modo == "escuro" or (modo == "sistema" and sistema_escuro(app)))
    app.setStyle("Fusion")
    app.setPalette(_paleta())
    familia = familia_da_fonte()
    app.setFont(fonte_base(familia))
    app.setStyleSheet(gerar_qss(familia) + (_qss_grandark() if modo == "grandark" else ""))


CLARO = {nome: globals()[nome] for nome in ESCURO}  # os valores do módulo (o tema claro), pra voltar do escuro

def _qss_grandark() -> str:
    return f"""
#BarraGrandark {{ background: {CARTAO}; border: none; border-radius: 20px; }}
#MarcaGrandark {{ font-size: 16px; font-weight: 500; }}
#BarraGrandark QPushButton, #AcaoGrandark, #InicioGrandark #BotaoMes {{
    background: transparent; border: 1px solid transparent; border-radius: 14px; padding: 0 13px;
    min-height: 30px; color: {TEXTO_SECUNDARIO}; font-size: 14px; font-weight: 400;
}}
#BarraGrandark QPushButton:checked {{ background: #303327; color: {LIMAO}; }}
#BarraGrandark QPushButton:hover, #AcaoGrandark:hover, #InicioGrandark #BotaoMes:hover {{ background: {CARTAO_ELEVADO}; color: {TEXTO}; }}
#BarraGrandark QPushButton:focus, #AcaoGrandark:focus, #InicioGrandark QPushButton:focus {{
    border: 1px solid #69705b;
}}
#AcaoGrandark {{ min-width: 32px; max-width: 32px; padding: 0; }}
#InicioGrandark #BotaoMes {{ padding: 0; }}
#InicioGrandark #MesRotulo {{ font-size: 17px; font-weight: 500; min-width: 154px; }}
#InicioGrandark #BotaoPrimario {{ border-radius: 17px; min-height: 34px; font-size: 14px; font-weight: 500; padding: 0 16px; }}
#InicioGrandark #Cartao {{ background: #1c1e25; border: none; border-radius: 19px; }}
#InicioGrandark #Separador {{ background: transparent; }}
#InicioGrandark #CartaoTitulo {{ font-size: 20px; font-weight: 500; }}
#InicioGrandark #NumeroRotulo {{ color: #bbbbcf; font-size: 15px; font-weight: 400; }}
#InicioGrandark #NumeroValor {{ color: {TEXTO}; font-size: 22px; font-weight: 500; }}
#InicioGrandark #NumeroValor[heroi="true"] {{ font-size: 48px; }}
#InicioGrandark #Livre #NumeroRotulo {{ color: #daebe3; font-size: 17px; font-weight: 500; }}
#InicioGrandark #Livre #Pilula[variante="neutra"] {{ font-size: 16px; font-weight: 500; color: {MENTA}; }}
#InicioGrandark QPushButton[pendencias="true"] {{ padding: 0 7px; color: #b3c8bd; border: none; font-size: 13px; font-weight: 400; }}
#InicioGrandark QPushButton[pendencias="true"]:hover {{ background: {CARTAO_ELEVADO}; }}
#InicioGrandark #Segmentado {{ background: #131719; border-radius: 14px; border: 1px solid transparent; }}
#InicioGrandark #Segmentado:focus {{ border-color: {LIMAO}; }}
#InicioGrandark #SegmentadoOpcao {{ font-size: 13px; font-weight: 400; padding: 0 10px; }}
#InicioGrandark #SegmentadoOpcao:checked {{ color: {LIMAO}; background: #343a31; border: none; border-radius: 12px; }}
#InicioGrandark #ItemLancamento {{ border-radius: 0; border-bottom: 1px solid #2b3235; }}
#InicioGrandark #ItemMarcador {{ background: #303240; border: none; border-radius: 9px; }}
#InicioGrandark #ItemDescricao, #InicioGrandark #ItemValor {{ font-size: 15px; font-weight: 400; }}
#InicioGrandark #ItemValor[entrada="true"] {{ color: {MENTA}; }}
#InicioGrandark #ItemData {{ color: {TEXTO_APAGADO}; font-size: 13px; }}

#AssinaturasGrandark #TituloCiclos {{ font-size: 27px; font-weight: 500; }}
#AssinaturasGrandark #ContagemCiclos {{ font-size: 15px; font-weight: 500; color: {LIMAO}; }}
#AssinaturasGrandark #Cartao {{ background: #1c1e25; border: none; border-radius: 19px; }}
#AssinaturasGrandark #CartaoTitulo {{ font-size: 20px; font-weight: 500; }}
#AssinaturasGrandark #Segmentado {{ background: #131719; border-radius: 15px; border: 1px solid transparent; }}
#AssinaturasGrandark #Segmentado:focus {{ border-color: {LIMAO}; }}
#AssinaturasGrandark #SegmentadoOpcao {{ font-size: 14px; font-weight: 400; padding: 0 15px; }}
#AssinaturasGrandark #SegmentadoOpcao:checked {{ color: {LIMAO}; background: #343a31; border: none; border-radius: 12px; }}
#AssinaturasGrandark #GrupoNome {{ font-size: 14px; color: #bcbdd0; font-weight: 500; }}
#AssinaturasGrandark #GrupoSubtotal, #AssinaturasGrandark #ItemDetalhe {{ font-size: 13px; color: #9fa3b5; font-weight: 400; }}
#AssinaturasGrandark #LinhaRecorrente {{ border-radius: 0; border-bottom: 1px solid #30323c; }}
#AssinaturasGrandark #LinhaRecorrente:hover {{ background: #242732; }}
#AssinaturasGrandark #ItemMarcador {{ background: #2d303d; border: none; border-radius: 9px; }}
#AssinaturasGrandark #RecorrenteNome, #AssinaturasGrandark #RecorrenteValor {{ font-size: 16px; font-weight: 500; }}
#AssinaturasGrandark #RecorrenteValor[entrada="true"] {{ color: {MENTA}; }}
#AssinaturasGrandark #Pilula {{ font-size: 14px; font-weight: 400; }}
#AssinaturasGrandark #Pilula[amanha="true"] {{ color: {LIMAO}; }}
#AssinaturasGrandark #Pilula[pausada="true"] {{ background: transparent; color: #d2b3ee; border: none; }}
#AssinaturasGrandark #Marcador::indicator:checked {{ background: {LIMAO}; border-color: {LIMAO}; }}
#AssinaturasGrandark #TopoCiclos QPushButton {{ font-size: 14px; font-weight: 500; padding: 0 16px; min-height: 34px; border-radius: 17px; }}
#AssinaturasGrandark #TopoCiclos #BotaoLink {{ background: {LIMAO}; color: {BOTAO_TEXTO}; border: 1px solid {LIMAO}; }}
#AssinaturasGrandark #TopoCiclos #BotaoLink:hover {{ background: {BOTAO_HOVER}; }}
#AssinaturasGrandark #TopoCiclos #BotaoSecundario {{ background: #1d2027; border: none; }}
#AssinaturasGrandark #TopoCiclos QPushButton:focus {{ border: 1px solid {MENTA}; }}
#AssinaturasGrandark #TopoCiclos QPushButton:disabled {{ background: #343a31; color: #acb39d; border: none; }}

#CartoesGrandark #TituloCiclos {{ font-size: 27px; font-weight: 500; }}
#CartoesGrandark #Cartao, #CartoesGrandark #FormPagamento {{ background: #1c1e25; border: none; border-radius: 19px; }}
#CartoesGrandark #CartaoTitulo, #CartoesGrandark #FormPagamento #NumeroRotulo {{ font-size: 20px; font-weight: 500; color: {TEXTO}; }}
#CartoesGrandark #Segmentado {{ background: #131719; border-radius: 15px; border: 1px solid transparent; }}
#CartoesGrandark #Segmentado:focus {{ border-color: {LIMAO}; }}
#CartoesGrandark #SegmentadoOpcao {{ font-size: 14px; font-weight: 400; padding: 0 15px; }}
#CartoesGrandark #SegmentadoOpcao:checked {{ color: {LIMAO}; background: #343a31; border: none; border-radius: 12px; }}
#CartoesGrandark #FaturaCard {{ border: none; }}
#CartoesGrandark #Separador {{ background: transparent; }}
#CartoesGrandark #LinhaCompra {{ border-radius: 0; border-top: 1px solid #30323c; }}
#CartoesGrandark #ItemMarcador {{ background: #2d303d; border: none; border-radius: 9px; }}
#CartoesGrandark #CompraData, #CartoesGrandark #ItemDetalhe {{ font-size: 14px; font-weight: 400; color: #9fa3b5; }}
#CartoesGrandark #CompraDescricao, #CartoesGrandark #CompraValor {{ font-size: 16px; font-weight: 500; color: {TEXTO}; }}
#CartoesGrandark #ParcelaTag {{ background: #2d303d; color: #c5bbf1; border: none; font-size: 13px; font-weight: 400; }}
#CartoesGrandark #CampoRotulo {{ font-size: 14px; font-weight: 400; color: #9fa3b5; }}
#CartoesGrandark #ConfirmaTexto {{ font-size: 15px; font-weight: 400; }}
#CartoesGrandark #FormPagamento QLineEdit, #CartoesGrandark #FormPagamento QComboBox, #CartoesGrandark #FormPagamento QDateEdit {{
    background: #131719; border: 1px solid transparent; border-radius: 10px; min-height: 38px; font-size: 15px; font-weight: 400;
}}
#CartoesGrandark #FormPagamento QLineEdit:focus, #CartoesGrandark #FormPagamento QComboBox:focus, #CartoesGrandark #FormPagamento QDateEdit:focus {{ border-color: {LIMAO}; }}
#CartoesGrandark #FormPagamento QLineEdit[erro="true"] {{ border-color: {VERMELHO}; }}
#CartoesGrandark QPushButton#BotaoPrimario, #CartoesGrandark QPushButton#BotaoSecundario, #CartoesGrandark QPushButton#BotaoPerigo {{
    font-size: 14px; font-weight: 500; padding: 0 16px; min-height: 34px; border-radius: 17px;
}}
#CartoesGrandark QPushButton#BotaoSecundario {{ background: #2d303d; border: 1px solid transparent; }}
#CartoesGrandark QPushButton#BotaoPrimario:focus, #CartoesGrandark QPushButton#BotaoSecundario:focus, #CartoesGrandark QPushButton#BotaoPerigo:focus {{ border: 1px solid {MENTA}; }}
#CartoesGrandark QPushButton#BotaoLink {{ font-size: 14px; font-weight: 500; color: {TEXTO}; background: transparent; border: 1px solid transparent; border-radius: 9px; padding: 0 8px; min-height: 28px; }}
#CartoesGrandark QPushButton#BotaoLink:hover {{ color: {LIMAO}; }}
#CartoesGrandark QPushButton#BotaoLink:focus {{ border-color: {LIMAO}; }}

#MetasGrandark #TituloCiclos {{ font-size: 27px; font-weight: 500; }}
#MetasGrandark #TotalGuardado {{ font-size: 15px; font-weight: 500; color: {MENTA}; }}
#MetasGrandark #MetaGrandark {{ background: transparent; border: none; }}
#MetasGrandark #MetaHeroi {{ background: #232633; border: none; border-radius: 19px; }}
#MetasGrandark #MetaNome {{ font-size: 17px; font-weight: 500; color: #daebe3; }}
#MetasGrandark #MetaDescricao {{ font-size: 13px; color: #9fa3b5; }}
#MetasGrandark #MetaRotulo {{ font-size: 15px; color: #bcbdd0; }}
#MetasGrandark #MetaValor {{ font-size: 44px; font-weight: 500; color: {TEXTO}; }}
#MetasGrandark #MetaValor[longo="true"] {{ font-size: 34px; }}
#MetasGrandark #MetaLinha {{ font-size: 14px; }}
#MetasGrandark #MetaLinha[principal="true"] {{ font-size: 15px; }}
#MetasGrandark #Cartao, #MetasGrandark #FormMeta {{ background: #1c1e25; border: none; border-radius: 19px; }}
#MetasGrandark #Cartao #FormMeta {{ background: transparent; border-radius: 0; }}
#MetasGrandark #CartaoTitulo, #MetasGrandark #FormMeta #NumeroRotulo {{ font-size: 20px; font-weight: 500; color: {TEXTO}; }}
#MetasGrandark #CartaoSubtitulo, #MetasGrandark #CampoDica, #MetasGrandark #GrupoNome {{ font-size: 13px; font-weight: 400; color: #9fa3b5; }}
#MetasGrandark #CampoRotulo {{ font-size: 14px; font-weight: 400; color: #9fa3b5; }}
#MetasGrandark #ReservaTexto {{ font-size: 16px; font-weight: 500; }}
#MetasGrandark #ReservaApoio, #MetasGrandark #SimDetalhe {{ font-size: 14px; color: #bcbdd0; }}
#MetasGrandark #SimBloco {{ border: none; border-top: 1px solid #30323c; border-radius: 0; }}
#MetasGrandark #SimTitulo {{ font-size: 14px; font-weight: 400; color: #bcbdd0; }}
#MetasGrandark #SimDestaque {{ font-size: 20px; font-weight: 500; }}
#MetasGrandark #FormMeta QLineEdit, #MetasGrandark #FormMeta QComboBox, #MetasGrandark #FormMeta QDateEdit {{
    background: #131719; border: 1px solid transparent; border-radius: 10px; min-height: 38px; font-size: 15px; font-weight: 400;
}}
#MetasGrandark #FormMeta QLineEdit:focus, #MetasGrandark #FormMeta QComboBox:focus, #MetasGrandark #FormMeta QDateEdit:focus {{ border-color: {LIMAO}; }}
#MetasGrandark #FormMeta QLineEdit[erro="true"] {{ border-color: {VERMELHO}; }}
#MetasGrandark QPushButton#BotaoPrimario, #MetasGrandark QPushButton#BotaoSecundario {{
    font-size: 14px; font-weight: 500; padding: 0 16px; min-height: 34px; border-radius: 17px;
}}
#MetasGrandark QPushButton#BotaoSecundario, #MetasGrandark QPushButton#BotaoPrimario[discreto="true"] {{ background: #2d303d; color: {TEXTO}; border: 1px solid transparent; }}
#MetasGrandark QPushButton#BotaoSecundario:hover, #MetasGrandark QPushButton#BotaoPrimario[discreto="true"]:hover {{ background: #383c4b; }}
#MetasGrandark QPushButton#BotaoSecundario:disabled {{ color: #7d8193; }}
#MetasGrandark QPushButton#BotaoPrimario:focus, #MetasGrandark QPushButton#BotaoSecundario:focus {{ border: 1px solid {MENTA}; }}
#MetasGrandark #BotaoMenu:focus {{ border: 1px solid {MENTA}; }}
#MetasGrandark QPushButton#NovaMeta, #MetasGrandark QPushButton#BotaoLink {{
    font-size: 14px; font-weight: 500; color: {TEXTO}; background: transparent; border: 1px solid transparent; border-radius: 9px; padding: 0 8px; min-height: 28px;
}}
#MetasGrandark QPushButton#BotaoLink {{ color: #9fa3b5; }}
#MetasGrandark QPushButton#NovaMeta:hover, #MetasGrandark QPushButton#BotaoLink:hover {{ color: {LIMAO}; }}
#MetasGrandark QPushButton#NovaMeta[principal="true"] {{ background: {LIMAO}; color: {BOTAO_TEXTO}; border-radius: 17px; min-height: 34px; padding: 0 16px; }}
#MetasGrandark QPushButton#NovaMeta[principal="true"]:hover {{ background: {BOTAO_HOVER}; }}
#MetasGrandark QPushButton#NovaMeta:focus, #MetasGrandark QPushButton#BotaoLink:focus {{ border-color: {LIMAO}; }}

#InvestimentosGrandark #TituloCiclos {{ font-size: 27px; font-weight: 500; }}
#InvestimentosGrandark #Cartao, #InvestimentosGrandark #FormMeta {{ background: #1c1e25; border: none; border-radius: 19px; }}
#InvestimentosGrandark #CartaoTitulo {{ font-size: 20px; font-weight: 500; color: {TEXTO}; }}
#InvestimentosGrandark #GrupoNome, #InvestimentosGrandark #CampoDica, #InvestimentosGrandark #ItemDetalhe, #InvestimentosGrandark #AtivoInstituicao {{
    font-size: 13px; font-weight: 400; color: #9fa3b5;
}}
#InvestimentosGrandark #CampoRotulo, #InvestimentosGrandark #NumeroRotulo {{ font-size: 14px; font-weight: 400; color: #9fa3b5; }}
#InvestimentosGrandark #LinhaInvestimento {{ border: none; border-radius: 12px; }}
#InvestimentosGrandark #LinhaInvestimento[aberta="true"] {{ background: #2a2f2c; }}
#InvestimentosGrandark #LinhaInvestimento #AtivoCard {{ background: transparent; }}
#InvestimentosGrandark #AtivoNome, #InvestimentosGrandark #AtivoTicker {{ font-size: 16px; font-weight: 500; letter-spacing: 0; }}
#InvestimentosGrandark #AtivoValor {{ font-size: 16px; font-weight: 500; }}
#InvestimentosGrandark #AtivoCard #FormMeta {{ background: #1c1e25; border-radius: 12px; }}
#InvestimentosGrandark #FormMeta #NumeroRotulo {{ font-size: 16px; font-weight: 500; color: {TEXTO}; }}
#InvestimentosGrandark #FormMeta QLineEdit, #InvestimentosGrandark #FormMeta QComboBox, #InvestimentosGrandark #FormMeta QDateEdit {{
    background: #131719; border: 1px solid transparent; border-radius: 10px; min-height: 38px; font-size: 15px; font-weight: 400;
}}
#InvestimentosGrandark #FormMeta QLineEdit:focus, #InvestimentosGrandark #FormMeta QComboBox:focus, #InvestimentosGrandark #FormMeta QDateEdit:focus {{ border-color: {LIMAO}; }}
#InvestimentosGrandark #FormMeta QLineEdit[erro="true"] {{ border-color: {VERMELHO}; }}
#InvestimentosGrandark QPushButton#BotaoPrimario, #InvestimentosGrandark QPushButton#BotaoSecundario, #InvestimentosGrandark QPushButton#BotaoPerigo {{
    font-size: 14px; font-weight: 500; padding: 0 16px; min-height: 34px; border-radius: 17px;
}}
#InvestimentosGrandark QPushButton#BotaoSecundario, #InvestimentosGrandark QPushButton#BotaoPrimario[discreto="true"] {{ background: #2d303d; color: {TEXTO}; border: 1px solid transparent; }}
#InvestimentosGrandark #AtivoCard QPushButton#BotaoSecundario, #InvestimentosGrandark #AtivoCard QPushButton#BotaoPrimario[discreto="true"] {{ background: #3a4038; }}
#InvestimentosGrandark QPushButton#BotaoSecundario:hover, #InvestimentosGrandark QPushButton#BotaoPrimario[discreto="true"]:hover {{ background: #383c4b; }}
#InvestimentosGrandark #AtivoCard QPushButton#BotaoSecundario:hover, #InvestimentosGrandark #AtivoCard QPushButton#BotaoPrimario[discreto="true"]:hover {{ background: #4a5147; }}
#InvestimentosGrandark QPushButton#BotaoSecundario:disabled {{ color: #7d8193; }}
#InvestimentosGrandark QPushButton#BotaoPrimario:focus, #InvestimentosGrandark QPushButton#BotaoSecundario:focus, #InvestimentosGrandark QPushButton#BotaoPerigo:focus, #InvestimentosGrandark #BotaoMenu:focus {{ border: 1px solid {MENTA}; }}
#InvestimentosGrandark QPushButton#BotaoLink {{
    font-size: 14px; font-weight: 500; color: {TEXTO}; background: transparent; border: 1px solid transparent; border-radius: 9px; padding: 0 8px; min-height: 28px;
}}
#InvestimentosGrandark QPushButton#BotaoLink:hover {{ color: {LIMAO}; }}
#InvestimentosGrandark QPushButton#BotaoLink:focus {{ border-color: {LIMAO}; }}
"""
