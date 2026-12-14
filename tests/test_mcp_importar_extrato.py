"""Ferramenta MCP importar_extrato: prévia sem gravar, confirmar igual ao app, desfazer, dúvidas e erros. Dados falsos."""

import shutil
from datetime import date
from pathlib import Path

import pytest
from conftest import id_conta
from fixtures import extrato_ofx_falso as falso

from meu_cofre import db, gravacao_ia, importar_ofx as ofx, lancamentos as lanc, mcp_servidor as srv


@pytest.fixture
def banco(conn, monkeypatch):
    caminho = Path(conn.execute("PRAGMA database_list").fetchone()["file"])
    monkeypatch.setenv("MEU_COFRE_DB", str(caminho))
    return conn


@pytest.fixture
def inter(tmp_path):
    return falso.inter(tmp_path / "inter.ofx")


def _total(conn):
    return conn.execute("SELECT COUNT(*) FROM lancamentos").fetchone()[0]


def test_previa_nao_grava_e_bate_com_prever(banco, inter):
    caminho = Path(banco.execute("PRAGMA database_list").fetchone()["file"])
    antes = caminho.read_bytes()
    r = srv.importar_extrato(str(inter))
    assert r["previa"] is True and caminho.read_bytes() == antes
    direto = ofx.prever(banco, ofx.ler(inter), id_conta(banco, "Inter"))
    d = r["resultado"]["previa"]
    assert (d["novas"], d["conciliadas"], d["a_gravar"]) == (len(direto.novas), len(direto.conciliadas), direto.a_gravar) == (4, 0, 4)
    assert r["resultado"]["conta"] == "Inter"
    assert all(i["destino"] == "nova" and "posicao" in i for i in d["itens"])


def test_confirmar_igual_ao_app_registra_e_marca(banco, inter, tmp_path):
    copia = tmp_path / "copia.db"
    shutil.copy(Path(banco.execute("PRAGMA database_list").fetchone()["file"]), copia)
    outro = db.conectar(copia)
    esperado = ofx.confirmar(outro, ofx.prever(outro, ofx.ler(inter), id_conta(outro, "Inter"), arquivo=inter.name))
    outro.close()

    r = srv.importar_extrato(str(inter), confirmar=True)
    assert r["resultado"]["resultado"] == esperado
    ops = gravacao_ia.operacoes(banco)
    assert len(ops) == 1 and "4 novas" in ops[0]["resumo"]
    marcados = banco.execute("SELECT COUNT(*) FROM lancamentos WHERE operacao_ia_id = ?", (r["operacao"],)).fetchone()[0]
    assert marcados == esperado["novas"] == 4


def test_reimportar_nao_duplica(banco, inter):
    srv.importar_extrato(str(inter), conta="inter", confirmar=True)  # nome sem distinguir maiúsculas
    total = _total(banco)
    r = srv.importar_extrato(str(inter), confirmar=True)
    assert _total(banco) == total and r["resultado"]["resultado"]["novas"] == 0


def test_desfazer_restaura(banco, inter):
    antes = gravacao_ia.impressao(banco)
    srv.importar_extrato(str(inter), confirmar=True)
    assert gravacao_ia.impressao(banco) != antes
    srv.desfazer_ultima_operacao_da_ia()
    assert gravacao_ia.impressao(banco) == antes


def test_duvida_resolvida_com_chave_em_texto(banco, inter):
    cc = id_conta(banco, "Inter")
    for dia in (2, 4):  # dois manuais de mesmo valor perto da transação de 45,90: dúvida
        lanc.registrar(banco, entrada=False, valor_centavos=4590, descricao="Mercado à mão", categoria_id=None,
                       metodo="pix", conta_id=cc, data=date(2026, 10, dia))
    r = srv.importar_extrato(str(inter))["resultado"]["previa"]
    duvida = next(i for i in r["itens"] if i["situacao"] == "duvida")
    assert len(duvida["candidatos"]) == 2
    escolhido = duvida["candidatos"][1]["id"]
    res = srv.importar_extrato(str(inter), escolhas={str(duvida["posicao"]): escolhido}, confirmar=True)["resultado"]["resultado"]
    assert res["conciliadas"] == 1 and res["novas"] == 2  # a de 01/10 fica "antes" do início do uso
    assert banco.execute("SELECT conferido FROM lancamentos WHERE id = ?", (escolhido,)).fetchone()[0] == 1


def test_conta_desconhecida_e_sem_conta(banco, inter):
    with pytest.raises(ValueError, match="não existe"):
        srv.importar_extrato(str(inter), conta="Nenhuma")
    banco.execute("UPDATE contas SET banco = NULL")
    banco.commit()
    with pytest.raises(ValueError, match="informe `conta`"):
        srv.importar_extrato(str(inter))


def test_pdf_da_caixa_igual_ao_app(banco, tmp_path, monkeypatch):
    from test_importar_pdf_caixa import TEXTO

    from meu_cofre import importar_pdf_caixa

    monkeypatch.setattr(importar_pdf_caixa, "ler", lambda caminho: importar_pdf_caixa.interpretar(TEXTO))  # o PDF de verdade é testado lá
    caixa = id_conta(banco, "Caixa")
    lanc.registrar(banco, entrada=False, valor_centavos=1250, descricao="Pão", categoria_id=None,
                   metodo="pix", conta_id=caixa, data=date(2026, 12, 2))
    r = srv.importar_extrato(str(tmp_path / "extrato.pdf"), confirmar=True)["resultado"]
    assert r["conta"] == "Caixa"
    assert (r["resultado"]["novas"], r["resultado"]["conciliadas"]) == (1, 1)
