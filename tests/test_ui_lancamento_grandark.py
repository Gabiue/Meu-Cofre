"""Fluxos de teclado e prévias do launcher com banco descartável."""

from datetime import date

import pytest
from conftest import id_cat, id_conta
from PySide6.QtCore import QDate, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from meu_cofre import cadastros, faturas, lancamentos, previa_lancamento
from meu_cofre.ui import tema
from meu_cofre.ui.dialogo_lancamento import DialogoLancamento

HOJE = date(2026, 12, 21)


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    anterior = tema.modo_atual
    tema.aplicar_tema(a, "grandark")
    yield a
    tema.aplicar_tema(a, anterior)


@pytest.fixture(autouse=True)
def capturas(app, monkeypatch):
    monkeypatch.setenv("MEU_COFRE_SCREENSHOT", "1")
    yield
    for w in app.topLevelWidgets():
        if isinstance(w, DialogoLancamento):
            w.close()
            w.deleteLater()
    if tema.modo_atual != "grandark":
        tema.aplicar_tema(app, "grandark")


def _abrir(conn):
    d = DialogoLancamento(conn, hoje=HOJE)
    d.show()
    d.activateWindow()
    QApplication.processEvents()
    return d


def _registrar(conn, valor=3890, nome="Almoço", dia=HOJE, cartao=None, parcelas=1):
    return lancamentos.registrar(
        conn, entrada=False, valor_centavos=valor, descricao=nome, categoria_id=id_cat(conn, "Alimentação fora"),
        metodo="cartao" if cartao else "pix", conta_id=cartao or id_conta(conn, "Inter"), data=dia, parcelas=parcelas,
    )


def _quantidade(conn):
    return conn.execute("SELECT COUNT(*) FROM lancamentos").fetchone()[0]


def test_escolha_por_setas_nao_grava_ate_confirmar(app, conn):
    _registrar(conn, dia=date(2026, 12, 5))
    _registrar(conn, 1650, "Café")
    d = _abrir(conn)
    assert d.valor.hasFocus() and d.launcher.recentes.isVisible()
    assert d.launcher.nucleo.progresso == 0
    QTest.keyClick(d.valor, Qt.Key.Key_Down)
    QTest.keyClick(d.valor, Qt.Key.Key_Return)
    assert d.descricao.text() == "Almoço" and d.valor.text() == "38,90"
    assert d.data.date().toPython() == HOJE
    assert _quantidade(conn) == 2 and d.launcher.nucleo.progresso == 5
    assert d.launcher.impacto.colunas[0][1:] == (-5540, -9430)
    QTest.keyClick(d.valor, Qt.Key.Key_Return)
    assert _quantidade(conn) == 3 and not d.isVisible()


def test_alt_numero_recupera_total_e_parcelas_com_sobra(app, conn):
    cartao = cadastros.criar_cartao(conn, "Teste", dia_fechamento=21, dia_vencimento=28)
    _registrar(conn, 19891, "Tênis", cartao=cartao, parcelas=3)
    _registrar(conn)
    d = _abrir(conn)
    QTest.keyClick(d.valor, Qt.Key.Key_2, Qt.KeyboardModifier.AltModifier)
    assert d.cartao.currentData() == cartao and d.valor.text() == "198,91"
    assert d.parcelas.currentData() == 3 and not d.repetir.isEnabled()
    assert d.launcher.impacto.faturas == {"2027-01": 6631, "2027-02": 6630, "2027-03": 6630}
    d.data.setDate(QDate(2026, 12, 20))
    assert d.launcher.impacto.colunas[0][1:] == (0, 6631)
    assert d.salvar()
    assert _quantidade(conn) == 7
    por_mes = {f.referencia: f.total_centavos for f in faturas.faturas_do_cartao(conn, cartao, HOJE)}
    assert por_mes["2026-12"] == 6631 and por_mes["2027-01"] == 13261


def test_nao_sugere_grupo_incompleto_conta_desativada_ou_transferencia(conn):
    cartao = cadastros.criar_cartao(conn, "Teste")
    ids = _registrar(conn, 2000, "Curso", cartao=cartao, parcelas=2)
    lancamentos.excluir(conn, [ids[1]])
    lancamentos.transferir(conn, origem_id=id_conta(conn, "Inter"), destino_id=id_conta(conn, "Carteira"),
                           valor_centavos=3000, data=HOJE)
    assert not previa_lancamento.repetiveis(conn, HOJE, False)
    _registrar(conn, cartao=cartao)
    cadastros.desativar_conta(conn, cartao)
    assert not previa_lancamento.repetiveis(conn, HOJE, False)


