"""Extrato da Caixa em PDF (#81): o texto do "Extrato por período" do app vira o mesmo Extrato do OFX. Dados falsos."""

from datetime import date

import pytest
from conftest import id_conta
from PySide6.QtWidgets import QApplication

from meu_cofre import importar_ofx, importar_pdf_caixa, lancamentos
from meu_cofre.importar_ofx import ImportacaoErro

# Como o QtPdf devolve o texto do PDF compartilhado pelo app (uma informação por linha). Nomes e valores inventados.
TEXTO = """Extrato por Período
Ordenar
02 de Dezembro de 2026, Quarta-feira
30 de Novembro de 2026, Segunda-feira
Compartilhar
Voltar
Cred Pix Chave
Fulana de
Tal
R$ 80,00
02DEZ
Deb Pix Qr Cod Din
12.345.678 Padaria
Pao Quente
-R$ 12,50
02DEZ
Saldo do dia R$ 167,50
Deb Pix Ins Manual
Dados
Ciclano Silva
-R$ 1.000,00
30NOV
Debito Pix
Automatico
Academia Exemplo
-R$ 99,90
30NOV
Saldo do dia R$ 100,00
Saldo Anterior R$ 1.199,90
"""

# A outra tela do app ("Extrato", com o saldo atual no topo), cruzando a virada do ano.
TEXTO_COM_SALDO_ATUAL = """Extrato
Ordenar
05 de Janeiro de 2027, Terça-feira
29 de Dezembro de 2026, Terça-feira
Consulta
agendamento Compartilhar
Extrato Extrato por período Lançamentos Futuros
Saldo Atual
R$ 50,00
Detalhes do Saldo
Pagamento de Boleto
Cartoes Caixa Elo PF
-R$ 200,00
05JAN
Saldo do dia R$ 50,00
Cred Pix Chave
Beltrano
R$ 250,00
29DEZ
Saldo do dia R$ 250,00
"""


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_le_movimentos_valores_e_datas():
    e = importar_pdf_caixa.interpretar(TEXTO)
    assert (e.banco, e.fid) == ("Caixa", "104")
    assert [(t.data, t.valor_centavos, t.descricao) for t in e.transacoes] == [
        (date(2026, 12, 2), 8000, "Fulana de Tal"),
        (date(2026, 12, 2), -1250, "Padaria Pao Quente"),  # o CNPJ/CPF do começo sai
        (date(2026, 11, 30), -100000, "Ciclano Silva"),  # "Dados" é do histórico, não do nome
        (date(2026, 11, 30), -9990, "Academia Exemplo"),  # idem "Automatico"
    ]
    assert e.transacoes[2].descricao_original == "Deb Pix Ins Manual Dados · Ciclano Silva"
    assert [t.tipo for t in e.transacoes] == ["CREDIT", "DEBIT", "DEBIT", "DEBIT"]
    assert (e.inicio, e.fim) == (date(2026, 11, 30), date(2026, 12, 2))
    assert (e.saldo_centavos, e.saldo_data) == (16750, date(2026, 12, 2))  # o saldo do dia mais recente


def test_tela_com_saldo_atual_e_virada_de_ano():
    e = importar_pdf_caixa.interpretar(TEXTO_COM_SALDO_ATUAL)
    assert [(t.data, t.valor_centavos, t.descricao) for t in e.transacoes] == [
        (date(2027, 1, 5), -20000, "Cartoes Caixa Elo PF"),
        (date(2026, 12, 29), 25000, "Beltrano"),  # o ano vem do título do dia, não do ano do extrato
    ]
    assert (e.saldo_centavos, e.saldo_data) == (5000, date(2027, 1, 5))


@pytest.mark.parametrize("texto, trecho", [
    ("Extrato de conta do Banco Qualquer\nR$ 10,00", "Extrato por período"),  # sem os títulos dos dias da Caixa
    ("02 de Dezembro de 2026, Quarta-feira\nSaldo Anterior R$ 10,00", "nenhum movimento"),
])
def test_texto_que_nao_e_o_extrato_avisa(texto, trecho):
    with pytest.raises(ImportacaoErro, match=trecho):
        importar_pdf_caixa.interpretar(texto)


def test_previa_concilia_o_lancado_a_mao_e_confere_o_saldo(conn):
    caixa = id_conta(conn, "Caixa")
    lancamentos.registrar(conn, entrada=False, valor_centavos=1250, descricao="Pão", categoria_id=None,
                          metodo="pix", conta_id=caixa, data=date(2026, 12, 2))
    e = importar_pdf_caixa.interpretar(TEXTO)
    assert importar_ofx.conta_sugerida(conn, e) == caixa
    p = importar_ofx.prever(conn, e, caixa, hoje=date(2026, 12, 3))
    # o pão já estava lançado; o que é de antes do primeiro lançamento do banco fica de fora, como no OFX (#53)
    assert [i.situacao for i in p.itens] == ["nova", "conciliada", "antes", "antes"]
    importar_ofx.confirmar(conn, p)
    de_novo = importar_ofx.prever(conn, importar_pdf_caixa.interpretar(TEXTO), caixa, hoje=date(2026, 12, 3))
    assert [i.situacao for i in de_novo.itens] == ["ja", "ja", "antes", "antes"]  # de novo: nada se repete


def _pdf(caminho, texto):
    """Gera um PDF de texto de verdade (sem dado real no repositório): uma linha do texto por linha do PDF."""
    from PySide6.QtGui import QPainter, QPdfWriter

    escritor = QPdfWriter(str(caminho))
    pintor = QPainter(escritor)
    for n, linha in enumerate(texto.splitlines()):
        pintor.drawText(200, 300 + n * 250, linha)
    pintor.end()


def test_le_o_pdf_de_verdade(app, tmp_path):
    caminho = tmp_path / "extrato.pdf"
    _pdf(caminho, TEXTO)
    e = importar_pdf_caixa.ler(caminho)
    assert len(e.transacoes) == 4 and e.saldo_centavos == 16750


def test_pdf_sem_texto_avisa(app, tmp_path):
    from PySide6.QtGui import QPainter, QPdfWriter

    caminho = tmp_path / "imagem.pdf"
    escritor = QPdfWriter(str(caminho))  # guardado: o Qt cai se ele sumir enquanto o pintor desenha
    pintor = QPainter(escritor)
    pintor.drawRect(100, 100, 500, 500)  # só desenho, nenhum texto (como o extrato mensal, que é imagem)
    pintor.end()
    with pytest.raises(ImportacaoErro, match="imagem"):
        importar_pdf_caixa.ler(caminho)


def test_janela_de_importar_aceita_o_pdf_da_caixa(app, conn, tmp_path):
    from meu_cofre.ui.dialogo_importar_ofx import DialogoImportarOfx

    caminho = tmp_path / "extrato.pdf"
    _pdf(caminho, TEXTO)
    d = DialogoImportarOfx(conn, hoje=date(2026, 12, 3))
    assert d.carregar(caminho)
    assert d.conta.currentText() == "Caixa" and d.previa is not None and len(d.previa.itens) == 4
    imagem = tmp_path / "imagem.pdf"
    imagem.write_bytes(b"%PDF-1.4 nada")  # não é um PDF que dê pra ler
    assert not d.carregar(imagem) and not d.erro.isHidden()
