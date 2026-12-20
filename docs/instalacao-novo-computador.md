# Instalar em um computador novo (passo a passo)

Do zero até o painel abrir a rotina do dia. Faça na ordem. Cada passo diz o que fazer, o que deve aparecer e o que fazer **se der errado**. Todos os links estão juntos no [fim do guia](#todos-os-links).

## Antes de começar

Tenha em mãos:

- um computador com Windows 10 ou 11 e internet;
- uma conta do Claude com plano pago (Pro, Max, Team ou Enterprise). O plano gratuito não tem o Claude Code;
- o seu usuário e a sua senha do TJPR, e o aplicativo que gera o código de uso único;
- os links que você usa no dia a dia (SharePoint, planilhas, Trello etc.). Eles **não** vêm no projeto, de propósito. Anote-os ou abra-os no computador antigo.

**Como abrir o PowerShell** (a janela onde se digitam comandos): clique no menu Iniciar, digite `PowerShell` e abra **Windows PowerShell**. Para colar um comando, clique com o botão direito dentro da janela e aperte Enter.

**Regra de ouro:** depois de instalar qualquer programa, feche o PowerShell e abra de novo. A janela antiga não enxerga o programa novo.

Nunca escreva senha, código ou chave em conversa com a IA, em foto de tela ou em arquivo que vá para o GitHub. O seu usuário do TJPR (CPF) só vai em `config\acessos.local.json` (passo 4), que o Git ignora.

---

## 1. Programas

Confira primeiro se o Windows tem o instalador de programas (`winget`):

```powershell
winget --version
```

Deve aparecer um número, como `v1.x`. **Se der errado** ("não é reconhecido"): abra a Microsoft Store, procure **Instalador de Aplicativo** e atualize. Sem o `winget`, baixe cada programa pelo link da tabela e instale clicando em "Avançar".

Instale um de cada vez. Se o Windows perguntar se o programa pode fazer alterações, clique em **Sim**. Se ele pedir usuário e senha de administrador, ou disser que o programa foi bloqueado, o computador é controlado por uma organização: chame o suporte de informática. Se o `winget` perguntar se você aceita os termos, digite `Y` e Enter.

### 1.1 Git (baixa o projeto)

```powershell
winget install -e --id Git.Git --source winget
```

Feche e abra o PowerShell, e confira:

```powershell
git --version
```

Deve aparecer `git version 2.x`. Link manual: https://git-scm.com/install/windows

### 1.2 Python 3.13 (roda o painel)

```powershell
winget install -e --id Python.Python.3.13 --source winget
```

Confira:

```powershell
& "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe" --version
```

Deve aparecer `Python 3.13.x`. **Se der errado:** se digitar `python` abre a Microsoft Store, é só um atalho do Windows; use o comando acima. Link manual: https://www.python.org/downloads/windows/ (escolha uma versão 3.13, baixe o "Windows installer (64-bit)" e marque "Add python.exe to PATH").

### 1.3 Node.js (monta a tela do painel e roda o Playwright)

```powershell
winget install -e --id OpenJS.NodeJS.LTS --source winget
```

Feche e abra o PowerShell, e confira:

```powershell
node --version
```

Deve aparecer `v22` ou maior. O projeto espera o Node em `C:\Program Files\nodejs` (é onde esse instalador coloca). Link manual: https://nodejs.org/pt (botão LTS).

### 1.4 Google Chrome

```powershell
winget install -e --id Google.Chrome --source winget
```

Ou baixe em https://www.google.com/chrome/. Abra o Chrome uma vez.

### 1.5 Claude

1. Baixe o **app do Claude para Windows** em https://claude.com/download e instale.
2. Abra o app, clique em entrar e use a sua conta (o navegador abre para confirmar).
3. No topo do app deve aparecer a aba **Code**. É nela que se trabalha com o projeto.

**Se der errado:** se a aba **Code** não aparecer ou pedir assinatura, a conta está no plano gratuito ou você entrou com outra conta.

**Comando `claude` (recomendado, para instalar os plugins sozinho).** O app não coloca o comando `claude` no PowerShell. Instale assim:

```powershell
winget install -e --id Anthropic.ClaudeCode --source winget
```

Feche e abra o PowerShell, digite `claude`, siga o login no navegador e depois digite `/exit`. Se você pular isto, o instalador do passo 3 ainda consegue registrar o plugin de outro jeito. Essa forma de instalar não se atualiza sozinha: de vez em quando rode `winget upgrade Anthropic.ClaudeCode`.

---

## 2. Baixar o projeto

Guarde fora do OneDrive (ele tentaria sincronizar milhares de arquivos). Este exemplo usa `C:\Projetos`. Se você tiver um disco `D:`, pode trocar por `D:\Projetos`.

```powershell
New-Item -ItemType Directory -Force C:\Projetos
```

```powershell
cd C:\Projetos
```

```powershell
git clone https://github.com/kauan1almeida74-alt/ResidenciaTJPRKaua.git
```

```powershell
cd ResidenciaTJPRKaua
```

Deve aparecer `Cloning into...` e, no fim, a pasta `C:\Projetos\ResidenciaTJPRKaua`.

**Se der errado:** `git` não reconhecido → feche e abra o PowerShell. Se o repositório estiver privado, o navegador abre pedindo o login do GitHub: entre com a sua conta. `already exists` → o projeto já foi baixado; só entre na pasta. Não use o botão "Download ZIP" do GitHub: sem o Git, o bloqueio de dados pessoais e as atualizações não funcionam.

**Todos os comandos daqui para a frente são rodados dentro dessa pasta.**

---

## 3. Rodar o instalador

1. Abra a pasta:

   ```powershell
   explorer .
   ```

2. Dê **dois cliques em `instalar.bat`**. Abre uma janela preta.
3. Responda `S` ou `N` às perguntas. Ele pergunta antes de instalar programa, mexer na configuração do Claude ou criar o atalho, e pede o seu arquivo de acessos (passo 4).

Quer ver antes o que ele faria, sem mudar nada?

```powershell
.\instalar.bat --simular
```

O que ele faz, na ordem, e o que fazer se parar:

| Etapa na janela | O que faz | Se der errado |
|---|---|---|
| 1/8 Programas | confere Git, Python, Node, Chrome e `claude`; oferece instalar o que faltar | feche a janela e rode de novo; se repetir, instale pelo passo 1 |
| 2/8 Bloqueio de dado pessoal | liga a trava que impede commit com CPF, e-mail ou link interno | "não é um clone do Git": refaça o passo 2 |
| 3/8 Ambiente Python | cria a pasta `.venv` e instala os pacotes | confira a internet; se copiou a pasta de outro computador, apague `.venv` |
| 4/8 Tela do painel | instala os pacotes da pasta `frontend` e monta a tela | feche o painel se estiver aberto e rode de novo |
| 5/8 Arquivo de acessos | se não houver `config\acessos.local.json`, pede o do computador antigo ou cria um do exemplo (nunca sobrescreve) | copie o arquivo à mão (passo 4) |
| 6/8 Playwright MCP | baixa o programa que controla o Chrome | confira a internet e rode de novo |
| 7/8 Plugin e skills | pergunta e registra o plugin `rotina` desta pasta no Claude Code | veja o passo 3.1 |
| 8/8 Atalho | cria o atalho "Painel do Gabinete" na Área de Trabalho | veja o passo 10 |

No fim deve aparecer **Instalação concluída**, com ou sem uma lista de pendências. Se a janela disser que a execução de scripts está bloqueada por uma política, o computador é controlado por uma organização: chame o suporte. `PAROU:` em vermelho significa que algo falhou: leia a linha, corrija e rode `instalar.bat` de novo. Pode rodar quantas vezes quiser.

Uma pendência sobre `acessos.local.json` é esperada na primeira vez (passo 4).

### 3.1 Conferir o plugin e as skills

Abra o app do Claude, aba **Code**, escolha a pasta do projeto e comece uma conversa **nova**. Se o app perguntar se você confia na pasta, confirme. Digite `/rotina` na caixa de mensagem: deve aparecer a lista (`/rotina:flashcards`, `/rotina:peca-juridica` etc.). A skill da rotina de abertura vem na própria pasta.

**Se não aparecer**, no PowerShell, dentro da pasta do projeto (precisa do comando `claude`):

```powershell
claude plugin marketplace add "$PWD"
```

```powershell
claude plugin install rotina@habilidades --scope user
```

Depois abra uma conversa nova.

Sem o comando `claude`: rode `instalar.bat` de novo e responda `S` quando ele perguntar se deve registrar o plugin.

### 3.2 Se preferir fazer à mão (sem o instalador)

```powershell
git config core.hooksPath .githooks
```

```powershell
& "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe" -m venv .venv
```

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

```powershell
npm.cmd --prefix frontend ci
```

```powershell
if (-not (Test-Path config\acessos.local.json)) { Copy-Item config\acessos.exemplo.json config\acessos.local.json }
```

```powershell
npx.cmd -y @playwright/mcp@0.0.88 --version
```

O último deve responder `Version 0.0.88`. Use `npm.cmd` e `npx.cmd`: só `npm` pode dar o erro "a execução de scripts foi desabilitada".

---

## 4. Os seus acessos

O painel e a automação leem sempre o mesmo arquivo: `config\acessos.local.json`, **dentro da pasta do projeto** do computador em que estão rodando. Ele não vai para o GitHub, então o `git clone` não o traz: você o leva ou preenche uma vez.

### Se você já usa o sistema em outro computador (mais fácil)

1. No computador antigo, abra a pasta do projeto, entre em `config` e copie `acessos.local.json` para um pendrive.
2. No computador novo, quando o `instalar.bat` chegar em **5/8 Arquivo de acessos**, arraste o arquivo do pendrive para a janela preta e aperte Enter.
3. Se o instalador já tinha passado dessa etapa, copie o arquivo do pendrive para a pasta `config`, por cima do que está lá.

Depois confira `perfil_chrome` e `monitores` (passo 5). A senha salva no Chrome **não** vai junto (passo 6).

O arquivo tem o seu usuário (CPF) e links internos: não envie por conversa com IA, não ponha no GitHub e apague do pendrive depois.

### Se for preencher do zero

```powershell
notepad config\acessos.local.json
```

Troque **só o que está entre aspas depois dos dois-pontos**. Não apague aspas, vírgulas nem chaves. Esse arquivo fica só no seu computador (o Git o ignora).

| Campo | O que colocar |
|---|---|
| `usuario_tjpr` | seu usuário do TJPR, só números |
| `email_institucional` | seu e-mail do trabalho |
| `titulo_painel` | o título no topo do painel (opcional) |
| `monitores` | `1` ou `2`, sem aspas |
| `perfil_chrome` | o nome da pasta do seu perfil do Chrome (passo 5) |
| `espera_login_minutos` | quantos minutos esperar você digitar o código |

Em `etapas` (a rotina, na ordem) e em `atalhos` (botões do painel):

| Campo | O que colocar |
|---|---|
| `id` | **não mude** |
| `nome` | o nome que aparece na tela |
| `url` | o endereço copiado da barra do Chrome; precisa começar com `https://` |
| `tela` | `principal` ou `secundaria` |
| `pasta_esperada` | (SharePoint) nome da pasta que deve abrir |
| `orgao_julgador` | (Projudi) o órgão julgador, como aparece no Projudi |
| `localizador` | (Projudi) o nome do seu localizador, como aparece na lista |

Na etapa `tjpr-login`, o `url` é o endereço do botão **INTRANET TJPR**: clique nele com o botão direito e escolha "Copiar endereço do link".

Salve (`Ctrl+S`) e confira se o arquivo continua válido:

```powershell
.venv\Scripts\python.exe -c "import json; json.load(open('config/acessos.local.json', encoding='utf-8-sig')); print('JSON OK')"
```

Deve aparecer `JSON OK`. **Se der errado:** a mensagem mostra a linha; quase sempre falta ou sobra uma vírgula ou aspas. Se não achar, apague o arquivo, copie o exemplo de novo (passo 3.2) e preencha com calma.

---

## 5. Perfil do Chrome

O Chrome guarda senhas e extensões por **perfil**. Use sempre o mesmo perfil para o trabalho.

1. No Chrome, clique na bolinha do perfil (canto superior direito). Escolha o perfil do trabalho ou clique em **Adicionar** para criar um.
2. Com a janela desse perfil aberta, digite na barra de endereço `chrome://version` e Enter.
3. Ache a linha **Caminho do perfil** e olhe só o **último pedaço**. Exemplos: `Default`, `Profile 1`, `Profile 3`.

Esse nome vai em **dois lugares**:

**a)** em `config\acessos.local.json`, no campo `perfil_chrome` (usado pelo painel);

