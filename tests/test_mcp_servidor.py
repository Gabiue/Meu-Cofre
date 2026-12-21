"""Servidor MCP: as ferramentas batem com as funções do app e o banco é aberto só pra leitura."""

import asyncio
import importlib.util
import sqlite3
from datetime import date
from pathlib import Path

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from meu_cofre import lancamentos as lanc, mcp_servidor as srv, relatorios

RAIZ = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def banco_demo(tmp_path_factory):
    caminho = tmp_path_factory.mktemp("mcp") / "demo.db"
    spec = importlib.util.spec_from_file_location("dados_demo", RAIZ / "scripts" / "dados_demo.py")
    demo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(demo)
    demo.main(["--db", str(caminho)])
    return caminho


@pytest.fixture
def demo(banco_demo, monkeypatch):
    monkeypatch.setenv("MEU_COFRE_DB", str(banco_demo))
    return banco_demo


def test_resumo_bate_com_relatorios(demo):
    hoje = date.today()
    r = srv.resumo_do_mes()
    with srv._banco() as conn:
        assert r["em_conta"]["centavos"] == relatorios.em_conta(conn, hoje)
        assert r["devo"]["centavos"] == relatorios.devo(conn)
        assert r["livre_ate_fim_do_mes"]["centavos"] == relatorios.livre_ate_fim_do_mes(conn, hoje)
        mes = relatorios.resumo_mes(conn, hoje.year, hoje.month)
    assert r["entradas"]["centavos"] == mes.entradas and r["saidas"]["centavos"] == mes.saidas
    assert r["em_conta"]["brl"] == lanc.formatar_brl(r["em_conta"]["centavos"])


def test_lancamentos_e_gastos(demo):
    hoje = date.today()
    ini, fim = hoje.replace(day=1).isoformat(), hoje.isoformat()
    res = srv.lancamentos(ini, fim)
    with srv._banco() as conn:
        df = lanc.listar(conn, date.fromisoformat(ini), hoje)
    assert res["total"] == len(df) > 0
    assert res["itens"][0]["data"] == df.iloc[0]["data"].date().isoformat()
    primeiro = res["itens"][0]["descricao"]
    assert all(primeiro.lower() in i["descricao"].lower() for i in srv.lancamentos(ini, fim, texto=primeiro)["itens"])
    with pytest.raises(ValueError):
        srv.lancamentos(ini, fim, conta="não existe")
    assert srv.gastos_por_categoria(hoje.year, hoje.month) is not None


def test_demais_ferramentas(demo):
    nomes = {c["tipo"] for c in srv.contas()}
    assert "cartao" in nomes
    assert all(("divida" in c) == (c["tipo"] == "cartao") for c in srv.contas())
    assert srv.faturas()
    cart = srv.carteira()
    assert cart["patrimonio"]["total"]["centavos"] >= 0
    assert isinstance(srv.a_categorizar(), list)


def test_ferramentas_listadas():
    nomes = {t.name for t in asyncio.run(srv.mcp.list_tools())}
    assert nomes == {"contas", "resumo_do_mes", "lancamentos", "gastos_por_categoria", "faturas", "carteira", "a_categorizar",
                     "operacoes_da_ia", "desfazer_ultima_operacao_da_ia", "importar_extrato",
                     "registrar_lancamento", "registrar_transferencia", "registrar_operacao_rv"}



def test_erro_de_validacao_chega_pelo_protocolo(monkeypatch, tmp_path):
    monkeypatch.setenv("MEU_COFRE_DB", str(tmp_path / "nao-existe.db"))
    with pytest.raises(ToolError, match="Banco não encontrado"):
        asyncio.run(srv.mcp.call_tool("contas", {}))


def test_bug_continua_generico_pelo_protocolo(monkeypatch):
    def quebra():
        raise KeyError("detalhe interno")

    monkeypatch.setattr(srv, "_banco", quebra)
    with pytest.raises(ToolError) as erro:
        asyncio.run(srv.mcp.call_tool("contas", {}))
    assert "detalhe interno" not in str(erro.value)

def test_conexao_somente_leitura(demo):
    with srv._banco() as conn, pytest.raises(sqlite3.OperationalError, match="readonly"):
        conn.execute("DELETE FROM lancamentos")


def test_carteira_nao_escreve_no_arquivo(demo):
    antes = demo.read_bytes()
    srv.carteira()
    assert demo.read_bytes() == antes


def test_banco_inexistente_nao_e_criado(tmp_path, monkeypatch):
    alvo = tmp_path / "nao-existe.db"
    monkeypatch.setenv("MEU_COFRE_DB", str(alvo))
    with pytest.raises(RuntimeError, match="Banco não encontrado"):
        srv.contas()
    assert not alvo.exists()


def test_versao_diferente_nao_e_migrada(tmp_path, monkeypatch):
    alvo = tmp_path / "velho.db"
    c = sqlite3.connect(alvo)
    c.execute("PRAGMA user_version = 1")
    c.execute("CREATE TABLE x (a)")
    c.commit()
    c.close()
    antes = alvo.read_bytes()
    monkeypatch.setenv("MEU_COFRE_DB", str(alvo))
    with pytest.raises(RuntimeError, match="abra o app desta versão primeiro para migrar"):
        srv.contas()
    assert alvo.read_bytes() == antes
