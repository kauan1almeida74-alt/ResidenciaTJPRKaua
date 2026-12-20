---
name: erros-questoes
description: Analisa questões erradas no Qconcursos ou no Estratégia, explica o motivo e registra no caderno de erros. Use quando colar questões ou um resultado do dia.
model: gemini-helium-medium
effort: medium
---

# Caderno de erros

Faça direto, sem subagente. Não gere questões no lugar das plataformas, salvo pedido.

Para cada erro colado:
1. Explique em até 4 linhas por que a correta está certa e por que a marcada está errada.
2. Classifique: não sabia, confundi, desatenção ou pegadinha.
3. Acrescente uma linha em `estudos/erros.md`: `data | matéria | tema | tipo | regra em uma frase`.

Se o gabarito parecer errado ou depender de mudança recente, delegue só esse ponto a `rotina:conferente`.

Tema errado 3 vezes ou mais: avise e ofereça `flashcards`.
