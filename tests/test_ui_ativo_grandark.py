"""Novo investimento no tema Grandark: os mesmos campos e regras do clássico, com o cristal e a prévia."""

from datetime import date, timedelta

import pytest
from conftest import id_conta
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from meu_cofre import indicadores
from meu_cofre import investimentos as inv
from meu_cofre import metas
from meu_cofre.ui import tema
from meu_cofre.ui.ativo_grandark import SeletorTipo
from meu_cofre.ui.componentes import Segmentado
from meu_cofre.ui.dialogo_ativo import DialogoAtivo

HOJE = date(2026, 12, 22)


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    yield a
    tema.aplicar_tema(a, "claro")


@pytest.fixture
def abrir(app, conn, monkeypatch):
    monkeypatch.setenv("MEU_COFRE_SCREENSHOT", "1")
    if tema.modo_atual != "grandark":
        tema.aplicar_tema(app, "grandark")
    abertos = []

    def _abrir(ativo_id=None, pai=None):
        d = DialogoAtivo(conn, ativo_id, parent=pai, hoje=HOJE)
        abertos.append(d)
        d.show()
        d.activateWindow()
        app.processEvents()
        return d

    yield _abrir
    for d in abertos:
        d.close()
        d.deleteLater()


def _criado(conn):
    return inv.obter(conn, conn.execute("SELECT MAX(id) FROM ativos").fetchone()[0])


def test_cristal_acende_com_os_campos_obrigatorios(abrir):
    d = abrir()
    e = d.visual.engaste
    assert e.luz == pytest.approx(1 / 3) and "Digite a taxa" in e.previa[0]
    d.nome.setText("CDB")
    d.instituicao.setText("Inter")  # opcional: não conta
    assert e.luz == pytest.approx(2 / 3)
    d.taxa.setText("5000")  # o banco recusaria
    assert e.luz == pytest.approx(2 / 3) and e.detalhe == "Sem taxa ainda"
    d.taxa.setText("110")
    assert e.luz == 1 and e.detalhe == "110% do CDI"
    d.tipo.clicar("FII")
    assert e.luz == pytest.approx(2 / 3) and e.tipo == "fii"
    d.ticker.setText("HGLG11")
    assert e.luz == 1 and e.previa[1] == "registre a primeira compra"


def test_previa_usa_as_taxas_salvas_e_para_no_vencimento(conn, abrir):
    d = abrir()
    e = d.visual.engaste
    d.taxa.setText("100")
    assert e.previa[0] == "Sem taxas salvas para estimar" and not e.previa[1]
    d.visual.indices.clicar("Prefixado")
    d.taxa.setText("12,5")
    assert d.indexador_atual == "pre" and e.previa[1].startswith("R$ 1.12")
    indicadores.gravar(conn, {"cdi": [(HOJE - timedelta(days=1), 0.05)]})
    d.visual.indices.clicar("% do CDI")
    d.taxa.setText("100")
    assert e.previa[0] == "R$ 1.000 em 1 ano viram" and e.previa[1].startswith("≈ R$ 1.13")
    d.tem_vencimento.setChecked(True)
    d.vencimento.setDate(d.vencimento.date().addMonths(-6))
    assert e.previa[0] == "R$ 1.000 até 22/06/2027 viram" and e.previa[1].startswith("≈ R$ 1.06")


def test_cria_so_com_o_teclado(conn, abrir):
    d = abrir()
    assert d.nome.hasFocus()
    QTest.keyClicks(d.nome, "Tesouro IPCA+ 2032")
    d.tipo._botoes["Renda fixa"].setFocus()
    QTest.keyClick(d.tipo._botoes["Renda fixa"], Qt.Key.Key_Right)
    assert d.tipo.atual() == "Tesouro Direto" and d.indexador_atual == "selic"
    assert not d.visual.indices._botoes["% do CDI"].isVisible()
    QTest.keyClick(QApplication.focusWidget(), Qt.Key.Key_Tab)
    assert d.visual.indices.hasFocus()
    QTest.keyClick(d.visual.indices, Qt.Key.Key_Left)  # o CDI não vale aqui: fica na Selic
    assert d.indexador_atual == "selic"
    QTest.keyClick(d.visual.indices, Qt.Key.Key_Right)
    QTest.keyClick(d.visual.indices, Qt.Key.Key_Tab)
    assert d.taxa.hasFocus()
    QTest.keyClicks(d.taxa, "6,2")
    QTest.keyClick(d.taxa, Qt.Key.Key_Return)
    a = _criado(conn)
    assert (a.nome, a.tipo, a.indexador, a.taxa) == ("Tesouro IPCA+ 2032", "tesouro", "ipca", 6.2) and not d.isVisible()


