# Arquitetura do painel

## Pastas

| Pasta ou arquivo | Papel |
|---|---|
| `main.py` | Cria o app FastAPI (`criar_app`) e sobe o Uvicorn em `127.0.0.1:8780`. |
| `core/config.py` | Host, porta, hosts aceitos e caminhos (`config/acessos.local.json`, `frontend/dist`). |
| `core/seguranca.py` | Middleware `ProtecaoLocal`: recusa Host estranho (403) e método que não seja GET (405) e põe os cabeçalhos de segurança. |
| `core/estaticos.py` | Entrega o build do front-end sem deixar sair de `frontend/dist` (caminho com `..` responde 400). |
| `domains/etapas.py` | Lê a configuração local e devolve só `id`, `nome` e `tela` de etapas e atalhos. |
| `routers/` | Rotas `/api/saude` e `/api/etapas`. |
| `tests/` | Testes pytest com `tests/fixtures/acessos.ficticio.json` (dados fictícios). |
| `frontend/src/` | Painel em React: `App.tsx`, componentes, `rotina.ts` (simulação) e `estilos.css` (Opção B). |

## API

| Rota | Resposta |
|---|---|
| `GET /api/saude` | `{"ok": true}` |
| `GET /api/etapas` | `{"monitores": 1 ou 2, "etapas": [...], "atalhos": [...], "titulo"?: "...", "aviso"?: "..."}`. Cada item tem só `id`, `nome` e `tela`. Sem a configuração local, as listas vêm vazias e `aviso` explica. |

## Segurança

- Escuta só em `127.0.0.1`. Host aceito: `127.0.0.1:8780` e `localhost:8780` (proteção contra DNS rebinding).
- Cabeçalhos: `Content-Security-Policy` só com `'self'`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store` e outros.
- Sem `/docs` do FastAPI (ela carrega arquivos de fora do computador).
- A fonte (Source Sans 3) vem do pacote `@fontsource`, servida pelo próprio painel: nenhuma chamada a Google Fonts.
- No desenvolvimento, o Vite (`127.0.0.1:5173`) repassa `/api` com `changeOrigin`, para o Host chegar como `127.0.0.1:8780`.

## Rotina simulada

`frontend/src/rotina.ts` é um redutor puro com os eventos `iniciar`, `tique` (1 s), `loginFeito`, `cancelar` e `avisar`. Etapas que esperam login (Login TJPR e Trello, por `id`) ficam em "Esperando seu login" por até 5 min; sem login, falham com "Login não feito em 5 min". Quando a automação real chegar, ela troca os eventos simulados pelos do Playwright, e a tela continua a mesma.
