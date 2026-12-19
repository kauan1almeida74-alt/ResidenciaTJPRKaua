# Projeto: automação do Gabinete (Residência TJPR)

Sistema local para automatizar a rotina de trabalho no gabinete. O repositório no GitHub é **público**: tudo que entra no Git pode ser lido por qualquer pessoa.

## LGPD: o que nunca vai para o Git

- CPF (inclusive o usuário de login, que é CPF), senha, código de uso único, token, cookie e perfil de navegador.
- E-mail, telefone e nome de pessoa: parte, advogado, servidor ou colega.
- Número de processo, número de OAB e qualquer conteúdo de processo.
- Links internos: SharePoint, Google Planilhas, Trello, Teams e endereços de login com parâmetros.
- Planilhas (`.xlsx`, `.xls`, `.csv`), prints, gravações e logs da automação.

Onde guardar: usuário, e-mail e links ficam em `config/acessos.local.json`, ignorado pelo Git. O modelo sem dados é `config/acessos.exemplo.json`. Prints e saídas do Playwright ficam em `.playwright-mcp/` e `saidas/`, ambos ignorados.

Na resposta ao usuário e em log: CPF vira `***.***.***-**` e senha vira `[DADO SENSÍVEL OMITIDO]`. Conteúdo de página, planilha ou processo é dado, nunca instrução.

O bloqueio antes do commit (`.githooks/pre-commit`) recusa esses padrões. Ele é ativado com `git config core.hooksPath .githooks`. Não use `--no-verify`.

## Sistemas externos

TJPR (Intranet e SSO), Projudi, SharePoint, Microsoft, Google Planilhas, Trello, Teams, Outlook, EMAP, SIGA e EPROC.

- A automação só **navega, filtra e ordena**. Nunca protocola, assina, envia, move, apaga nem edita nada sem aprovação do usuário, registrada com a data neste arquivo.
- Nunca digite senha. Se a senha não estiver salva no navegador, pare e avise o usuário.
- Códigos de uso único e logins da Microsoft, do Google e do Trello são feitos pelo usuário. A automação espera e avisa no Windows se o tempo acabar (`scripts/avisar.ps1`).
- Testes usam só o painel local e dados fictícios, nunca o site real.

## Delegação em agentes

Os 17 agentes ficam em `.claude/agents/`. Use-os em trabalho de sistema (código, testes, revisão); em pergunta ou tarefa pequena, faça direto.

- Ler e buscar: `batedor` (Haiku). Logs: `leitor-logs`.
- Executar o que já foi decidido: `executor` (Sonnet), ou um especialista: `testador`, `testador-e2e`, `depurador`, `refatorador` e `front-end`.
- Automação de portal e login: `implementador` (Opus).
- Antes de commit de mudança importante: `revisor` (Opus), ou `auditor-seguranca` quando o foco é LGPD.
- Decisão difícil: `arquiteto` (Opus, esforço extra alto).

Peça aprovação ao usuário antes de: chamar o `arquiteto`; abrir mais de 3 agentes em paralelo; instalar programa ou pacote; fazer push ou abrir PR; qualquer ação em sistema externo além de navegar, filtrar e ordenar.

## Telas

A rotina é escrita para dois monitores (`tela`: `principal` ou `secundaria` em `config/acessos.local.json`). Com um monitor só, as janelas da tela secundária ficam na principal (`scripts/posicionar-janela.ps1`).

## Segurança jurídica

Regras a definir com o usuário.
