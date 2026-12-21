"""Tema claro e escuro (#57): troca dos tokens, preferência gravada e troca com o app aberto."""

from datetime import date

import pytest
from PySide6.QtWidgets import QApplication

from meu_cofre import db
from meu_cofre.ui import tema
from meu_cofre.ui.janela import JanelaPrincipal


@pytest.fixture
def app():
    a = QApplication.instance() or QApplication([])
    tema.aplicar_tema(a)
    yield a
    tema.aplicar_tema(a, "claro")  # o tema é global: os outros testes rodam no claro


def test_escuro_troca_os_tokens_e_volta(app):
    tema.aplicar_tema(app, "escuro")
    assert tema.modo_atual == "escuro" and tema.FUNDO == "#07080a" and tema.BOTAO_FUNDO == "#e8ecf1"
    assert "#07080a" in app.styleSheet()  # o QSS foi refeito com as cores novas
    tema.aplicar_tema(app, "claro")
    assert tema.modo_atual == "claro" and tema.FUNDO == "#eef2f4" and tema.BOTAO_FUNDO == tema.VERDE


def test_todo_token_do_escuro_existe_no_claro():
    assert set(tema.ESCURO) == set(tema.CLARO)  # um token esquecido ficaria com a cor do claro no escuro


def test_sistema_segue_o_modo_do_sistema(app, monkeypatch):
    monkeypatch.setattr(tema, "sistema_escuro", lambda _app: True)
    tema.aplicar_tema(app, "sistema")
    assert tema.modo_atual == "escuro"
    monkeypatch.setattr(tema, "sistema_escuro", lambda _app: False)
    tema.aplicar_tema(app, "sistema")
    assert tema.modo_atual == "claro"


def test_escolher_tema_na_janela_grava_e_troca_na_hora(app, conn):
    j = JanelaPrincipal(conn, hoje=date(2026, 10, 20))
    assert j.acoes_tema["sistema"].isChecked()  # sem preferência gravada: segue o sistema
    j.acoes_tema["escuro"].trigger()
    assert db.ler_preferencia(conn, "tema") == "escuro" and tema.modo_atual == "escuro"
    assert j.acoes_tema["escuro"].isChecked() and not j.acoes_tema["sistema"].isChecked()
    j.acoes_tema["claro"].trigger()
    assert db.ler_preferencia(conn, "tema") == "claro" and tema.FUNDO == tema.CLARO["FUNDO"]


@pytest.mark.parametrize("largura,altura", [(640, 400), (940, 500), (1280, 720), (1920, 1080)])
def test_grandark_distribui_dados_sem_rolagem_horizontal(app, conn, largura, altura):
    tema.aplicar_tema(app, "grandark")
    j = JanelaPrincipal(conn, hoje=date(2026, 10, 1))
    j.resize(largura, altura)
    j.show()
    app.processEvents()
    assert j.width() == largura
    assert j._dados.currentWidget().horizontalScrollBar().maximum() == 0
    resumo, painel, recentes = j._cartao_resumo, j._cartao_painel, j._cartao_recentes
    assert painel.y() > resumo.geometry().bottom()
    if largura >= 1280:
        assert recentes.x() > resumo.geometry().right()
        assert recentes.y() == resumo.y()
    else:
        assert recentes.y() > painel.geometry().bottom()
    assert 0 < j._livre.largura_paisagem() < j._livre.width() - j._livre.valor.sizeHint().width()
    assert j.fluxo_acumulado.isVisible() and j._vazio_recentes.isVisible()
    assert j.rotulo_mes.isVisible() and j.botao_novo.isVisible()
    assert j.barra_grandark.botoes["inicio"].isChecked()
    j.close()


