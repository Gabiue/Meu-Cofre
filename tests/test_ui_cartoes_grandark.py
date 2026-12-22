"""Aba "Cartões" no tema Grandark: a lâmina, pagar e desfazer pelo topo, compras de cada fatura. Offscreen."""

from datetime import date

import pytest
from conftest import id_cat, id_conta
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from meu_cofre import cadastros, faturas
from meu_cofre import lancamentos as lanc
from meu_cofre.ui import tema
from meu_cofre.ui.aba_cartoes import fracao_paga, prazo_da_fatura
from meu_cofre.ui.janela import JanelaPrincipal
from meu_cofre.ui.lamina import APAGADA, LinhaFatura, trecho

HOJE = date(2026, 12, 22)


def _compra(conn, cartao, valor, dia, parcelas=1, descricao="Compra"):
    lanc.registrar(
        conn, entrada=False, valor_centavos=valor, descricao=descricao, categoria_id=id_cat(conn, "Compras pessoais"),
        metodo="cartao", conta_id=cartao, data=dia, parcelas=parcelas,
    )


@pytest.fixture
def cartoes(conn):
    """Dois cartões que fecham dia 19 e vencem dia 26: o Roxo com fatura a pagar e o Viagens sem compras."""
    roxo = id_conta(conn, "Cartão de crédito")
    conn.execute("UPDATE contas SET nome = 'Roxo' WHERE id = ?", (roxo,))
    viagens = conn.execute("INSERT INTO contas (nome, tipo) VALUES ('Viagens', 'cartao')").lastrowid
    for cartao, final in ((roxo, "1111"), (viagens, "2222")):
        cadastros.editar_cartao(conn, cartao, banco="", dia_fechamento=19, dia_vencimento=26, final=final)
    _compra(conn, roxo, 100_000, date(2026, 12, 10))
    _compra(conn, roxo, 30_000, date(2026, 12, 12), parcelas=3, descricao="Parcelada")
    return roxo, viagens


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    yield a
    tema.aplicar_tema(a, "claro")


@pytest.fixture
def janela(app, conn, cartoes, monkeypatch):
    monkeypatch.setenv("MEU_COFRE_SCREENSHOT", "1")
    if tema.modo_atual != "grandark":
        tema.aplicar_tema(app, "grandark")
    j = JanelaPrincipal(conn, hoje=HOJE)
    j.resize(1440, 900)
    j.show()
    j.mostrar_aba("cartoes")
    app.processEvents()
    yield j
    j.close()
    j.deleteLater()
    app.sendPostedEvents(j, QEvent.Type.DeferredDelete)  # janelas acumuladas deixam a troca de tema lenta


def _fatura(conn, cartao, referencia="2026-12"):
    return next(f for f in faturas.faturas_do_cartao(conn, cartao, HOJE) if f.referencia == referencia)


def test_topo_mostra_o_que_falta_e_paga_parcial_e_desfaz(conn, cartoes, janela):
    aba, roxo = janela.aba_cartoes, cartoes[0]
    principal, secundaria = aba.lamina._placas
    assert principal.rotulo == "Falta pagar · fatura de dezembro" and principal.valor == "R$ 1.100,00"
    assert principal.linhas[0] == ("Vence em 4 dias, 26 dez", tema.LIMAO)
    assert secundaria.rotulo == "Fatura aberta · janeiro" and secundaria.valor == "R$ 100,00"
    assert aba.lamina.botao_desfazer.isHidden() and aba.lamina._fracoes[roxo] == 0

    aba.lamina.botao_pagar.click()
    assert aba.form.isVisible() and aba.lamina.botao_pagar.isHidden() and aba.form.valor.hasFocus()
    aba.form.valor.setText("0")
    assert not aba.form.confirmar() and aba.form.erro.text()
    aba.form.valor.setText("275,00")
    assert aba.form.confirmar()
    assert not aba.form.isVisible() and _fatura(conn, roxo).pago_centavos == 27_500
    assert aba.lamina._placas[0].valor == "R$ 825,00" and aba.lamina._fracoes[roxo] == 0.25

    aba.lamina.botao_desfazer.click()
    assert aba.confirma_desfazer.isVisible() and _fatura(conn, roxo).pago_centavos == 27_500
    aba.botao_nao_desfazer.click()
    assert not aba.confirma_desfazer.isVisible()
    aba.lamina.botao_desfazer.click()
    aba.botao_sim_desfazer.click()
    assert _fatura(conn, roxo).pago_centavos == 0 and not aba.confirma_desfazer.isVisible()


def test_fatura_paga_da_lugar_a_aberta(conn, cartoes, janela):
    aba = janela.aba_cartoes
    aba.lamina.botao_pagar.click()
    assert aba.form.confirmar()
    principal, secundaria = aba.lamina._placas
    assert principal.rotulo == "Fatura aberta · janeiro" and secundaria.rotulo == "Fatura de dezembro"
    assert aba.lamina._luz == tema.MENTA and aba.lamina.botao_pagar.isHidden()
    assert aba.lamina.botao_desfazer.isVisible() and aba.card_compras.referencia == "2027-01"
    aba.lamina.botao_desfazer.click()
    aba.botao_sim_desfazer.click()
    assert aba.lamina._placas[0].valor == "R$ 1.100,00"


