"""Ferramenta MCP registrar_operacao_rv: prévia, compra com ativo novo, venda, provento, erros e desfazer. Dados falsos."""

from pathlib import Path

import pytest
from conftest import id_conta

from meu_cofre import gravacao_ia, mcp_servidor as srv


@pytest.fixture
def banco(conn, monkeypatch):
    monkeypatch.setenv("MEU_COFRE_DB", str(_caminho(conn)))
    return conn


def _caminho(conn):
    return Path(conn.execute("PRAGMA database_list").fetchone()["file"])


def _comprar(confirmar=True, **extra):
    args = {"quantidade": 10, "preco": "20,00", "taxas": "1,00", "data": "2026-03-10", "tipo": "acao", **extra}
    return srv.registrar_operacao_rv("petr4", "compra", confirmar=confirmar, **args)


def test_previa_nao_grava(banco):
    antes = _caminho(banco).read_bytes()
    r = _comprar(confirmar=False)
    assert r["previa"] is True and _caminho(banco).read_bytes() == antes
    assert r["resultado"]["ativo_novo"] is True and r["resultado"]["posicao"]["quantidade"] == 10


def test_compra_cria_o_ativo_e_tira_da_conta(banco):
    r = _comprar(conta="Inter")
    pos = r["resultado"]["posicao"]
    assert r["resultado"]["ticker"] == "PETR4" and pos["custo"]["centavos"] == 20100
    ativo = banco.execute("SELECT tipo, nome FROM ativos WHERE ticker = 'PETR4'").fetchone()
    assert tuple(ativo) == ("acao", "PETR4")
    saida = banco.execute(
        "SELECT SUM(valor_centavos) FROM lancamentos WHERE conta_id = ?", (id_conta(banco, "Inter"),)
    ).fetchone()[0]
    assert saida == -20100
    assert gravacao_ia.operacoes(banco)[0]["resumo"] == "compra PETR4 10 x R$ 20,00"


def test_venda_e_provento_no_ativo_existente(banco):
    _comprar()
    r = srv.registrar_operacao_rv("PETR4", "venda", quantidade=4, preco="25", data="2026-04-01", confirmar=True)
    assert r["resultado"]["ativo_novo"] is False and r["resultado"]["posicao"]["quantidade"] == 6
    r = srv.registrar_operacao_rv("PETR4", "dividendo", valor="3,50", data="2026-04-15", conta="Inter", confirmar=True)
    assert r["resultado"]["posicao"]["proventos_total"]["centavos"] == 350


def test_erros_claros(banco):
    with pytest.raises(ValueError, match="não está na carteira"):
        srv.registrar_operacao_rv("HGLG11", "rendimento", valor="10")
    with pytest.raises(ValueError, match="informe `tipo`"):
        srv.registrar_operacao_rv("HGLG11", "compra", quantidade=1, preco="100")
    with pytest.raises(ValueError, match="precisam de `quantidade`"):
        srv.registrar_operacao_rv("PETR4", "compra", preco="10")
    with pytest.raises(ValueError, match="`operacao` precisa"):
        srv.registrar_operacao_rv("PETR4", "aluguel")
    _comprar()
    with pytest.raises(ValueError, match="Você só tem 10 cotas"):
        srv.registrar_operacao_rv("PETR4", "venda", quantidade=11, preco="25", data="2026-04-01", confirmar=True)
    assert banco.execute("SELECT COUNT(*) FROM operacoes_rv").fetchone()[0] == 1


def test_desfazer_volta_o_banco(banco):
    antes = gravacao_ia.impressao(banco)
    _comprar(conta="Inter")
    srv.desfazer_ultima_operacao_da_ia()
    assert gravacao_ia.impressao(banco) == antes
    assert banco.execute("SELECT COUNT(*) FROM ativos WHERE ticker = 'PETR4'").fetchone()[0] == 0
