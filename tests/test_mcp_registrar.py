"""Ferramentas MCP registrar_lancamento e registrar_transferencia: prévia, confirmar, parcelas, erros e desfazer. Dados falsos."""

from datetime import date
from pathlib import Path

import pytest
from conftest import id_cat, id_conta

from meu_cofre import gravacao_ia, mcp_servidor as srv, relatorios


@pytest.fixture
def banco(conn, monkeypatch):
    caminho = Path(conn.execute("PRAGMA database_list").fetchone()["file"])
    monkeypatch.setenv("MEU_COFRE_DB", str(caminho))
    return conn


def _caminho(conn):
    return Path(conn.execute("PRAGMA database_list").fetchone()["file"])


def test_previa_nao_grava_e_devolve_as_linhas(banco):
    antes = _caminho(banco).read_bytes()
    r = srv.registrar_lancamento("12,50", "Padaria", "pix", conta="Inter", data="2026-03-10")
    assert r["previa"] is True and _caminho(banco).read_bytes() == antes
    (linha,) = r["resultado"]
    assert linha["valor"]["centavos"] == -1250 and linha["conta"] == "Inter" and linha["data"] == "2026-03-10"
    assert linha["categoria"] == "A categorizar"


def test_confirmar_pix_igual_ao_app_com_categoria_da_regra(banco):
    banco.execute("INSERT INTO regras_categorizacao (padrao, categoria_id) VALUES ('padaria', ?)", (id_cat(banco, "Mercado"),))
    banco.commit()
    r = srv.registrar_lancamento("1.234,56", "Padaria do Zé", "pix", conta="inter", data="2026-03-10", confirmar=True)
    (linha,) = r["resultado"]
    row = banco.execute("SELECT * FROM lancamentos WHERE id = ?", (linha["id"],)).fetchone()
    assert (row["valor_centavos"], row["conta_id"], row["metodo"], row["origem"]) == (-123456, id_conta(banco, "Inter"), "pix", "manual")
    assert row["categoria_id"] == id_cat(banco, "Mercado") and linha["categoria"] == "Mercado"
    assert row["operacao_ia_id"] == r["operacao"]
    assert gravacao_ia.operacoes(banco)[0]["resumo"] == "Padaria do Zé R$ 1.234,56 em Inter"


def test_categoria_pelo_nome_e_entrada(banco):
    r = srv.registrar_lancamento("100", "Salário", "pix", conta="Inter", categoria="salário", entrada=True, confirmar=True)
    assert r["resultado"][0]["valor"]["centavos"] == 10000 and r["resultado"][0]["categoria"].lower() == "salário"


def test_parcelado_no_cartao(banco):
    r = srv.registrar_lancamento("100", "Tênis", "cartao", parcelas=3, data="2026-01-31", confirmar=True)
    linhas = r["resultado"]
    assert [l["parcela"] for l in linhas] == ["1/3", "2/3", "3/3"]
    assert sum(l["valor"]["centavos"] for l in linhas) == -10000
    assert [l["data"][:7] for l in linhas] == ["2026-01", "2026-02", "2026-03"]
    assert {l["conta"] for l in linhas} == {"Cartão de crédito"}
    assert "em 3x" in gravacao_ia.operacoes(banco)[0]["resumo"]


def test_dinheiro_vai_pra_carteira_sem_conta(banco):
    r = srv.registrar_lancamento("5", "Bala", "dinheiro", confirmar=True)
    assert r["resultado"][0]["conta"] == "Carteira"


def test_erros_claros(banco):
    with pytest.raises(ValueError, match="Informe `conta`"):
        srv.registrar_lancamento("5", "Bala", "pix")
    with pytest.raises(ValueError, match="Categoria 'Inexistente' não existe"):
        srv.registrar_lancamento("5", "Bala", "pix", conta="Inter", categoria="Inexistente", confirmar=True)
    with pytest.raises(ValueError, match="Conta 'Nada' não existe"):
        srv.registrar_lancamento("5", "Bala", "pix", conta="Nada")
    assert banco.execute("SELECT COUNT(*) FROM lancamentos").fetchone()[0] == 0


def test_transferencia_nao_conta_como_gasto(banco):
    hoje = date.today()
    antes = relatorios.resumo_mes(banco, hoje.year, hoje.month)
    r = srv.registrar_transferencia("50,00", "Inter", "Carteira", confirmar=True)
    saida, entrada = r["resultado"]
    assert (saida["valor"]["centavos"], entrada["valor"]["centavos"]) == (-5000, 5000)
    ids = {x["id"] for x in r["resultado"]}
    tids = {t[0] for t in banco.execute(f"SELECT transferencia_id FROM lancamentos WHERE id IN ({','.join(map(str, ids))})")}
    assert len(tids) == 1 and None not in tids
    assert relatorios.resumo_mes(banco, hoje.year, hoje.month) == antes
    assert gravacao_ia.operacoes(banco)[0]["resumo"] == "transferência R$ 50,00 de Inter para Carteira"


def test_transferencia_com_cartao_recusada(banco):
    with pytest.raises(ValueError, match="contas correntes e a carteira"):
        srv.registrar_transferencia("50", "Inter", "Cartão de crédito")


def test_desfazer_restaura_o_banco(banco):
    antes = gravacao_ia.impressao(banco)
    srv.registrar_lancamento("12", "Padaria", "pix", conta="Inter", confirmar=True)
    with srv._banco_rw() as conn:
        assert gravacao_ia.impressao(conn) != antes
    srv.desfazer_ultima_operacao_da_ia()
    with srv._banco_rw() as conn:
        assert gravacao_ia.impressao(conn) == antes


def test_nomes_sem_acento_e_cartao_errado(banco):
    r = srv.registrar_lancamento("10", "Bico", "pix", conta="inter", categoria="salario", entrada=True)
    assert r["resultado"][0]["categoria"] == "Salário"
    with pytest.raises(ValueError, match="não é um cartão"):
        srv.registrar_lancamento("10", "Lanche", "cartao", conta="Inter")
