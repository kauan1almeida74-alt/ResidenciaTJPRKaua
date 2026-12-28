# Arquitetura do painel

## Pastas

| Pasta ou arquivo | Papel |
|---|---|
| `main.py` | Cria o app FastAPI (`criar_app`) e sobe o Uvicorn em `127.0.0.1:8780`. |
| `core/config.py` | Host, porta, hosts aceitos e caminhos (`config/acessos.local.json`, `frontend/dist`). |
| `core/seguranca.py` | Middleware `ProtecaoLocal`: recusa Host estranho (403); aceita GET em tudo e POST só em `/api/rotina/abrir` e `/api/avisar`, depois de conferir a chave de sessão, Origin, `Sec-Fetch-Site` e Content-Type; o resto dá 405. Põe os cabeçalhos de segurança. |
| `core/estaticos.py` | Entrega o build do front-end sem deixar sair de `frontend/dist` (caminho com `..` responde 400). |
| `domains/etapas.py` | Lê a configuração local e devolve só `id`, `nome` e `tela` de etapas e atalhos. |
| `domains/navegador.py` | Abertura real da rotina: monta o plano (janelas por tela) a partir da configuração local e chama o `chrome.exe` com lista de argumentos. |
| `domains/janelas.py` | Win32 por `ctypes`: acha o segundo monitor e a janela nova do Chrome e a leva para lá. É quem posiciona as janelas do painel. |
| `domains/entrar.py` | Aperta uma vez o ENTRAR do login do TJPR (aprovado em 2026-12-19) pela `scripts/clicar-entrar.ps1` (UI Automation do Windows), com tempo limite, e traduz a palavra que o script devolve. |
| `domains/avisos.py` | Aviso do Windows (`scripts/avisar.ps1`) com título e mensagens fixos, por motivo permitido. |
| `domains/login.py` e `scripts/esperar-login.ps1` | Observam a janela do login até ela ficar logada (UI Automation, só leitura). |
| `domains/mcp.py` | Cliente JSON-RPC por stdio do Playwright MCP, com lista fechada de ferramentas (abrir aba, ler, clicar, escolher opção, esperar). |
| `domains/unica.py` | Rotina inteira numa sessão só do Playwright MCP (1 monitor): ordem das abas, login, aba do mês, Projudi e seleção final. |
| `domains/snapshot.py` | Lê a resposta do `browser_snapshot` (árvore, refs, links, iframes). |
| `domains/projudi.py` | Passos do Projudi: órgão julgador, "Despacho Inicial", filtro do localizador e ordem por "Recebimento". |
| `domains/automacao.py` | Estado e threads da observação do login e da automação do Projudi. |
| `domains/minuta.py` e `scripts/minuta.py` | Leem a minuta (voto, monocrática ou despacho, em .docx), separam as partes, extraem as imagens, sugerem o tipo de movimento e comparam o texto com o do Projudi. Não abrem navegador; quem usa é a skill `insercao-minutas-projudi`. |
| `routers/` | Rotas `/api/saude`, `/api/etapas`, `/api/sessao`, `/api/rotina/abrir`, `/api/rotina/estado` e `/api/avisar`. |
| `iniciar-painel.cmd` e `scripts/iniciar_painel.py` | Sobem o painel: param se a porta 8780 já estiver em uso, recompilam o front-end quando algum fonte é mais novo que `frontend/dist/index.html` e só abrem o navegador depois que `/api/saude` responde. |
| `tests/` | Testes pytest com `tests/fixtures/acessos.ficticio.json` (dados fictícios). |
| `.github/workflows/` | CI no GitHub (`testes.yml`): pytest, vitest e compilação do front-end em cada PR para a `main`, em Windows. |
| `frontend/src/` | Painel em React: `App.tsx`, componentes, `rotina.ts` (estados da rotina) e `estilos.css` (Opção B). |

## API

