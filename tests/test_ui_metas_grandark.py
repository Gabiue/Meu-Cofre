"""Aba "Metas" no tema Grandark: a crista de espinhos, guardar e retirar pelo topo, lista e troca de tema. Offscreen."""

from datetime import date

import pytest
from conftest import id_cat, id_conta
from PySide6.QtCore import QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from meu_cofre import lancamentos as lanc
from meu_cofre import metas
from meu_cofre.ui import tema
from meu_cofre.ui.aba_metas import AbaMetas, MetaGrandark
from meu_cofre.ui.componentes import Pilula
from meu_cofre.ui.crista import LinhaMeta, espinhos
from meu_cofre.ui.janela import JanelaPrincipal

HOJE = date(2026, 12, 22)


def _meta(conn, nome, valor, mensal=None, prazo=None, criada=HOJE):
    return metas.criar(
        conn, criada, nome=nome, valor_alvo_centavos=valor, modo="mensal" if mensal else "prazo", mensal_centavos=mensal, prazo=prazo,
    )


@pytest.fixture
def duas(conn):
    """Viagem (R$ 4.800 até ago/2027, R$ 1.200 em nov) e Curso (R$ 1.000, R$ 250 por mês), com sobra de R$ 1.000."""
    for mes in (9, 10, 11):
        for entrada, valor, dia, categoria in ((True, 300_000, 2, "Salário"), (False, 200_000, 9, "Moradia")):
            lanc.registrar(
                conn, entrada=entrada, valor_centavos=valor, descricao="x", categoria_id=id_cat(conn, categoria),
                metodo="pix", conta_id=id_conta(conn, "Inter"), data=date(2026, mes, dia),
            )
    viagem = _meta(conn, "Viagem", 480_000, prazo=date(2027, 8, 1), criada=date(2026, 11, 3))
    metas.guardar(conn, viagem, 120_000, id_conta(conn, "Inter"), date(2026, 11, 20))
    return viagem, _meta(conn, "Curso", 100_000, mensal=25_000)


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    yield a
    tema.aplicar_tema(a, "claro")


@pytest.fixture
def janela(app, conn, duas, monkeypatch):
    monkeypatch.setenv("MEU_COFRE_SCREENSHOT", "1")
    if tema.modo_atual != "grandark":
        tema.aplicar_tema(app, "grandark")
    j = JanelaPrincipal(conn, hoje=HOJE)
    j.resize(1440, 900)
    j.show()
    j.mostrar_aba("metas")
    app.processEvents()
    yield j
    j.close()
    j.deleteLater()
    app.sendPostedEvents(j, QEvent.Type.DeferredDelete)  # janelas acumuladas deixam a troca de tema lenta


def _linhas(aba):
    return [rotulo.text() for rotulo in aba._detalhe.linhas]


def test_topo_diz_quanto_falta_e_a_parte_do_mes(conn, duas, janela):
    aba, viagem = janela.aba_metas, duas[0]
    meta = aba._detalhe
    assert isinstance(meta, MetaGrandark) and meta.valor.text() == "R$ 3.600,00"
    assert _linhas(aba)[:2] == ["Guarde R$ 400 em dezembro para seguir no plano", "Depois, R$ 400 por mês até agosto de 2027"]
    assert meta.crista.texto_do_espinho(meta.crista.agora).endswith("faltam R$ 400,00 neste mês")

    meta.botao_guardar.click()
    assert meta.form.isVisible() and not meta.acoes.isVisible() and meta.form.valor.text() == "400,00"
    meta.form.valor.setText("0")
    assert not meta.form.confirmar() and meta.form.erro.text()
    meta.form.botao_cancelar.click()
    assert not meta.form.isVisible() and meta.acoes.isVisible()
    meta.botao_guardar.click()
    assert meta.form.confirmar()
    assert metas.guardado(conn, viagem) == 160_000 and aba._detalhe is not meta
    assert _linhas(aba)[0] == "A parte de dezembro já está guardada"
    aba._detalhe.botao_guardar.click()
    assert aba._detalhe.form.valor.text() == ""  # nada pendente: sem valor sugerido
    aba._detalhe.form.botao_cancelar.click()
    aba._detalhe.botao_retirar.click()
    aba._detalhe.form.valor.setText("100,00")
    assert aba._detalhe.form.confirmar() and metas.guardado(conn, viagem) == 150_000


def test_lista_escolhe_pelo_teclado_e_mantem_o_foco(duas, janela):
    aba, curso = janela.aba_metas, duas[1]
    linhas = aba.itens()
    assert [type(x) for x in linhas] == [LinhaMeta, LinhaMeta] and linhas[0].isChecked()
    assert (linhas[1].valor, linhas[1].detalhe) == ("R$ 1.000,00", "Pronta em mar/2027")
    janela.activateWindow()
    linhas[1].setFocus()
    QTest.keyClick(linhas[1], Qt.Key.Key_Space)
    QApplication.processEvents()
    assert aba._selecionada == curso and aba.itens()[1].isChecked() and aba.itens()[1].hasFocus()
    assert _linhas(aba)[1] == "Depois, R$ 250 por mês, pronta em março de 2027"


