# Plugin "rotina"

Estudos para TRT, advocacia e organização pessoal no Claude Code.

## Instalar

Numa sessão do `claude` no terminal:

```
/plugin marketplace add "C:\Users\Dell\OneDrive\Área de Trabalho\Habilidades"
/plugin install rotina@habilidades
```

Depois, abra uma sessão nova nesta pasta.

Neste computador o comando `claude` não foi encontrado, então o plugin foi registrado direto em `C:\Users\Dell\.claude\settings.json`. Os comandos acima não são necessários. Para desativar, mude `"rotina@habilidades"` para `false` nesse arquivo. Se mover esta pasta, atualize o caminho lá.

## Skills

| Comando | Para quê | Subagente |
|---|---|---|
| /rotina:cronograma-semana | planejar a semana | nenhum |
| /rotina:flashcards | criar cartões (CSV) | redator, em lotes grandes |
| /rotina:erros-questoes | analisar erros | conferente, só na dúvida |
| /rotina:discursiva | treinar e corrigir | corretor |
| /rotina:lei-e-juris | lei seca e jurisprudência | conferente, se precisar |
| /rotina:resumo-pdf | resumir apostilas | leitor |
| /rotina:peca-juridica | documentos do trabalho | redator, conferente, corretor |
| /rotina:revisao-semana | balanço e prioridades | nenhum |

## Subagentes

| Agente | Modelo | Papel |
|---|---|---|
| leitor | Haiku | ler volume |
| redator | Sonnet (esforço baixo) | produzir lotes e rascunhos |
| conferente | Sonnet (esforço médio) | checar fonte oficial |
| corretor | Opus | corrigir discursiva e peça |

## Economia

- Use Sonnet como modelo da conversa.
- Tarefa pequena é feita direto: cada subagente começa do zero e custa para se situar.
- Um assunto por conversa; o histórico fica nos arquivos `estudos/` e `pessoal/`.
- PDF sempre por trecho ou tema.
- Opus só em discursiva e em documento que vai ser enviado.

## O que veio do Simpress

Separação por papel e modelo, e delegação com recorte curto e resposta curta. Ficou de fora a regra de delegar tudo (maestro obrigatório a cada pedido), porque gasta mais.

## Sigilo

Não coloque dados de clientes nos arquivos desta pasta: ela está no OneDrive.