| Rota | Resposta |
|---|---|
| `GET /api/saude` | `{"ok": true}` |
| `GET /api/etapas` | `{"monitores": 1 ou 2, "etapas": [...], "atalhos": [...], "titulo"?: "...", "aviso"?: "..."}`. Cada item tem só `id`, `nome` e `tela`. Sem a configuração local, as listas vêm vazias e `aviso` explica. |
| `GET /api/sessao` | `{"chave": "..."}`. Chave de sessão gerada com `secrets.token_urlsafe(32)` quando o servidor sobe; vale até ele parar. O front-end guarda só na memória e a manda no cabeçalho `X-Painel-Chave`. |
| `POST /api/rotina/abrir` | Corpo `{"grupo": "login" ou "demais", "monitores": 1 ou 2}`. `login` abre só a etapa `tjpr-login` numa janela nova. `demais` abre as outras etapas, na ordem da configuração: as de tela `principal` numa janela, as de tela `secundaria` noutra. Resposta `{"abertas": [{"id", "nome", "tela"}], "simulado": bool, "entrar": bool}` (`entrar` é `true` só quando o painel apertou ENTRAR); `login` traz ainda `detecta_login` e `espera_s`, e `demais`, `projudi_automatico` e `projudi_teto_s` (prazo total da automação, 420 s). |
| `GET /api/rotina/estado` | `{"login": "parado", "esperando", "feito", "tempo" ou "indisponivel", "projudi": "parado", "andamento", "concluida" ou "falhou", "projudi_mensagem": texto fixo ou "", "abertura": "parada", "conectando" ou "aberta"}`. Só leitura. |
| `POST /api/avisar` | Corpo `{"motivo": "login-tjpr-tempo"}`. Mostra o aviso do Windows com texto fixo do motivo. Resposta `{"ok": true, "simulado": bool}`. |

Erros dos POST vêm como `{"erro": "mensagem curta"}`: 403 (chave de sessão, Origin ou `Sec-Fetch-Site` inválidos), 415 (Content-Type que não é `application/json`), 413 (corpo maior que 4 KB: o `content-length` é conferido antes de ler, e o tamanho real é conferido durante a leitura), 400 (corpo que não é JSON, grupo, monitores ou motivo inválidos), 409 (configuração local não encontrada, inválida ou sem a etapa com link `https://`, cada caso com a sua mensagem; ou `{"erro": "Rotina já em andamento."}` quando outra abertura ainda não terminou em 2 s), 500 (Chrome não encontrado ou não abriu).

### Abertura no Chrome

- As URLs vêm só de `config/acessos.local.json`, pelo `id` da etapa; o pedido só escolhe o grupo. Só `https://` com host; etapa com link vazio, `http://` ou texto de exemplo é pulada (e não aparece em `abertas`).
- Comando: `chrome.exe --profile-directory=<perfil_chrome> --new-window <urls...>`, por `subprocess.Popen` com lista de argumentos, sem shell. `perfil_chrome` vem da configuração local: tem de casar inteiro com `^[A-Za-z0-9][A-Za-z0-9 _-]{0,39}$` (começa com letra ou número, até 40 caracteres); o que não casar vira `Default`.
- O `chrome.exe` é procurado em `%ProgramFiles%`, `%ProgramW6432%`, `%ProgramFiles(x86)%` e `%LOCALAPPDATA%` (`Google\Chrome\Application`).
- Dois monitores: a janela secundária abre primeiro; o painel compara as janelas do `chrome.exe` antes e depois e, se surgir exatamente uma janela nova, a move para a área de trabalho do segundo monitor, maximizada. Se surgirem várias (outro programa ou outro clique abriu janela ao mesmo tempo), não move nenhuma e registra um aviso sem dados. Depois abre a principal, que fica na frente. `--window-position` não serve: com o Chrome já aberto, ele é ignorado. Com `monitores` = 1 ou sem segundo monitor, a tela secundária vira uma segunda janela na mesma tela.
- Contra travamento: ao listar janelas, o executável é conferido antes do título, e o título é consultado com `InternalGetWindowText`, que não manda mensagem à janela (uma janela travada de outro programa não prende o painel). A abertura usa uma trava com espera de 2 s: se outra abertura não terminou, o pedido novo recebe 409.
- Achar e mover a janela é só conforto: erro do Win32 (`ctypes`) ao consultar monitores, listar, achar ou mover a janela vira um aviso no log, sem dados, e a abertura segue com a janela principal.
- ENTRAR do login do TJPR (aprovado pelo usuário em 2026-12-19; ver CLAUDE.md): no grupo `login`, o painel acha a janela nova pela mesma diferença antes/depois e passa só o identificador dela a `scripts/clicar-entrar.ps1`. O script confere que a janela é do `chrome.exe`, espera até 12 s a página e só aciona o botão (InvokePattern do UI Automation, uma única vez) se o documento principal for `https` no host exato `sso.tjpr.jus.br` (porta padrão, sem usuário na URL), com um único campo de senha já preenchido pelo Chrome (o Chrome entrega só pontos; o script confere apenas se está vazio) e um único botão de nome "ENTRAR", ambos fora de iframe. A URL é conferida de novo logo antes do clique. Nunca digita, nunca envia tecla e devolve só uma palavra fixa (`clicado`, `outra-pagina`, `sem-senha`, `sem-botao`, `tempo`, `janela`, `erro`). O processo é encerrado em 20 s. Se a janela nova não for achada, já estiver logado ou algo falhar, não clica, registra um aviso sem URL nem título e a resposta vem com `"entrar": false`; o painel então pede "faça o login e o código de uso único" em vez de "digite o código de uso único".
- `PAINEL_SEM_ABRIR=1`: não abre o Chrome, não aperta ENTRAR nem roda o PowerShell; responde `"simulado": true` e registra só quantas janelas e abas seriam abertas. Os testes ligam isso sempre e usam um Chrome falso.
- O log nunca tem URL, usuário nem e-mail: só contagens.