def test_valor_atingido_conclui_e_reativa(conn, duas, janela):
    aba, curso = janela.aba_metas, duas[1]
    metas.guardar(conn, curso, 100_000, id_conta(conn, "Inter"), HOJE)
    meta = aba.cartao_da_meta(curso)
    QApplication.processEvents()
    assert meta.botao_concluir.isVisible() and meta.botao_guardar.text() == "Guardar mais" and _linhas(aba)[0] == "Valor atingido"
    meta.botao_concluir.click()
    assert [i.id_meta for i in aba.itens()] == [duas[0]]
    aba.botao_encerradas.click()
    meta = aba.cartao_da_meta(curso)
    QApplication.processEvents()
    assert _linhas(aba)[0] == "Concluída em 22/12/2026" and not meta.botao_menu.isVisible()
    assert meta.botao_retirar.isVisible() and not meta.botao_guardar.isVisible()
    meta.botao_reativar.click()
    assert metas.obter(conn, curso).estado == "ativa"


def test_prazo_vencido_ultimo_mes_e_sobra_curta(conn, janela):
    aba = janela.aba_metas
    vencida = _meta(conn, "Vencida", 90_000, prazo=date(2026, 11, 1), criada=date(2026, 11, 1))
    final = _meta(conn, "Final", 90_000, prazo=date(2026, 12, 1))
    aba.recarregar()
    aba.selecionar(vencida)
    assert _linhas(aba)[0] == "O prazo venceu em novembro de 2026"
    assert _linhas(aba)[-1].startswith("Sua sobra só cobre R$ ") and len(aba._detalhe.crista.espinhos) == 2
    aba.selecionar(final)
    assert _linhas(aba)[0] == "Guarde R$ 900 em dezembro para completar a meta" and len(aba._detalhe.crista.espinhos) == 1
    assert _linhas(aba)[-1] == "Sua sobra não cobre esta meta agora"
    assert aba.sobra.linhas[1].startswith("faltam ")
    assert not aba.grab().isNull()


def test_espinhos_cabem_e_guardam_o_mes_atual_e_a_meta():
    pontos = [(date(2026, mes, 1), mes * 100) for mes in range(6, 13)]
    plano = metas.Plano(alvo=10_000, falta_no_mes=0, base=1_200, por_mes=100, fim=date(2034, 4, 1))
    for maximo in (6, 12, 20, 200):
        lista, passo = espinhos(pontos, 10_000, plano, maximo)
        meses = [e.mes for e in lista]
        assert len(lista) <= maximo + 2 and meses == sorted(set(meses)) and (passo == 1) == (maximo == 200)
        assert date(2026, 12, 1) in meses and lista[-1] == (date(2034, 4, 1), 10_000, None)
    assert espinhos(pontos, 10_000, None, 12)[0][-1] == (date(2026, 12, 1), 10_000, 1_200)


def test_troca_de_tema_devolve_o_arranjo_classico(janela):
    aba = janela.aba_metas
    for modo in ("claro", "grandark", "escuro", "grandark"):
        janela.escolher_tema(modo)
        QApplication.processEvents()
        grandark = modo == "grandark"
        assert isinstance(aba._detalhe, MetaGrandark) == aba._titulo.isVisible() == aba.sobra.isVisible() == grandark
        assert aba._resumo.isVisible() == (not grandark) and aba._lateral.isAncestorOf(aba.simulador) == grandark
        assert aba.botao_nova.isVisible() and aba.simulador.isVisible()
        assert aba._cartao_lista.layout().itemAt(0).layout().count() == (2 if grandark else 1)
        ordem = [aba._coluna.indexOf(x) for x in (aba._resumo, aba._cartao_reserva, aba._corpo, aba.simulador)]
        assert grandark or ordem == list(range(ordem[0], ordem[0] + 4)) and ordem[-1] == aba._coluna.count() - 2


def test_aba_ja_aberta_no_tema_claro_mantem_a_ordem(app, conn, duas):
    tema.aplicar_tema(app, "claro")
    aba = AbaMetas(conn, lambda: HOJE)
    assert aba._coluna.indexOf(aba.simulador) == aba._coluna.count() - 2  # o último é o espaço elástico
    aba.deleteLater()


def test_sem_metas_mostra_o_aviso_e_a_criacao(conn, duas, janela):
    conn.execute("DELETE FROM lancamentos")
    conn.execute("DELETE FROM metas")
    aba = janela.aba_metas
    aba.recarregar()
    assert aba._detalhe is None and aba._vazio.isVisible() and aba.botao_nova.isVisible()
    assert aba.sobra.valor == "—" and aba.sobra.linhas[0] == "Aparece depois do primeiro mês completo"
    assert not aba.grab().isNull()


@pytest.mark.parametrize("largura", (640, 940, 1099, 1101, 1440, 1920))
def test_valores_grandes_cabem_em_todas_as_larguras(conn, janela, largura):
    grande = _meta(conn, "Uma meta de nome bem comprido para testar o corte do texto", 987_654_321, mensal=1_234_567)
    aba = janela.aba_metas
    aba.recarregar()
    aba.selecionar(grande)
    aba.simulador.valor.setText("9.876.543,21")
    janela.resize(largura, 900)
    QApplication.processEvents()
    QApplication.processEvents()
    meta = aba._detalhe
    assert aba.horizontalScrollBar().maximum() == 0 and meta.width() <= aba.viewport().width() - 48
    assert meta.valor.sizeHint().width() <= meta.valor.width() and meta.crista.width() > 480
    assert not aba.grab().isNull()


def test_pilula_guarda_espaco_para_o_icone_ao_trocar_de_variante(app):
    trocada, direta = Pilula("", "neutra"), Pilula("cabe", "bom")
    trocada.show()
    trocada.definir("cabe", "bom")
    direta.show()
    assert trocada.contentsRect().left() == direta.contentsRect().left() and trocada.sizeHint() == direta.sizeHint()
    for p in (trocada, direta):
        p.deleteLater()