def test_tab_preenche_a_mao_e_categoria_manual_prevalece(app, conn):
    _registrar(conn, 12000, dia=date(2026, 11, 3))
    _registrar(conn, 20000, dia=date(2026, 10, 3))
    d = _abrir(conn)
    QTest.keyClick(d.valor, Qt.Key.Key_Tab)
    assert d.descricao.hasFocus() and not d.launcher.recentes.isVisible()
    d.descricao.setText("Almoço")
    d.valor.setText("36,50")
    d.descricao.editingFinished.emit()
    assert d.launcher.impacto.categoria[2:] == (0, 3650, 16000)
    b = d.launcher.sugestoes[0]
    escolha = b.toolTip()
    b.click()
    d.descricao.editingFinished.emit()
    assert d.categoria.currentText() == escolha
    QTest.keyClick(d.valor, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    assert d.isVisible() and not d.valor.text() and d.valor.hasFocus()
    assert d.oferta_regra.isVisible() and d.aviso_salvo.isVisible()
    assert _quantidade(conn) == 3


def test_validacao_transferencia_e_repetir(app, conn):
    d = _abrir(conn)
    assert not d.salvar() and d.erro_valor.isVisible() and d.erro_descricao.isVisible()
    d.valor.setText("12,50")
    d.tipo.clicar("Transferência")
    d.para.setCurrentIndex(d.de.currentIndex())
    assert not d.salvar() and d.erro_para.isVisible() and not _quantidade(conn)
    d.para.setCurrentIndex(d.para.findData(id_conta(conn, "Carteira")))
    assert [col[-1] for col in d.launcher.impacto.colunas] == [-1250, 1250]
    assert d.salvar() and _quantidade(conn) == 2
    d = _abrir(conn)
    d.tipo.clicar("Entrada")
    d.valor.setText("100")
    d.descricao.setText("Aula")
    d.repetir.click()
    assert d.assinatura.isVisible()
    assert d.salvar()
    assert conn.execute("SELECT COUNT(*) FROM recorrentes").fetchone()[0] == 1


def test_confirmacao_uma_vez_com_animacao(app, conn, monkeypatch):
    monkeypatch.delenv("MEU_COFRE_SCREENSHOT")
    for modulo in ("nucleo", "lancamento_grandark"):
        monkeypatch.setattr(f"meu_cofre.ui.{modulo}.animar", lambda: True)
    d = _abrir(conn)
    d.valor.setText("25")
    d.descricao.setText("Ônibus")
    assert d.salvar() and d.launcher.salvando
    assert not d.salvar() and not d.salvar_e_lancar_outro()
    d.reject()
    assert d.isVisible()
    d.launcher.nucleo.palpebra.setCurrentTime(175)
    assert d.launcher.nucleo.fechamento == 1
    QTest.qWait(600)
    assert not d.isVisible() and _quantidade(conn) == 1


def test_edicao_e_outros_temas_preservam_dialogo_classico(app, conn):
    (identificador,) = _registrar(conn)
    d = DialogoLancamento(conn, identificador, hoje=HOJE)
    assert d.launcher is None and d.editando
    d.close()
    tema.aplicar_tema(app, "claro")
    assert _abrir(conn).launcher is None


@pytest.mark.parametrize("largura", [624, 728])
def test_cabe_sem_rolagem_horizontal(app, conn, largura):
    _registrar(conn)
    d = _abrir(conn)
    d.resize(largura, 556)
    app.processEvents()
    assert d._rolagem.horizontalScrollBar().maximum() == 0
    d.launcher.usar_selecao()
    d.metodo.definir("Cartão")
    d.parcelas.setCurrentIndex(2)
    app.processEvents()
    assert d.metodo.mapTo(d, d.metodo.rect().topRight()).x() < d.cartao.mapTo(d, d.cartao.rect().topLeft()).x()
    assert d._rolagem.horizontalScrollBar().maximum() == 0
    assert d._rolagem.verticalScrollBar().maximum() == 0


def test_valor_digitado_sai_dos_recentes_e_esc_nao_grava(app, conn):
    _registrar(conn)
    d = _abrir(conn)
    QTest.keyClicks(d.valor, "18,30")
    assert not d.launcher.recentes.isVisible() and not d.descricao.text()
    assert d.launcher.impacto.colunas[0][2] == -5720
    d.metodo.definir("Dinheiro")
    assert d.launcher.impacto.colunas[0][2] == -1830
    QTest.keyClick(d.valor, Qt.Key.Key_Escape)
    assert not d.isVisible() and _quantidade(conn) == 1


def test_estorno_reduz_fatura_e_nao_infla_gastos_da_categoria(app, conn):
    cartao = cadastros.criar_cartao(conn, "Compras")
    _registrar(conn, cartao=cartao)
    d = _abrir(conn)
    d.tipo.clicar("Entrada")
    d.valor.setText("10")
    d.descricao.setText("Reembolso")
    d.metodo.definir("Cartão")
    d.cartao.setCurrentIndex(d.cartao.findData(cartao))
    assert d.launcher.impacto.colunas[0][1:] == (3890, 2890)
    assert d.salvar()
    categoria = id_cat(conn, "Alimentação fora")
    conn.execute("UPDATE lancamentos SET categoria_id = ? WHERE valor_centavos > 0", (categoria,))
    assert previa_lancamento.historico_categoria(conn, categoria, HOJE) == (3890, None)