### Sessão única (1 monitor)

- Vale com `monitores` = 1 e o Node instalado. No grupo `login`, o painel abre uma janela nova com `/abrindo.html` (página do próprio painel, que se fecha sozinha), conecta a extensão, que abre na janela usada por último, abre a Intranet no grupo "Gabinete", fecha a `about:blank` da conexão e aperta ENTRAR nessa janela.
- O login é percebido pelo endereço da aba (`browser_tabs` com `list`), sem ler a página. Depois, no grupo `demais`, abre Trello, SharePoint General, Planilha Gabinete (clica na aba "MÊS AA" mais recente), SharePoint Kauan, segunda planilha e Projudi, e roda os passos do Projudi.
- A resposta traz `"unica": true` e `pendencias` (`login` ou `mes`, por etapa). Se o SharePoint parou no login da Microsoft, mostra a aba, espera até `espera_login_minutos` e recarrega as outras que pararam. No fim, seleciona a Intranet.
- A chave é de cada perfil de navegador: `chave_extensao` (Chrome) e `chave_extensao_edge` (Edge; sem ela, vale a primeira). Se não for aceita em 25 s, o painel tenta sem ela e o usuário clica em "Allow". Sem conexão, abre tudo pelo `chrome.exe`, numa janela só e na mesma ordem.
- Só nesta sessão o cliente aceita `close` e `select` com índice e `browser_navigate` para os links da configuração.

### Login detectado

- Começa no grupo `login`, só se o painel achou a janela nova. `scripts/esperar-login.ps1` recebe o identificador dela, confere que é do `chrome.exe` e lê só o endereço do documento principal. "Logado" é `https` no host exato `www.tjpr.jus.br`, porta padrão, sem usuário na URL, caminho começando com `/group/` (a área logada), estável por cerca de 3 s. Devolve `logado`, `tempo`, `janela` ou `erro`.
- A espera é `espera_login_minutos` (1 a 30, padrão 5). Uma rotina nova descarta a observação anterior.
- O painel consulta `/api/rotina/estado` a cada 2 s. "Já fiz o login" continua como reserva (por exemplo, se a janela for fechada).

### Projudi

