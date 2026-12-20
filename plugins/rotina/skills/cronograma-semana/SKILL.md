---
name: cronograma-semana
description: Monta ou ajusta o cronograma semanal de estudos para TRT, pelos pilares e horários disponíveis. Use para planejar a semana ou o dia de estudo, ou repor atraso.
model: gemini-helium-medium
effort: medium
---

# Cronograma da semana

Faça direto, sem subagente.

## Dados
Leia `estudos/progresso.md` e `estudos/erros.md`, se existirem. Pergunte apenas o que mudou nesta semana (compromissos, matérias em foco).

Horários padrão (31h por semana):
- seg a sex: 06h-10h
- ter e sex: também 18h30-20h
- sábado: 07h-10h e 13h-16h
- domingo: 14h-16h

Pilares, do mais ao menos importante:
1. Revisão por flashcards
2. 30 questões (10 por disciplina, 3 disciplinas), alternando Qconcursos e Estratégia
3. 1 discursiva
4. Lei seca
5. Jurisprudência (Dizer o Direito)
6. PDF do cursinho
7. Videoaulas: Matemática, Constitucional, Administrativo

## Regras
- Blocos Pomodoro de 25 + 5 min, pausa maior a cada 4.
- Meta: todos os pilares todos os dias. Se o dia não comportar, mantenha 1, 2, 4, 5, 6 e 7 e redistribua a discursiva.
- Se ainda não couber (domingo tem 2h), diga o que ficou de fora e corte de baixo para cima na ordem de importância.
- Pilar 1 abre o dia.
- Dê mais questões e PDF às matérias com mais erros.
- Não invente disciplinas nem peso de edital. Sem a lista, peça o edital de referência.

## Saída
Grave em `estudos/cronograma.md` uma tabela por dia: horário, pilar, matéria. Na resposta, mostre só o que mudou.
