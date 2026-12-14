"""Gravação segura pela IA: prévia não persiste, confirmar faz backup + registro, desfazer só se nada mudou."""

import asyncio
import importlib.util
from datetime import date
from pathlib import Path

import pytest

from meu_cofre import db, gravacao_ia, lancamentos as lanc, mcp_servidor as srv

RAIZ = Path(__file__).resolve().parents[1]


@pytest.fixture
def banco(tmp_path):
    caminho = tmp_path / "demo.db"
    spec = importlib.util.spec_from_file_location("dados_demo", RAIZ / "scripts" / "dados_demo.py")
    demo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(demo)
    demo.main(["--db", str(caminho)])
    conn = db.conectar(caminho)
    yield conn
    conn.close()


def _lancar(conn, descricao="Teste IA"):
    conta = conn.execute("SELECT id FROM contas WHERE tipo = 'corrente' LIMIT 1").fetchone()["id"]
    return lanc.registrar(
        conn, entrada=False, valor_centavos=1234, descricao=descricao, categoria_id=None,
        metodo="pix", conta_id=conta, data=date.today(),
    )


def _total(conn):
    return conn.execute("SELECT COUNT(*) FROM lancamentos").fetchone()[0]


def test_previa_nao_persiste(banco):
    caminho = Path(banco.execute("PRAGMA database_list").fetchone()["file"])
    antes = caminho.read_bytes()
    r = gravacao_ia.gravar(banco, "teste", "um lançamento", _lancar)
    assert r["previa"] is True and r["resultado"]
    assert caminho.read_bytes() == antes
    assert banco.execute("SELECT COUNT(*) FROM operacoes_ia").fetchone()[0] == 0
    assert not (caminho.parent / "backups").exists() or not list((caminho.parent / "backups").glob("*-ia.db"))


def test_confirmar_faz_backup_registra_e_marca(banco):
    antes = _total(banco)
    r = gravacao_ia.gravar(banco, "teste", "um lançamento", _lancar, confirmar=True)
    assert Path(r["backup"]).is_file()
    assert _total(banco) == antes + 1
    assert banco.execute("SELECT COUNT(*) FROM lancamentos WHERE operacao_ia_id = ?", (r["operacao"],)).fetchone()[0] == 1
    assert [o["id"] for o in gravacao_ia.operacoes(banco)] == [r["operacao"]]


def test_erro_no_aplicar_nao_deixa_rastro(banco):
    antes, total = gravacao_ia.impressao(banco), _total(banco)

    def falha(conn):
        _lancar(conn)  # registrar() já deu commit: o estado tem que voltar mesmo assim
        raise ValueError("boom")

    with pytest.raises(ValueError, match="boom"):
        gravacao_ia.gravar(banco, "teste", "x", falha, confirmar=True)
    assert _total(banco) == total
    assert gravacao_ia.impressao(banco) == antes
    assert gravacao_ia.operacoes(banco) == []


def test_desfazer_restaura_e_guarda_o_historico(banco):
    antes = gravacao_ia.impressao(banco)
    gravacao_ia.gravar(banco, "teste", "um lançamento", _lancar, confirmar=True)
    assert gravacao_ia.impressao(banco) != antes
    gravacao_ia.desfazer(banco)
    assert gravacao_ia.impressao(banco) == antes
    ops = gravacao_ia.operacoes(banco)
    assert len(ops) == 1 and ops[0]["desfeita"] is True
    with pytest.raises(RuntimeError, match="Não há operação"):
        gravacao_ia.desfazer(banco)


def test_desfazer_recusa_se_o_banco_mudou(banco):
    gravacao_ia.gravar(banco, "teste", "um lançamento", _lancar, confirmar=True)
    _lancar(banco, "mudança manual")
    total = _total(banco)
    with pytest.raises(RuntimeError, match="desfaça pelo app"):
        gravacao_ia.desfazer(banco)
    assert _total(banco) == total


def test_desfazer_sem_operacao(banco):
    with pytest.raises(RuntimeError, match="Não há operação"):
        gravacao_ia.desfazer(banco)


def test_ferramentas_mcp_de_operacoes(banco, monkeypatch):
    caminho = Path(banco.execute("PRAGMA database_list").fetchone()["file"])
    monkeypatch.setenv("MEU_COFRE_DB", str(caminho))
    gravacao_ia.gravar(banco, "teste", "um lançamento", _lancar, confirmar=True)
    assert [o["ferramenta"] for o in srv.operacoes_da_ia()] == ["teste"]
    assert srv.desfazer_ultima_operacao_da_ia()["ferramenta"] == "teste"
    assert asyncio.run(srv.mcp.list_tools())


def test_duas_operacoes_seguidas_desfazem_na_ordem(banco):
    antes = gravacao_ia.impressao(banco)
    a = gravacao_ia.gravar(banco, "teste", "um", _lancar, confirmar=True)
    b = gravacao_ia.gravar(banco, "teste", "dois", _lancar, confirmar=True)
    assert a["backup"] != b["backup"]  # mesmo segundo: o segundo backup não pode sobrescrever o primeiro
    gravacao_ia.desfazer(banco)
    gravacao_ia.desfazer(banco)
    assert gravacao_ia.impressao(banco) == antes