- Roda depois de abertas as demais etapas, numa thread, uma por vez. A aba do Projudi é aberta pela automação, não pelo `chrome.exe`, quando a etapa tem `orgao_julgador` e `localizador` e o Node foi encontrado; senão abre como as outras. A conexão é conferida antes de pedir a aba: se falhar, o painel abre o Projudi pelo `chrome.exe`; depois de conectado, erro na aba nova não abre outra. Uma rotina nova encerra o processo da anterior. A automação inteira, com o "Allow", tem no máximo 420 s.
- Comando: `node npx-cli.js --offline -y @playwright/mcp@0.0.88 --extension ... --snapshot-mode none --console-level error --output-dir <pasta temporária apagada no fim>`. Nenhum pacote do projeto foi acrescentado e nada é baixado em uso: o `@playwright/mcp` precisa já estar no cache do npx.
- A extensão "Playwright MCP Bridge" pede "Allow" a cada conexão. `chave_extensao` (config local, opcional) dispensa o clique; vai só no ambiente do subprocesso.
- Ferramentas aceitas: `browser_tabs` (só aba nova), `browser_snapshot`, `browser_click`, `browser_select_option` e `browser_wait_for`. Nada de digitar, tecla, `evaluate`, `run_code` ou upload.
- Cada passo confere o host `projudi.tjpr.jus.br`, age só num elemento sem ambiguidade e, na falha, para com mensagem fixa, deixando a aba onde está. A ordem decrescente é confirmada pelo link "Recebimento", que propõe a próxima ordem (`'ASC'`).
- O snapshot tem número de processo e nome de parte: fica só em memória, nunca em log, resposta ou arquivo do projeto.
- Os passos foram testados contra um Projudi falso (`tests/fixtures/projudi_falso.py`); o DOM do site real é uma suposição até o primeiro uso.

## Segurança

- Escuta só em `127.0.0.1`. Host aceito: `127.0.0.1:8780` e `localhost:8780` (proteção contra DNS rebinding).
- Cabeçalhos: `Content-Security-Policy` só com `'self'`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store` e outros.
- Sem `/docs` do FastAPI (ela carrega arquivos de fora do computador).
- A fonte (Source Sans 3) vem do pacote `@fontsource`, servida pelo próprio painel: nenhuma chamada a Google Fonts.
- No desenvolvimento, o Vite (`127.0.0.1:5173`) repassa `/api` com `changeOrigin`, para o Host chegar como `127.0.0.1:8780`. O `Origin` continua `http://127.0.0.1:5173`, e o back-end só o aceita com a variável `PAINEL_DEV=1` ligada (no PowerShell: `$env:PAINEL_DEV="1"; .venv\Scripts\python.exe main.py`). Sem ela, só as origens da porta 8780.
- Métodos: GET em tudo; POST só em `/api/rotina/abrir` e `/api/avisar`; qualquer outro método ou POST noutra rota dá 405.
- Um POST só passa com: cabeçalho `X-Painel-Chave` igual à chave da sessão (comparada com `secrets.compare_digest`); `Content-Type: application/json`; `Origin`, se vier, igual a `http://127.0.0.1:8780` ou `http://localhost:8780` (e `http://127.0.0.1:5173` só com `PAINEL_DEV=1`); `Sec-Fetch-Site`, se vier, igual a `same-origin`. POST sem `Origin` (programa local, não navegador) é aceito só com a chave de sessão certa. Outro site aberto no navegador não consegue ler a chave (sem CORS) nem mandar o POST.
- **Risco aceito:** qualquer processo que já roda neste computador, com o mesmo usuário, pode chamar `GET /api/sessao`, ler a chave e acionar `/api/rotina/abrir` e `/api/avisar`. O estrago fica limitado: só abre no Chrome as URLs `https://` de `config/acessos.local.json` (o pedido não escolhe URL) e só mostra os avisos de texto fixo. Um processo assim já teria acesso aos mesmos arquivos e ao mesmo Chrome, então a chave protege contra sites abertos no navegador, não contra programas locais.
- O aviso do Windows usa só textos fixos do servidor; nada do pedido chega ao PowerShell.

## Rotina no painel

`frontend/src/rotina.ts` é um redutor puro (eventos `configurar`, `iniciar`, `loginPedido`, `tique`, `loginConfirmado`, `abertas`, `falhou`, `cancelar` e `avisar`); as chamadas HTTP ficam em `api.ts`. "Iniciar rotina" chama `/api/rotina/abrir` com `login` (abre a Intranet do TJPR e tenta apertar ENTRAR; o evento `loginPedido` leva `entrar` para a tela pedir só o código ou o login completo) e espera `espera_s` pelo login, percebido pelo back-end ou confirmado no botão. Depois chama `demais`, que abre as outras etapas, cada uma na janela da sua tela; a etapa do Projudi fica "Em andamento" até o estado virar `concluida` ou `falhou` (teto no painel). Sem o login, a etapa falha e o painel chama `/api/avisar`. Com 1 monitor, a aba da planilha também é escolhida pelo painel (sessão única); com 2, continua com o usuário.
