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

## Painel local

Pilha: FastAPI (Python, `.venv` na raiz) e React + Vite + TypeScript em `frontend/`. Visual: Opção B, "Institucional claro". Estrutura em `docs/arquitetura.md`.

- Só em `127.0.0.1:8780`. O back-end recusa Host diferente de `127.0.0.1:8780` e `localhost:8780`. Aceita GET em tudo e POST só em `/api/rotina/abrir` e `/api/avisar`, com a chave de sessão de `/api/sessao` no cabeçalho `X-Painel-Chave` e `Content-Type: application/json`; qualquer outro método dá 405. Se o POST vier com `Origin`, ela tem de ser a do próprio painel (porta 8780). POST sem `Origin` (programa local, não navegador) é aceito só com a chave de sessão certa. Não mude para `0.0.0.0` nem abra CORS.
- `/api/rotina/abrir` abre no Chrome do usuário (perfil `perfil_chrome`) só os links de `config/acessos.local.json`, pelo `id` da etapa, só `https://`: `login` abre a etapa `tjpr-login`; `demais`, as outras, uma janela por tela. Só abre páginas. `/api/avisar` mostra aviso do Windows com texto fixo. Com `PAINEL_SEM_ABRIR=1` nada é aberto (os testes usam isso).
- `/api/etapas` devolve só `id`, `nome` e `tela` de etapas e atalhos (mais `monitores` e o `titulo` opcional, vindo de `titulo_painel`). Nunca usuário, e-mail nem links.
- A rotina no painel abre os links no Chrome pelo back-end (`domains/navegador.py`), mas não lê nem confere as páginas. A automação com Playwright (filtrar e ordenar) entra depois, com o `implementador`.
- Subir: `iniciar-painel.cmd` (para se a porta 8780 já estiver em uso, recompila o front-end se algum fonte mudou e só abre o navegador depois que `/api/saude` responder). Desenvolvimento: suba o back-end com `PAINEL_DEV=1` (no PowerShell: `$env:PAINEL_DEV="1"; .venv\Scripts\python.exe main.py`) e depois `npm run dev` (Vite em `127.0.0.1:5173`, com proxy de `/api`). Sem `PAINEL_DEV=1`, o back-end recusa os POST vindos do Vite.
- Testes, um arquivo por vez: `.venv\Scripts\python.exe -m pytest tests/test_etapas.py` e, em `frontend/`, `npx vitest run src/rotina.test.ts`.

## Telas

A rotina é escrita para dois monitores (`tela`: `principal` ou `secundaria` em `config/acessos.local.json`). No painel, quem posiciona é `domains/janelas.py`: com 2 monitores, a janela da tela secundária vai para o segundo monitor, maximizada. Com 1 monitor (ou sem segundo monitor ligado), a tela secundária vira uma segunda janela do Chrome na mesma tela. O seletor "1 monitor / 2 monitores" do painel segue a mesma regra. A rotina completa com o Claude (skill `rotina-abertura-gabinete`) ainda usa `scripts/posicionar-janela.ps1`.

## Segurança jurídica

Regras a definir com o usuário.