**b)** no arquivo `.mcp.json` (usado pelo Claude):

```powershell
notepad .mcp.json
```

Ache a linha `"--profile-dir-name", "Profile 3",` e troque `Profile 3` pelo nome do seu perfil. Salve.

O `.mcp.json` é um arquivo do projeto. Se um dia o `git pull` recusar por causa dele, rode `git checkout -- .mcp.json` (desfaz só essa troca), depois `git pull`, e troque o nome do perfil de novo.

---

## 6. Salvar a senha do TJPR no Chrome

Faça **você mesmo**, no perfil do passo 5:

1. Abra a Intranet do TJPR e entre com o seu usuário e senha.
2. Quando o Chrome perguntar se deve salvar a senha, clique em **Salvar**.
3. Digite o código de uso único.

Para conferir: digite `chrome://password-manager/passwords` e veja se o TJPR está na lista.

**Se não perguntar:** em `chrome://password-manager/settings`, ligue a opção de oferecer para salvar senhas. O painel nunca digita senha. Sem a senha salva, ele só abre a página e espera você.

---

## 7. Extensão Playwright (obrigatória para a rotina com o Claude)

No perfil do passo 5:

1. Abra https://chromewebstore.google.com/detail/mmlmfjhmonkocbjadbfplnigmagldckm
2. Confira o nome **Playwright Extension**, da Microsoft ("Playwright Team"). Ela já se chamou "Playwright MCP Bridge"; é a mesma.
3. Clique em **Usar no Chrome** (ou "Adicionar ao Chrome") e depois em **Adicionar extensão**.
4. Clique no ícone de quebra-cabeça, ao lado da barra de endereço, e no alfinete ao lado dela para fixar o ícone.

