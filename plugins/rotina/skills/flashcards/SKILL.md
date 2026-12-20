---
name: flashcards
description: Cria flashcards a partir de PDF, lei seca, julgado, anotação ou erros de questões, em arquivo importável. Use quando pedir flashcards ou cartões.
model: gemini-helium-medium
effort: medium
---

# Flashcards

## Execução
- Até 10 cartões de texto já presente na conversa: faça direto.
- Arquivo ou lote maior: delegue a `rotina:redator`, passando caminho, páginas, matéria e as regras abaixo. Um agente por material.

## Regras dos cartões
- Uma ideia por cartão; resposta curta.
- Priorize prazos, exceções, competências, distinções que a banca troca e os erros de `estudos/erros.md`.
- Só do material fornecido. Sem material, avise que o conteúdo precisa de conferência e marque [CONFERIR].
- Referência (artigo, súmula ou página) no verso.

## Saída
Acrescente em `estudos/flashcards/<materia>.csv`, UTF-8, colunas `frente;verso;tags`, texto entre aspas. Não repita cartão já existente. Informe só o caminho e a quantidade.