def test_grandark_troca_tema_navega_e_restaura_cabecalho(app, conn):
    from meu_cofre.ui.graficos import OPCAO_FLUXO, OPCAO_PROXIMOS

    j = JanelaPrincipal(conn, hoje=date(2026, 10, 20))
    j.show()
    j.acoes_tema["grandark"].trigger()
    app.processEvents()
    assert db.ler_preferencia(conn, "tema") == tema.modo_atual == "grandark"
    assert j.barra_grandark.isVisible() and not j._faixa.isVisible()
    j.botao_mes_anterior.click()
    assert len(j.fluxo_acumulado.dias) == 30 and j.rotulo_mes.text() == "Setembro de 2026"
    j.mostrar_painel(OPCAO_PROXIMOS)
    assert j._painel_grafico.isVisible() and not j.rotulo_mes.isVisible()
    j.mostrar_painel(OPCAO_FLUXO)
    assert j.fluxo_acumulado.isVisible() and j.rotulo_mes.isVisible()
    j.barra_grandark.olho.click()
    assert not j._livre.isVisible() and not j.fluxo_acumulado.isVisible()
    j.barra_grandark.olho.click()
    assert j._livre.isVisible()
    j.barra_grandark.botoes["metas"].click()
    assert j.aba_atual == "metas" and j.barra_grandark.novo.isVisible()
    j.mostrar_aba("inicio")
    j.botao_novo.click()
    assert j.dialogo.isVisible()
    j.dialogo.reject()
    j.acoes_tema["escuro"].trigger()
    app.processEvents()
    assert j._faixa.isVisible() and j._faixa.isAncestorOf(j.botao_novo)
    assert j.rotulo_mes.isVisible() and j._faixa.isAncestorOf(j.rotulo_mes)
    assert j.seletor_painel.isVisible() and j._painel_grafico.isVisible()
    assert not j._livre.largura_paisagem() and not j.fluxo_acumulado.isVisible()
    assert tema.FUNDO == tema.ESCURO["FUNDO"]
    j.close()


def test_grandark_recentes_filtro_e_retorno_ao_tema_claro(app, conn):
    from conftest import id_cat, id_conta

    from meu_cofre import lancamentos

    hoje = date(2026, 10, 20)
    for entrada, valor, categoria in ((True, 250000, "Salário"), (False, 1550, "Mercado")):
        lancamentos.registrar(conn, entrada=entrada, valor_centavos=valor, descricao=categoria,
                               categoria_id=id_cat(conn, categoria), conta_id=id_conta(conn, "Inter"),
                               metodo="pix", data=hoje)
    tema.aplicar_tema(app, "grandark")
    j = JanelaPrincipal(conn, hoje=hoje)
    j.show()
    app.processEvents()
    assert len(j.itens_recentes()) == 2
    assert j.fluxo_acumulado.dias[-1].saidas == 1550
    j.seletor_recentes.clicar("Entradas")
    item, = j.itens_recentes()
    assert item.valor.text() == "+R$ 2.500,00" and item.data.text() == "hoje"
    assert item.detalhe.isHidden()
    j.escolher_tema("claro")
    app.processEvents()
    assert j.itens_recentes()[0].detalhe.isVisible() and len(j.itens_recentes()) == 1
    assert j.botao_contas.isVisible() and j.botao_novo.isVisible()
    j.close()

def test_grandark_paisagem_opcional_preserva_o_espaco_dos_dados(app, conn):
    tema.aplicar_tema(app, "grandark")
    j = JanelaPrincipal(conn, hoje=date(2026, 10, 20))
    j.resize(1440, 900)
    j.show()
    app.processEvents()
    antes = j._livre.geometry()
    assert j._livre.largura_paisagem() > 0
    j.acao_paisagem.trigger()
    app.processEvents()
    assert j._livre.largura_paisagem() == 0 and j._livre.geometry() == antes
    assert db.ler_preferencia(conn, "paisagem_grandark") == "0"
    j.close()

    j = JanelaPrincipal(conn, hoje=date(2026, 10, 20))
    j.resize(640, 480)
    j.show()
    app.processEvents()
    assert not j.acao_paisagem.isChecked() and j._livre.largura_paisagem() == 0
    j.acao_paisagem.trigger()
    j._livre.definir("R$ 123.456.789,00")
    app.processEvents()
    assert j._livre.largura_paisagem() == 0
    assert j._dados.currentWidget().horizontalScrollBar().maximum() == 0
    j.close()