**Se der errado:** confira em `chrome://extensions` se ela está ligada, no mesmo perfil do passo 5. Se a Chrome Web Store disser que a extensão foi bloqueada, o computador tem regras de uma organização; fale com o suporte de informática.

## 8. Extensão do Claude para Chrome

Serve para o Claude agir nas páginas em que você já está logado, fora da rotina.

1. No mesmo perfil, abra https://chromewebstore.google.com/detail/claude/fcoeoabgfenejglbffodgkkbkcdhcgfn
2. Na loja ela se chama só **Claude**, da Anthropic. Clique em **Usar no Chrome** e em **Adicionar extensão**.
3. Fixe o ícone, clique nele e entre com a **mesma conta** do app do Claude.
4. No app do Claude: clique no seu nome (canto inferior esquerdo) → **Configurações** → **Conectores** → **Claude in Chrome** → **Configurar**, e ligue. Os nomes dos menus podem mudar um pouco entre versões.
5. No terminal (se usar o comando `claude`): `claude --chrome`, e digite `/chrome` para ver se conectou.

**Se não conectar:** feche todas as janelas do Chrome e abra de novo.

---

## 9. Permitir a conexão (botão "Allow")

Na primeira vez em que o Claude usar o navegador pelo Playwright:

1. No app do Claude, aba **Code**, na pasta do projeto, comece uma conversa nova e peça: `abra a rotina`.
2. O Chrome abre uma página da extensão dizendo que um programa quer se conectar.
3. Clique em **Allow** (permitir). Você tem cerca de 30 segundos; se passar, peça de novo.

