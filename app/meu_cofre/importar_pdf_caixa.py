"""Extrato da Caixa em PDF: o "Extrato por período" do app da Caixa, compartilhado como PDF (#81).

A Caixa não dá OFX. O PDF de texto do app vira o mesmo `Extrato` do OFX, e daí a prévia de sempre cuida do resto
(conciliação, duplicados e a conferência do saldo). O texto sai do QtPdf, que já vem no PySide6.

Cada movimento aparece assim no texto (uma informação por linha):

    Deb Pix Qr Cod Din          <- histórico
    Ifood.com Agencia de        <- favorecido (0 ou mais linhas)
    Restaurantes Online
    -R$ 167,47                  <- valor (com "-" na saída)
    06NOV                       <- dia e mês

Os anos vêm dos títulos dos dias ("06 de Novembro de 2026, Sexta-feira"), e o saldo de cada dia vem em
"Saldo do dia R$ 473,46". O saldo do extrato é o do dia mais recente.
"""

import re
import unicodedata
from datetime import date
from pathlib import Path

from meu_cofre.importar_ofx import Extrato, ImportacaoErro, Transacao, _centavos

MESES = {"JAN": 1, "FEV": 2, "MAR": 3, "ABR": 4, "MAI": 5, "JUN": 6, "JUL": 7, "AGO": 8, "SET": 9, "OUT": 10, "NOV": 11, "DEZ": 12}
RE_TITULO_DIA = re.compile(r"^(\d{1,2}) de ([a-zç]+) de (\d{4})\b", re.IGNORECASE)
RE_VALOR = re.compile(r"^(-?)R\$\s*([\d.]+,\d{2})$")
RE_DIA_MES = re.compile(r"^(\d{2})([A-Z]{3})$")
RE_SALDO_DIA = re.compile(r"^Saldo do dia\s+(-?)R\$\s*([\d.]+,\d{2})$")
RE_DOCUMENTO = re.compile(r"^[\d.\-/]+\s+")  # "67.049.385 Adrian ..." -> "Adrian ..."
# Históricos que o app quebra em duas linhas: a segunda é do histórico, não do favorecido.
HISTORICO_EM_DUAS_LINHAS = {"deb pix ins manual": "dados", "debito pix": "automatico"}
# Linhas da própria tela do app que vêm junto no PDF (botões e títulos): nunca são parte de um movimento.
TELA = {
    "extrato", "extrato por periodo", "ordenar", "compartilhar", "voltar", "consulta", "agendamento compartilhar",
    "extrato extrato por periodo lancamentos futuros", "detalhes do saldo", "saldo atual", "saldo anterior",
}


def _sem_acento(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower().strip()


def _mes_do_nome(nome: str) -> int | None:
    return MESES.get(_sem_acento(nome)[:3].upper())


def _ano_do_mes(anos: dict[tuple[int, int], int], mes: int) -> int:
    """Ano de um dia sem título próprio: o de outro dia do mesmo mês (ou o mais recente do extrato)."""
    do_mes = [a for (_d, m), a in anos.items() if m == mes]
    return max(do_mes or anos.values())


def _valor(sinal: str, numero: str) -> int:
    return -_centavos(numero) if sinal else _centavos(numero)


def interpretar(texto: str) -> Extrato:
    """O texto do PDF -> `Extrato` (banco 104, sem FITID: a prévia usa data, valor e descrição). ImportacaoErro se
    não houver nenhum movimento reconhecível (ex.: PDF que é imagem, ou de outro banco)."""
    linhas = [linha.strip() for linha in texto.splitlines() if linha.strip()]
    anos: dict[tuple[int, int], int] = {}
    for linha in linhas:
        if (m := RE_TITULO_DIA.match(linha)) and (mes := _mes_do_nome(m.group(2))):
            anos[(int(m.group(1)), mes)] = int(m.group(3))
    if not anos:
        raise ImportacaoErro(
            "Não achei o extrato da Caixa nesse PDF. Use o \"Extrato por período\" do app da Caixa, compartilhado "
            "como PDF (o extrato mensal do internet banking vem como imagem e não dá pra ler)."
        )
    transacoes: list[Transacao] = []
    bloco: list[str] = []  # histórico e favorecido do movimento em leitura
    valor: int | None = None
    saldo: int | None = None
    saldo_data: date | None = None
    for linha in linhas:
        if RE_TITULO_DIA.match(linha) or _sem_acento(linha) in TELA:
            bloco, valor = [], None  # título ou botão: nada antes dele pertence ao próximo movimento
            continue
        if m := RE_SALDO_DIA.match(linha):
            if saldo is None:  # o primeiro saldo do dia é o do dia mais recente
                saldo = _valor(m.group(1), m.group(2))
                saldo_data = transacoes[-1].data if transacoes else None
            bloco, valor = [], None
            continue
        if m := RE_VALOR.match(linha):
            valor = _valor(m.group(1), m.group(2)) if bloco else None  # valor sem histórico antes é saldo solto
            continue
        if valor is not None and (m := RE_DIA_MES.match(linha)) and m.group(2) in MESES:
            dia, mes = int(m.group(1)), MESES[m.group(2)]
            ano = anos.get((dia, mes)) or _ano_do_mes(anos, mes)
            if len(bloco) > 1 and HISTORICO_EM_DUAS_LINHAS.get(_sem_acento(bloco[0])) == _sem_acento(bloco[1]):
                bloco = [f"{bloco[0]} {bloco[1]}", *bloco[2:]]
            historico, favorecido = bloco[0], RE_DOCUMENTO.sub("", " ".join(bloco[1:])).strip()
            transacoes.append(Transacao(
                fitid="", data=date(ano, mes, dia), valor_centavos=valor,
                descricao=favorecido or historico,
                descricao_original=f"{historico} · {favorecido}" if favorecido else historico,
                tipo="CREDIT" if valor > 0 else "DEBIT",
            ))
            bloco, valor = [], None
            continue
        bloco.append(linha)
    if not transacoes:
        raise ImportacaoErro("O PDF da Caixa não tem nenhum movimento no período.")
    datas = [t.data for t in transacoes]
    return Extrato(banco="Caixa", fid="104", inicio=min(datas), fim=max(datas),
                   saldo_centavos=saldo, saldo_data=saldo_data or max(datas), transacoes=transacoes)


def ler(caminho: Path | str) -> Extrato:
    """Lê o PDF com o QtPdf (precisa de um QApplication, como o resto da interface) e interpreta o texto."""
    from PySide6.QtPdf import QPdfDocument

    documento = QPdfDocument()
    documento.load(str(caminho))
    if documento.status() != QPdfDocument.Status.Ready:
        raise ImportacaoErro("Não consegui abrir esse PDF.")
    texto = "\n".join(documento.getAllText(i).text() for i in range(documento.pageCount()))
    if not texto.strip():
        raise ImportacaoErro(
            "Esse PDF é uma imagem, sem texto. Use o \"Extrato por período\" do app da Caixa, compartilhado como PDF."
        )
    return interpretar(texto)