def test_troca_de_cartao_pela_escama_e_pelas_setas(cartoes, janela):
    aba, (roxo, viagens) = janela.aba_cartoes, cartoes
    lamina = aba.lamina
    passo = lamina._escala_e_passo()[1]
    ponto = lamina._transformacao().map(QPointF(passo + 100, 0))
    assert lamina._cartao_em(ponto) == viagens and lamina._cartao_em(QPointF(100, 100)) is None
    aba.pedir_pagamento_da_proxima()
    QTest.mouseClick(lamina, Qt.MouseButton.LeftButton, pos=ponto.toPoint())
    assert aba.cartao_atual == viagens == lamina.atual() and lamina._t == 1  # sem movimento: já no lugar
    assert not aba.form.isVisible() and lamina._placas[1].valor == "Nada a pagar" and lamina._luz == APAGADA
    assert lamina.accessibleName().startswith("Cartão Viagens •••• 2222, 2 de 2. Fatura aberta · janeiro")
    QTest.keyClick(lamina, Qt.Key.Key_Right)
    assert aba.cartao_atual == roxo


def test_compras_da_fatura_escolhida_com_as_acoes_dela(conn, cartoes, janela):
    aba, roxo = janela.aba_cartoes, cartoes[0]
    _compra(conn, roxo, 40_000, date(2026, 11, 5))  # vencida, mais antiga que a de dezembro
    aba.recarregar()
    QApplication.processEvents()
    assert aba.lamina._placas[0].rotulo.endswith("novembro") and aba.lamina._luz == tema.VERMELHO
    assert aba.lamina._placas[0].linhas[1][0].endswith("mais 1 a pagar")
    linhas = {x._mes: x for x in aba.findChildren(LinhaFatura) if x.isVisible()}
    assert list(linhas) == ["Dezembro", "Fevereiro"]

    linhas["Dezembro"].click()
    QApplication.processEvents()
    assert aba.card_compras.referencia == "2026-12" and len(aba.card_compras.linhas) == 2
    assert aba.escolha_fatura.atual() == "Dezembro" and aba.categorias.detalhe == "Dezembro"
    assert aba.card_compras.botao_pagar.isVisible()
    aba.card_compras.botao_pagar.click()  # leva a fatura escolhida pro topo
    assert aba.lamina._placas[0].rotulo.endswith("dezembro") and aba.form.confirmar()
    assert _fatura(conn, roxo).paga and not _fatura(conn, roxo, "2026-11").paga


def test_troca_de_tema_devolve_o_arranjo_classico(janela):
    aba = janela.aba_cartoes
    aba.pedir_pagamento_da_proxima()
    for modo in ("claro", "grandark", "escuro", "grandark"):
        janela.escolher_tema(modo)
        QApplication.processEvents()
        grandark = modo == "grandark"
        assert aba.lamina.isVisible() == aba._corpo.isVisible() == aba._titulo.isVisible() == grandark
        assert aba._cartao_destaque.isVisible() == aba._cartao_lista.isVisible() == (not grandark)
        assert aba.form.isVisible() and aba.form.valor.text() == "1.100,00"
        assert aba._cartao_destaque.isAncestorOf(aba.form) == (not grandark)


def test_sem_cartao_mostra_so_o_aviso(conn, cartoes, janela):
    conn.execute("DELETE FROM lancamentos")
    conn.execute("UPDATE contas SET ativa = 0 WHERE tipo = 'cartao'")
    aba = janela.aba_cartoes
    aba.recarregar()
    assert aba._vazio.isVisible() and not aba.lamina.isVisible() and not aba._corpo.isVisible()


@pytest.mark.parametrize("largura", (640, 940, 1099, 1101, 1440, 1920))
def test_valores_grandes_cabem_em_todas_as_larguras(conn, cartoes, janela, largura):
    for i in range(6):
        conn.execute("INSERT INTO contas (nome, tipo, final) VALUES (?, 'cartao', '3333')", (f"Cartão de nome comprido {i}",))
    _compra(conn, cartoes[0], 987_654_321, date(2026, 12, 11))
    aba, lamina = janela.aba_cartoes, janela.aba_cartoes.lamina
    aba.recarregar()
    janela.resize(largura, 900)
    QApplication.processEvents()
    assert aba.horizontalScrollBar().maximum() == 0
    escala, passo = lamina._escala_e_passo()
    assert escala > 0.5 and passo > 0
    for botao in (lamina.botao_pagar, lamina.botao_desfazer):
        assert lamina.rect().contains(botao.geometry())
    assert not lamina.grab().isNull()


def test_campo_do_valor_mostra_o_foco(janela):
    aba = janela.aba_cartoes
    aba.lamina.botao_pagar.click()
    janela.activateWindow()
    QApplication.processEvents()
    campo = aba.form.valor
    assert campo.hasFocus()
    imagem = campo.grab().toImage()
    assert imagem.pixelColor(imagem.width() // 2, 0) == QColor(tema.LIMAO)


def test_fenda_prazo_e_fracao(conn, cartoes):
    assert trecho([(0, 0), (10, 10), (20, 0)], 0.75) == [(0, 0), (10, 10), (15, 5)]
    assert trecho([(0, 0), (10, 10)], 1) == [(0, 0), (10, 10)]
    f = _fatura(conn, cartoes[0])
    assert prazo_da_fatura(f, date(2026, 12, 29)) == ("Venceu há 3 dias, 26 dez", tema.VERMELHO)
    assert prazo_da_fatura(f, date(2026, 12, 26))[0] == "Vence hoje, 26 dez"
    assert prazo_da_fatura(f, date(2026, 12, 18)) == ("Vence em 8 dias, 26 dez", APAGADA)
    assert fracao_paga([]) == 0