Ao permitir, o Claude passa a enxergar o navegador desse perfil, inclusive os sites em que você está logado. Por isso use um perfil só de trabalho.

## 10. Atalho do painel

O instalador já oferece. Para criar à mão: na pasta do projeto, clique com o botão direito em `iniciar-painel.cmd` → **Mostrar mais opções** → **Enviar para** → **Área de trabalho (criar atalho)**. Renomeie para "Painel do Gabinete".

---

## 11. Conferência final

1. Dê dois cliques no atalho **Painel do Gabinete**.
2. Abre uma janela preta (deixe aberta) e, em seguida, o navegador em `http://127.0.0.1:8780`.
3. O painel mostra o título, os atalhos e a rotina numa linha do tempo, com as suas etapas.
4. Clique em **Iniciar rotina**. O Chrome abre a Intranet do TJPR e o painel aperta ENTRAR.
5. Digite o código de uso único e siga o que o painel pedir: ele abre os demais sistemas.

Marque o que conferiu:

- [ ] `.\instalar.bat` terminou com "Instalação concluída"
- [ ] o painel abre em `127.0.0.1:8780` e lista as suas etapas
- [ ] o botão da rotina abre as páginas no perfil certo
- [ ] `/rotina` mostra os comandos numa conversa nova do Claude
- [ ] o Claude conectou no Chrome depois do "Allow"

