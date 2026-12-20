---
name: discursiva
description: Propõe ou corrige a questão discursiva do dia para concursos de TRT. Use para treinar ou corrigir redação discursiva.
model: gemini-4-neon-medium
effort: medium
---

# Discursiva

## Propor
Faça direto. Prefira enunciado que a pessoa trouxer (Estratégia ou prova antiga). Se criar um, diga que é inédito, informe o limite de linhas e não antecipe a resposta.

## Corrigir
Delegue uma única vez a `rotina:corretor`, passando enunciado, resposta completa, cargo, limite de linhas e espelho, se houver.

Entregue a correção como veio. Se o "A conferir" afetar a nota, delegue esses itens a `rotina:conferente`.

Registre em `estudos/progresso.md`: `data | discursiva | matéria | nota | principal falha`.
