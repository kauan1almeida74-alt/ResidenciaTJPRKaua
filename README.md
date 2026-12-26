# Automação do Gabinete (Residência TJPR)

Sistema local para a rotina de trabalho no gabinete: um painel em `http://127.0.0.1:8780` com atalhos, a rotina de abertura numa linha do tempo e avisos. Visual: Opção B, "Institucional claro".

O botão "Iniciar rotina" abre a Intranet do TJPR no Chrome e aperta ENTRAR com o usuário e a senha que o Chrome já salvou (só na página de login do TJPR; se não der, pede o login). Você digita o código de uso único; o painel percebe que o login terminou e abre os demais sistemas, cada um na janela da sua tela. No Projudi, ele entra no órgão julgador, abre o "Despacho Inicial", filtra pelo seu localizador e ordena por "Recebimento" com a seta para baixo. A escolha da aba da planilha fica na rotina completa com o Claude.

O Projudi usa a extensão "Playwright MCP Bridge" no perfil do navegador de `perfil_chrome` (padrão: Google Chrome; para usar Microsoft Edge, defina `"navegador": "edge"` em `config/acessos.local.json`). Quando o navegador abrir a página da extensão, clique em "Allow". Para não clicar toda vez, copie a chave que a extensão mostra para `chave_extensao` em `config/acessos.local.json` (no Chrome, basta clicar em copiar na página "Manage clients" da extensão e abrir `guardar-chave-chrome.cmd`; no Edge, o campo é `chave_extensao_edge`; cada navegador tem a sua chave; quem tiver essa chave neste computador controla esse perfil do navegador).

Para usar Microsoft Edge: ative a permissão de extensões de outras lojas no Edge e instale a **Playwright MCP Bridge** (`mmlmfjhmonkocbjadbfplnigmagldckm`) pela Chrome Web Store no perfil indicado em `perfil_chrome`. A extensão `Claude no Chrome` pode não estar disponível no Edge, mas o fluxo do painel e a automação do Projudi funcionam apenas com a Playwright MCP Bridge.

## Pilha

- Back-end: Python 3.13 com FastAPI e Uvicorn (`main.py`, `core/`, `domains/`, `routers/`, testes em `tests/`).
- Front-end: React + Vite + TypeScript em `frontend/`, testes com Vitest.
- Detalhes da estrutura e da segurança: `docs/arquitetura.md`.

## Preparar (uma vez)

Na pasta do projeto, no PowerShell:

```powershell
& "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe" -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
npm --prefix frontend install
Copy-Item config\acessos.exemplo.json config\acessos.local.json
```

Depois preencha `config/acessos.local.json` (usuário, e-mail, links e, se quiser, `titulo_painel` e a lista `atalhos`). Esse arquivo fica fora do Git.

## Usar

Dê dois cliques em `iniciar-painel.cmd`. Ele confere se a porta 8780 está livre (se o painel já estiver aberto, avisa "O painel já está aberto. Feche a janela do painel antigo e rode de novo." e para), recompila o front-end quando algum fonte mudou, sobe o servidor e só abre o navegador depois que o painel responder. Para parar, feche a janela preta.

Para escolher o navegador ao iniciar (sem editar `config/acessos.local.json`), use `iniciar-chrome.bat` ou `iniciar-edge.bat` — eles definem `PAINEL_NAVEGADOR` (`chrome` ou `edge`) e chamam `iniciar-painel.cmd`.

## Desenvolver

1. Back-end em modo de desenvolvimento: `$env:PAINEL_DEV="1"; .venv\Scripts\python.exe main.py` (sem `PAINEL_DEV=1`, o back-end recusa os POST vindos do Vite).
2. Front-end com recarga automática: `npm run dev` (abre em `http://127.0.0.1:5173` e repassa `/api` para o back-end).
3. Depois de mudar o front-end: `npm run build`.

Testes, um arquivo por vez e só com dados fictícios:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_etapas.py
```

```powershell
cd frontend; npx vitest run src/rotina.test.ts
```

## OneDrive

A pasta está no OneDrive. O `.gitignore` deixa `.venv/`, `frontend/node_modules/` e `frontend/dist/` fora do Git, mas o OneDrive sincroniza essas pastas (milhares de arquivos). Se incomodar, marque-as no OneDrive para não sincronizar ou mova o projeto para fora do OneDrive.

---

# Plugin "rotina" (estudos)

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
| leitor | Gemini Helium Medium (`gemini-helium-medium`) | ler volume |
| redator | Gemini Helium Medium (`gemini-helium-medium`) | produzir lotes e rascunhos |
| conferente | Gemini Helium High (`gemini-helium-high`) | checar fonte oficial |
| corretor | Gemini Neon High (`gemini-4-neon-high`) | corrigir discursiva e peça |

## Economia

- Use Gemini Helium (Medium ou High, conforme a complexidade) para execução e Gemini Neon (Medium ou High) para implementar e revisar.
- Tarefa pequena é feita direto: cada subagente começa do zero e custa para se situar.
- Um assunto por conversa; o histórico fica nos arquivos `estudos/` e `pessoal/`.
- PDF sempre por trecho ou tema.
- Gemini Neon High só em discursiva e em documento que vai ser enviado.

## O que veio do Simpress

Separação por papel e modelo, e delegação com recorte curto e resposta curta. Ficou de fora a regra de delegar tudo (maestro obrigatório a cada pedido), porque gasta mais.

## Sigilo

Não coloque dados de clientes nos arquivos desta pasta: ela está no OneDrive.