def test_acao_erros_e_campos_sem_sobreposicao(conn, abrir):
    d = abrir()
    d.tipo.clicar("Ação")
    assert not d.salvar() and d.erro_nome.text() and d.erro_ticker.text() and d.ticker.hasFocus()
    QApplication.processEvents()
    fundo = d.nome.mapTo(d, d.nome.rect().bottomLeft()).y()
    assert d.instituicao.mapTo(d, d.instituicao.rect().topLeft()).y() > fundo + 20
    QTest.keyClicks(d.ticker, "petr4")
    d.nome.setText("Petrobras PN")
    assert d.salvar() and _criado(conn).ticker == "PETR4"


@pytest.mark.parametrize("largura", [560, 616, 819, 820, 900])
@pytest.mark.parametrize("tipo", ["Renda fixa", "Tesouro Direto", "Ação", "FII"])
def test_cabe_em_qualquer_largura(abrir, largura, tipo):
    d = abrir()
    d.tipo.clicar(tipo)
    d.resize(largura, 640)
    QApplication.processEvents()
    assert d.visual.engaste.estreito == (largura < 820)
    for w in (d.nome, d.instituicao, d.visual.engaste, *d.tipo._botoes.values()):
        x = w.mapTo(d, w.rect().topLeft()).x()
        assert x >= 0 and x + w.width() <= largura


def test_edita_dentro_da_familia_e_as_caixinhas(conn, abrir):
    acao = inv.criar(conn, HOJE, nome="Petrobras", tipo="acao", ticker="PETR4")
    d = abrir(acao)
    assert d.titulo.text() == "Editar investimento" and list(d.tipo._botoes) == ["Ação", "FII"]
    assert d.visual.engaste.luz == 1 and d.visual.engaste.previa == ("", "", "")
    d.nome.setText("Petrobras PN")
    assert d.salvar() and inv.obter(conn, acao).nome == "Petrobras PN"

    meta = metas.criar(conn, HOJE, nome="Viagem", valor_alvo_centavos=100_000, modo="mensal", mensal_centavos=10_000)
    metas.guardar(conn, meta, 10_000, id_conta(conn, "Inter"), HOJE)
    d = abrir(inv.ativo_caixinhas(conn).id)
    assert d.taxa.hasFocus() and not d.nome.isVisible() and not d.tipo.isVisible() and not d.vencimento.isVisible()
    assert d._rolagem.verticalScrollBar().maximum() == 0
    d.taxa.setText("95")
    assert d.salvar() and inv.ativo_caixinhas(conn).taxa == 95.0


def test_sombra_cobre_a_janela_e_sai_ao_fechar(app, abrir):
    janela = QWidget()
    janela.resize(700, 500)
    aba = QWidget(janela)
    janela.show()
    d = abrir(pai=aba)
    sombra = d.visual.sombra
    assert sombra.parentWidget() is janela and sombra.size() == janela.size()
    janela.resize(800, 500)
    app.processEvents()
    assert sombra.size() == janela.size()
    QTest.keyClick(d, Qt.Key.Key_Escape)
    assert d.visual.sombra is None and not d.isVisible()
    d.setParent(None)  # a janela some antes da limpeza


def test_outros_temas_seguem_no_classico(app, conn):
    tema.aplicar_tema(app, "claro")
    d = DialogoAtivo(conn, hoje=HOJE)
    assert d.visual is None and isinstance(d.tipo, Segmentado) and not isinstance(d.tipo, SeletorTipo) and d.width() == 520