| Problema | O que fazer |
|---|---|
| "O painel já está aberto" | feche a janela preta antiga e abra de novo |
| Aviso de que `acessos.local.json` não foi encontrado ou é inválido | refaça o passo 4 |
| A rotina abre no perfil errado | confira `perfil_chrome` (passo 5) |
| O painel não aperta ENTRAR | a senha não está salva nesse perfil (passo 6); aperte você |
| O Claude não acha a extensão | passo 7, e o `--profile-dir-name` do passo 5 |
| "Falta o ambiente Python" ou "dependências do front-end" | rode `instalar.bat` |

---

## Depois: atualizar o projeto

```powershell
git pull
```

Se vieram mudanças, rode `instalar.bat` de novo.

## Opcional: só se você for pedir mudanças no sistema ao Claude

Para o Claude salvar mudanças no GitHub, o computador precisa da sua conta:

```powershell
winget install -e --id GitHub.cli --source winget
```

Feche e abra o PowerShell, e entre (o navegador abre para confirmar):

```powershell
gh auth login
```

Depois diga ao Git quem você é, com o seu nome de usuário do GitHub e o e-mail "noreply" que aparece em GitHub → Settings → Emails:

```powershell
git config --global user.name "SEU_USUARIO_DO_GITHUB"
```

```powershell
git config --global user.email "SEU_NOREPLY@users.noreply.github.com"
```

---

## Todos os links

**Programas**

| O quê | Link |
|---|---|
| Instalador de programas do Windows (`winget`) | https://apps.microsoft.com/detail/9nblggh4nns1 |
| Git | https://git-scm.com/install/windows |
| Python (escolha uma versão 3.13) | https://www.python.org/downloads/windows/ |
| Node.js (versão LTS) | https://nodejs.org/pt |
| Google Chrome | https://www.google.com/chrome/ |
| App do Claude | https://claude.com/download |
| GitHub CLI (opcional) | https://cli.github.com/ |

**Extensões do Chrome**

| O quê | Link |
|---|---|
| Playwright Extension (Microsoft) | https://chromewebstore.google.com/detail/mmlmfjhmonkocbjadbfplnigmagldckm |
| Claude (Anthropic) | https://chromewebstore.google.com/detail/claude/fcoeoabgfenejglbffodgkkbkcdhcgfn |

**O projeto**

| O quê | Link |
|---|---|
| Página do projeto no GitHub | https://github.com/kauan1almeida74-alt/ResidenciaTJPRKaua |
| Endereço para baixar (`git clone`) | https://github.com/kauan1almeida74-alt/ResidenciaTJPRKaua.git |
| Painel, só neste computador e com ele ligado | http://127.0.0.1:8780 |

**Páginas de ajuda** (a maioria em inglês)

| Assunto | Link |
|---|---|
| Planos do Claude | https://claude.com/pricing |
| Instalar o app do Claude | https://support.claude.com/en/articles/10065433-install-claude-desktop |
| Primeiros passos na aba Code | https://code.claude.com/docs/en/desktop-quickstart |
| Instalar o comando `claude` | https://code.claude.com/docs/en/setup |
| Plugins do Claude Code | https://code.claude.com/docs/en/plugins/install |
| Claude no Chrome | https://support.claude.com/en/articles/12012173-getting-started-with-claude-in-chrome |
| Claude no Chrome pelo terminal | https://code.claude.com/docs/en/chrome |
| Extensão do Playwright | https://playwright.dev/mcp/configuration/browser-extension |
| `winget` | https://learn.microsoft.com/en-us/windows/package-manager/winget/ |
| Perfis do Chrome | https://support.google.com/chrome/answer/2364824 |
| Senhas salvas no Chrome | https://support.google.com/chrome/answer/95606 |

Os seus links de trabalho (SharePoint, planilhas, Trello, Teams, Projudi e outros) **não** ficam neste guia: o projeto é público. Copie cada um da barra de endereço, no computador antigo ou nos favoritos, para o `config\acessos.local.json` (passo 4).
