# meu-cofre com IA (MCP)

O meu-cofre traz um servidor [MCP](https://modelcontextprotocol.io) local. Com ele, uma IA como o Claude Code conversa com as suas finanças usando as próprias funções do app. Ela consulta saldos, faturas e o resumo do mês, importa um extrato e registra um gasto. Tudo passa pelas mesmas regras de conciliação, categorização e cartão da tela, sem SQL escrito à mão.

## O que acontece com os seus dados

- O banco continua só no seu PC. O servidor roda localmente (stdio) e não abre porta nem acessa a internet.
- **O que a IA consulta entra na conversa dela.** Isso inclui saldos, descrições e valores, que passam pelo provedor do modelo, como qualquer coisa que você cola no chat. Se isso não serve pra você, não registre o servidor.
- O servidor não toca em credencial bancária nenhuma. Ele só lê arquivos que você aponta, como um extrato OFX ou PDF.

## Registrar no Claude Code

Na pasta do projeto:

    claude mcp add meu-cofre -- uv --directory /caminho/do/meu-cofre run meu-cofre-mcp

- Ele usa o mesmo banco do app. Pra usar outro, por exemplo o banco de demonstração, passe a variável:

      uv run python scripts/dados_demo.py --db /tmp/demo.db
      claude mcp add meu-cofre-demo -e MEU_COFRE_DB=/tmp/demo.db -- uv --directory /caminho/do/meu-cofre run meu-cofre-mcp

- Instalou com `scripts/instalar.sh`? Aponte `--directory` pra cópia estável (`~/.local/share/meu-cofre/estavel`). Assim o servidor roda a mesma versão do app que você abre, mesmo que você troque de branch na pasta do projeto.
- As ferramentas aparecem numa conversa nova. Confira com `claude mcp get meu-cofre`.

## Ferramentas

**Consultas** (só leitura: o banco é aberto em modo `ro`):

| Ferramenta | O que devolve |
|---|---|
| `contas` | Contas ativas com o saldo de hoje. Nos cartões, a dívida em aberto. |
| `resumo_do_mes` | Em conta, devo, livre até o fim do mês, entradas, saídas, sobra e projeção. |
| `lancamentos` | Lançamentos de um período, com filtro por conta e por trecho da descrição. |
| `gastos_por_categoria` | Gastos do mês por categoria, sem transferências. |
| `faturas` | As faturas de cada cartão: situação, total, vencimento e o que falta pagar. |
| `carteira` | Patrimônio, renda fixa, ações e FIIs, com rendimento e resultado. |
| `a_categorizar` | A fila de lançamentos sem categoria. |

**Gravações** (sempre em dois passos, veja abaixo):

| Ferramenta | O que faz |
|---|---|
| `importar_extrato` | Importa um OFX (Inter, Caixa) ou o PDF do "Extrato por período" da Caixa com a mesma prévia da tela de importação: novas, conciliadas com o que você lançou à mão, dúvidas e diferença de saldo. |
| `registrar_lancamento` | Gasto ou receita por pix, débito, cartão (com parcelas), dinheiro ou boleto. Sem categoria, usa as suas regras. |
| `registrar_transferencia` | Dinheiro entre conta corrente e carteira. Não conta como gasto nem receita. |
| `registrar_operacao_rv` | Compra, venda ou provento (dividendo, JCP, rendimento) de ação ou FII, com ou sem conta, igual ao app. Ticker novo entra pela compra. |

**Histórico:**

| Ferramenta | O que faz |
|---|---|
| `operacoes_da_ia` | O que a IA gravou: quando, com qual ferramenta, um resumo e se foi desfeito. |
| `desfazer_ultima_operacao_da_ia` | Volta o banco ao estado de antes da última gravação da IA. |

Os valores saem em centavos e em reais (`{"centavos": -3500, "brl": "-R$ 35,00"}`). Negativo é saída. As datas saem em `AAAA-MM-DD`. Nomes de conta e categoria não distinguem maiúsculas nem acentos ("salario" acha "Salário").

## Como funciona uma gravação

1. **Prévia.** A IA chama a ferramenta sem `confirmar`. A operação roda inteira numa cópia do banco em memória, e a resposta mostra exatamente o que aconteceria. Nada é gravado.
2. **Você decide.** A IA mostra a prévia e pergunta. No extrato, as dúvidas trazem os lançamentos candidatos, e você escolhe com qual casar cada linha. Ou importa a linha como nova.
3. **Confirmação.** A IA chama de novo, com os mesmos argumentos mais `confirmar=True`. Aí o servidor:
   - faz um backup do banco em `backups/` (com `-ia` no nome);
   - grava;
   - marca os lançamentos novos com a operação da IA (`lancamentos.operacao_ia_id`);
   - registra tudo em `operacoes_ia`.

   Se algo falha no meio, o banco volta ao backup.
4. **Desfazer.** `desfazer_ultima_operacao_da_ia` restaura o backup da última gravação, e isso desfaz também as conciliações, não só os lançamentos novos. Por segurança, **só funciona se o banco não mudou depois**, nem pelo app. Se mudou, a ferramenta recusa e a correção é pelo app. Dá pra desfazer em sequência, da mais nova pra mais antiga.

## Exemplos de conversa

- "Quanto tenho livre até o fim do mês?"
- "Quanto gastei com delivery em novembro?"
- "Importa o extrato em ~/Downloads/extrato.ofx." → prévia → "pode confirmar"
- "Importa o PDF da Caixa em ~/Downloads/extrato.pdf; a linha 4 é o almoço que lancei à mão."
- "Gastei 35 de Uber no pix do Inter." → prévia → "confirma"
- "Comprei um fone de 300 no cartão em 3x."
- "Transferi 500 do Inter pra carteira."
- "Desfaz a última coisa que você gravou."

## Problemas comuns

- **"O banco é da versão X e este servidor espera a Y"**: o servidor nunca migra o banco. Abra o app da mesma versão uma vez (a migração roda lá, com backup) e tente de novo.
- **"Banco não encontrado"**: confira o `MEU_COFRE_DB` no `claude mcp add`, ou abra o app uma vez pra ele criar o banco.
- **Desfazer recusado**: alguma coisa mudou no banco depois da gravação da IA, por exemplo uma edição no app. Corrija pelo app.
- **Gravou com o app aberto**: a tela não se atualiza sozinha. Feche e abra o app.
