"""Aba "Investimentos" no tema Grandark: a mira, o cartão que troca, a lista compacta e a troca de tema. Offscreen."""

from datetime import date, timedelta

import pytest
from conftest import id_conta
from PySide6.QtCore import QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from meu_cofre import cotacoes, indicadores
from meu_cofre import investimentos as inv
from meu_cofre import renda_variavel as rv
from meu_cofre.ui import mira, tema
from meu_cofre.ui.aba_investimentos import LinhaCompacta, LinhaInvestimento
from meu_cofre.ui.janela import JanelaPrincipal
from meu_cofre.ui.mira import APORTE, PATRIMONIO, PREVISAO, PROVENTOS, RENDIMENTO, TIPOS, TituloGrupo

HOJE = date(2026, 12, 22)


@pytest.fixture
def carteira(conn):
    """CDB de R$ 6.000 (R$ 1.000 neste mês) e 100 ações compradas a R$ 30 e cotadas a R$ 20, com um dividendo."""
    dias = [date(2026, 1, 1) + timedelta(days=k) for k in range((HOJE - date(2026, 1, 1)).days)]
    indicadores.gravar(conn, {"cdi": [(d, 0.04) for d in dias if inv.dia_util(d)]})
    inter = id_conta(conn, "Inter")
    cdb = inv.criar(conn, HOJE, nome="CDB Inter", tipo="renda_fixa", indexador="cdi", taxa=100.0)
    inv.aportar(conn, cdb, 500_000, inter, date(2026, 8, 3))
    inv.aportar(conn, cdb, 100_000, inter, date(2026, 12, 1))
    acao = inv.criar(conn, HOJE, nome="PETR4", tipo="acao", ticker="PETR4")
    rv.comprar(conn, acao, date(2026, 10, 5), 100, 3_000, conta_id=inter)
    rv.registrar_provento(conn, acao, "dividendo", date(2026, 11, 20), 4_500)
    cotacoes.gravar(conn, {"PETR4": cotacoes.Dados(2_000, date(2026, 12, 21), [], [])})
    inv.definir_meta_aporte(conn, 150_000)
    return cdb, acao


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    yield a
    tema.aplicar_tema(a, "claro")


@pytest.fixture
def abrir(app, conn, monkeypatch):
    monkeypatch.setenv("MEU_COFRE_SCREENSHOT", "1")
    janelas = []

    def _abrir(largura=1440):
        if tema.modo_atual != "grandark":
            tema.aplicar_tema(app, "grandark")
        j = JanelaPrincipal(conn, hoje=HOJE)
        janelas.append(j)
        j.resize(largura, 900)
        j.show()
        j.mostrar_aba("investimentos")
        app.processEvents()
        return j

    yield _abrir
    for j in janelas:
        j.close()
        j.deleteLater()
        app.sendPostedEvents(j, QEvent.Type.DeferredDelete)  # janelas acumuladas deixam a troca de tema lenta


def _textos(aba):
    return [(w.valor, w.apoio) for w in aba.mira.widgets]


def test_widgets_resumem_a_carteira(conn, carteira, abrir):
    aba = abrir().aba_investimentos
    total = inv.patrimonio(conn, HOJE)["total"]
    textos = _textos(aba)
    assert aba.mira.isVisible() and not aba._resumo.isVisible() and not aba._cartao_grafico.isVisible()
    assert textos[TIPOS][0] == "2 tipos" and textos[TIPOS][1].startswith("Renda fixa é 7")
    assert textos[APORTE] == ("R$ 1.000,00", "de R$ 1.500")
    assert textos[RENDIMENTO][1] == "100% do CDI no ano"
    assert textos[PROVENTOS] == ("R$ 45,00", "recebidos em 2026")
    dados = aba._dados
    assert dados.total == total == sum(c for _t, _n, c in dados.fatias) == dados.meses[-1].patrimonio
    assert not dados.alerta and dados.nota.startswith("Taxas de 21/12 · cotações de 21/12")


def test_clicar_num_widget_troca_o_cartao(carteira, abrir):
    aba = abrir().aba_investimentos
    assert aba.detalhe.assunto == PATRIMONIO and aba.mira._olhar.currentValue().x() < 0
    for assunto, valor in ((TIPOS, None), (APORTE, "R$ 1.000,00"), (RENDIMENTO, None), (PROVENTOS, "R$ 45,00"), (PREVISAO, None)):
        QTest.mouseClick(aba.mira.widgets[assunto], Qt.MouseButton.LeftButton)
        assert aba.detalhe.assunto == assunto and [w.isChecked() for w in aba.mira.widgets].count(True) == 1
        assert valor is None or aba.detalhe.cabecalho()[0] == valor
        assert aba.detalhe.accessibleName().startswith(mira.ASSUNTOS[assunto][0]) and aba.detalhe.accessibleDescription()
        assert aba.detalhe.botao_meta.isVisible() == (assunto in (APORTE, PREVISAO))
        aba.detalhe.grab()
    assert aba.mira._olhar.currentValue().x() > 0  # a previsão fica à direita
    aba.recarregar()
    assert aba.detalhe.assunto == PREVISAO and aba.mira.widgets[PREVISAO].isChecked()


