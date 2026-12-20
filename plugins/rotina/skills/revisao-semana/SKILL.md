---
name: revisao-semana
description: Faz o balanço da semana de estudo, trabalho e compromissos pessoais e define as prioridades da próxima. Use no fechamento ou na abertura da semana.
model: gemini-helium-medium
effort: medium
---

# Revisão da semana

Faça direto, sem subagente.

1. Leia `estudos/cronograma.md`, `estudos/erros.md`, `estudos/progresso.md` e `pessoal/tarefas.md`, se existirem. Dos registros longos, só os últimos 7 dias.
2. Pergunte em uma mensagem: horas cumpridas, o que travou, prazos de trabalho e compromissos da semana que vem.
3. Devolva: cumprido x planejado; 3 matérias fracas; percentual do edital coberto, só se houver a lista de disciplinas; 3 prioridades.
4. Atualize `estudos/progresso.md` e `pessoal/tarefas.md` (`- [ ] tarefa | área | data`).

Meta de referência: concursos do 2º semestre de 2027, com no mínimo 50% do edital coberto. Depois, ofereça `cronograma-semana`.