def test_previsao_soma_as_parcelas(conn, carteira, abrir):
    aba = abrir().aba_investimentos
    parcelas = mira._conta(aba._dados)
    assert sum(v for _n, _a, v, _c in parcelas) == inv.previsao_fim_do_ano(conn, HOJE)["total"]
    assert ("Aportes planejados", 50_000) in [(n, v) for n, _a, v, _c in parcelas]
    inv.definir_meta_aporte(conn, None)
    aba.recarregar()
    assert "Aportes planejados" not in [n for n, *_r in mira._conta(aba._dados)]
    assert aba.detalhe.botao_meta.text() == "Definir meta" and _textos(aba)[APORTE][1] == "sem meta definida"


def test_setas_do_teclado_passam_pelos_widgets(carteira, abrir):
    janela = abrir()
    aba = janela.aba_investimentos
    janela.activateWindow()
    aba.mira.widgets[PATRIMONIO].setFocus()
    QTest.keyClick(aba.mira.widgets[PATRIMONIO], Qt.Key.Key_Down)
    assert aba.detalhe.assunto == TIPOS and aba.mira.widgets[TIPOS].hasFocus()


def test_lista_abre_pelo_teclado_e_grava(conn, carteira, abrir):
    janela, (cdb, acao) = abrir(), carteira
    aba = janela.aba_investimentos
    janela.activateWindow()
    linha = aba._linha(cdb)
    assert isinstance(linha, LinhaCompacta) and not linha.aberta and len(aba.findChildren(TituloGrupo)) == 2
    linha.focar()
    QTest.keyClick(linha._cabeca, Qt.Key.Key_Space)
    assert linha.aberta and linha._cabeca.isChecked() and linha.cartao.botao_menu.isVisible()
    assert not linha.cartao.nome.isVisible()  # o nome já está na linha
    linha.cartao.botao_aportar.click()
    linha.cartao.form.valor.setText("0")
    assert not linha.cartao.form.confirmar() and linha.cartao.form.erro.text()
    linha.cartao.form.valor.setText("500,00")
    linha.cartao.form.confirmar()
    assert _textos(aba)[APORTE][0] == "R$ 1.500,00" and aba.detalhe._dados.progresso.situacao == "batida"
    assert aba._linha(cdb).aberta and aba._linha(cdb)._cabeca.hasFocus()  # a lista foi refeita
    QApplication.processEvents()  # o Qt só mostra as linhas novas na volta do laço de eventos
    aba.alternar_linha(acao)
    aba.cartao_da_acao(acao).botao_vender.click()
    assert aba.cartao_da_acao(acao).form.isVisible()


def test_sem_cotacao_avisa_e_soma_pelo_custo(conn, carteira, abrir):
    nova = inv.criar(conn, HOJE, nome="XPTO3", tipo="acao", ticker="XPTO3")
    rv.comprar(conn, nova, date(2026, 12, 2), 10, 5_000)
    aba = abrir().aba_investimentos
    d = aba._dados
    assert d.alerta and d.nota == "1 investimento sem cotação, somado pelo custo"
    assert sum(c for _t, _n, c in d.fatias) == d.total == inv.patrimonio(conn, HOJE)["total"]
    assert "XPTO3" not in [n for n, _v in d.ganhos]
    aba.definir_status({"sem_rede": True})
    assert aba._dados.nota == d.nota  # a lacuna continua à vista


@pytest.mark.parametrize("largura", [640, 940, 1100, 1440, 1920])
def test_sem_investimentos_e_larguras(conn, abrir, largura):
    aba = abrir(largura).aba_investimentos
    assert _textos(aba)[TIPOS] == ("0 tipos", "nada aplicado ainda") and aba._vazio.isVisible() and aba.botao_novo.isVisible()
    assert aba.horizontalScrollBar().maximum() == 0
    for w in aba.mira.widgets:
        w.click()
        aba.grab()
        assert aba.mira.rect().contains(w.geometry())
        assert not any(w.geometry().intersects(o.geometry()) for o in aba.mira.widgets if o is not w)


def test_porcentagem_nao_arredonda_para_o_todo():
    assert [mira._pct(p, 10_000) for p in (1, 4_300, 9_999, 10_000)] == ["<1%", "43%", ">99%", "100%"]


def test_troca_de_tema_devolve_a_aba_classica(app, carteira, abrir):
    aba = abrir().aba_investimentos
    tema.aplicar_tema(app, "claro")
    aba.recarregar()
    app.processEvents()
    assert not aba.mira.isVisible() and not aba.detalhe.isVisible() and aba._resumo.isVisible() and aba.grafico.isVisible()
    assert all(type(x) is LinhaInvestimento for x in aba.linhas()) and not aba.findChildren(TituloGrupo)
    assert aba.botao_cotacoes.isVisible() and aba.botao_novo.isVisible()
    tema.aplicar_tema(app, "grandark")
    aba.recarregar()
    app.processEvents()
    assert aba.mira.isVisible() and not aba.grafico.isVisible() and aba.botao_cotacoes.isVisible()


def test_olhar_anima_so_quando_pode(carteira, abrir, monkeypatch):
    aba = abrir().aba_investimentos
    monkeypatch.setattr(mira, "animar", lambda: True)
    aba.mira.widgets[PREVISAO].click()
    assert aba.mira._olhar.state() == aba.mira._olhar.State.Running
    QTest.qWait(350)
    assert aba.mira._olhar.currentValue() == aba.mira._olhar.endValue() and aba.mira._olhar.currentValue().x() > 0
