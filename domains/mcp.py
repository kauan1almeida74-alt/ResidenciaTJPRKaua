"""Cliente mínimo do Playwright MCP (@playwright/mcp 0.0.88) por JSON-RPC em stdio, sem pacote novo.

O back-end roda `node npx-cli.js --offline -y @playwright/mcp@0.0.88 ...` (só o pacote que já está no
cache do npx: nada é baixado em tempo de execução) e conversa por linhas JSON. Regras (CLAUDE.md, "Sistemas externos" e "LGPD"):
- Só as ferramentas de `PERMITIDAS`, e só com os argumentos listados ali: conectar (listar as abas
  da sessão), abrir aba nova, ler a página, clicar, escolher opção e esperar. Nunca digitar, apertar tecla, rodar código, enviar
  arquivo ou preencher formulário; nunca gravar snapshot em arquivo.
- A chave da extensão (opcional) vai só no ambiente do subprocesso; nunca em log nem resposta.
- stderr vai para DEVNULL e o texto das respostas nunca vai para log, erro ou disco.
- No fim, fecha o stdin e espera o processo sair (as abas ficam abertas); se não sair, encerra a
  árvore só desse PID (`taskkill /T /F /PID`, repetido se preciso). `matar` faz isso na hora
  (rotina nova cancela a automação em andamento).
"""
from __future__ import annotations

import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

PACOTE = "@playwright/mcp@0.0.88"
CDP_TIMEOUT_S = 120  # --cdp-timeout: inclui o clique em "Allow" da extensão
PREFIXO_PASTA = "painel-projudi-"
PROTOCOLO = "2025-06-18"
PARAMETROS_ESCONDIDOS = "state,nonce,code,code_challenge,session_state,access_token,id_token"
VARIAVEL_EXTENSAO = "PLAYWRIGHT_MCP_EXTENSION_TOKEN"
_CHAVE_EXTENSAO_VALIDA = re.compile(r"[A-Za-z0-9_\-+/=.]{8,200}")

# Ferramenta -> argumentos aceitos. Qualquer outra ferramenta ou argumento é recusado aqui.
PERMITIDAS: dict[str, frozenset[str]] = {
    "browser_tabs": frozenset({"action", "url"}),
    "browser_snapshot": frozenset(),
    "browser_click": frozenset({"target", "element"}),
    "browser_select_option": frozenset({"target", "element", "values"}),
    "browser_wait_for": frozenset({"time"}),
}
ACOES_ABAS = frozenset({"list", "new"})  # listar (conectar) e abrir aba nova; nunca fechar nem trocar
# Só na rotina de sessão única (`domains/unica.py`): fechar a aba em branco da conexão, selecionar uma
# aba da sessão e recarregar uma etapa (só para os links da configuração).
ACOES_ABAS_ROTINA = frozenset({"close", "select"})
PROIBIDAS = frozenset({
    "browser_run_code_unsafe", "browser_file_upload", "browser_type", "browser_fill_form",
    "browser_press_key", "browser_evaluate",
})


class ErroMcp(Exception):
    """Falha de conexão ou de protocolo. A mensagem é fixa (nunca texto da página)."""


class ErroFerramenta(ErroMcp):
    """A ferramenta respondeu com erro (ex.: elemento não encontrado)."""

    def __init__(self, mensagem: str = "", codigo: str = "") -> None:
        super().__init__(mensagem)
        self.codigo = codigo


def _classificar_erro(textos: list[Any]) -> str:
    """Classifica o texto de erro em um código fixo seguro (LGPD: nunca devolve o texto)."""
    junto = "\n".join(t for t in textos if isinstance(t, str)).lower()
    if "target page, context or browser has been closed" in junto:
        return "alvo_fechado"
    if "client disconnected" in junto:
        return "desconectado"
    return ""


class ProcessoSaiu(ErroMcp):
    """O processo do MCP terminou (com `--offline`, o pacote fora do cache faz o npx sair na hora)."""


def limpar_pastas_antigas(base: str | None = None, idade_s: float = 900.0, agora: float | None = None) -> None:
    """Apaga pastas `painel-projudi-*` antigas da pasta temporária (de automações que não limparam).

    Só as mais velhas que `idade_s` (15 min, mais que o teto de uma automação): nunca a que está em uso.
    """
    raiz = Path(base or tempfile.gettempdir())
    agora = time.time() if agora is None else agora
    try:
        candidatas = [p for p in raiz.glob(PREFIXO_PASTA + "*") if p.is_dir() and not p.is_symlink()]
    except OSError:
        return
    for pasta in candidatas:
        try:
            if agora - pasta.stat().st_mtime >= idade_s:
                shutil.rmtree(pasta, ignore_errors=True)
        except OSError:
            continue


def apagar_pasta(pasta: str, tentativas: int = 3, pausa_s: float = 0.5) -> bool:
    """Apaga a pasta de saída; repete se algum arquivo ainda estiver preso pelo processo que saiu."""
    for tentativa in range(tentativas):
        shutil.rmtree(pasta, ignore_errors=True)
        if not Path(pasta).exists():
            return True
        if tentativa + 1 < tentativas:
            time.sleep(pausa_s)
    return False


def chave_do_navegador(config: Mapping[str, Any], navegador: str) -> str | None:
    """Chave da extensão no navegador em uso (cada instalação tem a sua). No Edge vale
    `chave_extensao_edge`; sem ela, e no Chrome, `chave_extensao`."""
    propria = chave_extensao_valida(config.get("chave_extensao_edge")) if navegador == "edge" else None
    return propria or chave_extensao_valida(config.get("chave_extensao"))


def chave_extensao_valida(valor: Any) -> str | None:
    return valor if isinstance(valor, str) and _CHAVE_EXTENSAO_VALIDA.fullmatch(valor) else None


def localizar_node(ambiente: Mapping[str, str] | None = None) -> tuple[str, str] | None:
    """(node.exe, npx-cli.js) da instalação do Node, ou None."""
    ambiente = os.environ if ambiente is None else ambiente
    candidatos = [Path(b) / "nodejs" / "node.exe" for b in filter(None, (ambiente.get("ProgramFiles"), ambiente.get("ProgramW6432")))]
    achado = shutil.which("node", path=ambiente.get("PATH", ""))
    if achado:
        candidatos.append(Path(achado))
    for node in candidatos:
        npx = node.parent / "node_modules" / "npm" / "bin" / "npx-cli.js"
        if node.is_file() and npx.is_file():
            return str(node), str(npx)
    return None


def _navegador_mcp(navegador: str) -> str:
    return "msedge" if isinstance(navegador, str) and navegador.strip().lower() == "edge" else "chrome"


def argumentos_mcp(
    node: str,
    npx: str,
    perfil: str,
    pasta_saida: str,
    navegador_de_teste: bool = False,
    navegador: str = "chrome",
) -> list[str]:
    """Linha de comando do MCP. `navegador_de_teste` (só nos testes): headless e isolado, sem extensão."""
    browser = _navegador_mcp(navegador)
    if navegador_de_teste:
        modo = ["--headless", "--isolated", "--browser", browser]
    else:
        modo = ["--extension", "--browser", browser, "--profile-dir-name", perfil,
                "--session-name", "Gabinete", "--session-color", "blue", "--cdp-timeout", str(CDP_TIMEOUT_S * 1000)]
    return [
        node, npx, "--offline", "-y", PACOTE, *modo,
        "--snapshot-mode", "none", "--console-level", "error", "--output-dir", pasta_saida,
        "--redact-url-params", PARAMETROS_ESCONDIDOS,
    ]


def ambiente_mcp(chave_extensao: str | None, base: Mapping[str, str] | None = None) -> dict[str, str]:
    """Ambiente do subprocesso: sem variáveis PLAYWRIGHT_MCP_* herdadas; a chave só se for válida."""
    base = os.environ if base is None else base
    ambiente = {k: v for k, v in base.items() if not k.upper().startswith("PLAYWRIGHT_MCP_")}
    chave = chave_extensao_valida(chave_extensao)
    if chave:
        ambiente[VARIAVEL_EXTENSAO] = chave
    return ambiente


def _popen_mcp(argumentos: list[str], ambiente: dict[str, str], pasta: str) -> subprocess.Popen:
    opcoes: dict[str, Any] = {"stdin": subprocess.PIPE, "stdout": subprocess.PIPE, "stderr": subprocess.DEVNULL, "cwd": pasta, "env": ambiente}
    if sys.platform == "win32":
        opcoes["creationflags"] = subprocess.CREATE_NO_WINDOW
    return subprocess.Popen(argumentos, **opcoes)  # noqa: S603 - lista de argumentos, sem shell


def _matar_arvore(pid: int) -> None:
    if sys.platform == "win32":
        subprocess.run(  # noqa: S603 - lista fixa; só este PID e os filhos dele
            ["taskkill", "/T", "/F", "/PID", str(pid)],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=15, check=False, creationflags=subprocess.CREATE_NO_WINDOW,
        )


class ClienteMcp:
    """Uma sessão do MCP: `iniciar`, várias `ferramenta` e `fechar` (sempre)."""

    def __init__(
        self,
        argumentos: list[str],
        ambiente: dict[str, str],
        pasta: str,
        popen: Callable[[list[str], dict[str, str], str], Any] = _popen_mcp,
        matar_arvore: Callable[[int], None] = _matar_arvore,
        urls_da_rotina: frozenset[str] = frozenset(),
    ):
        self._urls_da_rotina = urls_da_rotina  # vazio: só as ferramentas básicas
        self._argumentos = argumentos
        self._ambiente = ambiente
        self._pasta = pasta
        self._popen = popen
        self._matar_arvore = matar_arvore
        self._processo: Any = None
        self._fila: queue.Queue = queue.Queue()
        self._proximo_id = 0
        self._escrita = threading.Lock()

    def iniciar(self, limite_s: float = 90.0) -> None:
        try:
            self._processo = self._popen(self._argumentos, self._ambiente, self._pasta)
        except OSError:
            raise ErroMcp("não foi possível iniciar o Playwright MCP") from None
        threading.Thread(target=self._ler_saida, daemon=True).start()
        self._pedir("initialize", {
            "protocolVersion": PROTOCOLO, "capabilities": {}, "clientInfo": {"name": "painel-gabinete", "version": "1"},
        }, limite_s)
        self._enviar({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def ferramenta(self, nome: str, argumentos: dict[str, Any], limite_s: float) -> str:
        """Chama uma ferramenta permitida e devolve o texto da resposta (só para a memória)."""
        if self._da_rotina(nome, argumentos):
            return self._executar(nome, argumentos, limite_s)
        if nome in PROIBIDAS or nome not in PERMITIDAS:
            raise ValueError("ferramenta não permitida")
        if not set(argumentos) <= PERMITIDAS[nome]:
            raise ValueError("argumento não permitido")
        if nome == "browser_tabs" and argumentos.get("action") not in ACOES_ABAS:
            raise ValueError("só listar ou abrir aba nova")
        if nome == "browser_tabs" and argumentos.get("action") == "list" and "url" in argumentos:
            raise ValueError("argumento não permitido")
        return self._executar(nome, argumentos, limite_s)

    def _da_rotina(self, nome: str, argumentos: dict[str, Any]) -> bool:
        """Chamadas extras da rotina de sessão única, com a forma exata conferida."""
        if not self._urls_da_rotina:
            return False
        if nome == "browser_navigate":
            return set(argumentos) == {"url"} and argumentos["url"] in self._urls_da_rotina
        return (
            nome == "browser_tabs" and set(argumentos) == {"action", "index"}
            and argumentos["action"] in ACOES_ABAS_ROTINA and type(argumentos["index"]) is int and argumentos["index"] >= 0
        )

    def _executar(self, nome: str, argumentos: dict[str, Any], limite_s: float) -> str:
        resultado = self._pedir("tools/call", {"name": nome, "arguments": argumentos}, limite_s)
        if not isinstance(resultado, dict):
            raise ErroMcp("resposta inválida do Playwright MCP")
        textos = [c.get("text", "") for c in resultado.get("content") or [] if isinstance(c, dict) and c.get("type") == "text"]
        if resultado.get("isError"):
            raise ErroFerramenta("a ferramenta respondeu com erro", codigo=_classificar_erro(textos))
        return "\n".join(t for t in textos if isinstance(t, str))

    def fechar(self, espera_s: float = 10.0) -> None:
        """Fecha o stdin e espera sair; se não sair, encerra a árvore do PID (duas vezes, se preciso)."""
        processo = self._processo
        if processo is None:
            return
        try:
            processo.stdin.close()
        except (OSError, ValueError):
            pass
        try:
            processo.wait(timeout=espera_s)
        except subprocess.TimeoutExpired:
            self.matar()

    def matar(self) -> None:
        """Encerra já a árvore do processo (só este PID e os filhos dele). Pode ser chamado de outra thread."""
        processo = self._processo
        if processo is None:
            return
        for _ in range(2):
            try:
                if processo.poll() is not None:
                    return
            except (OSError, ValueError):
                return
            try:
                self._matar_arvore(processo.pid)
            except (OSError, subprocess.SubprocessError):
                pass
            try:
                processo.wait(timeout=5)
                return
            except subprocess.TimeoutExpired:
                continue
        try:
            processo.kill()
        except OSError:
            pass

    # --- protocolo ---

    def _ler_saida(self) -> None:
        try:
            for linha in self._processo.stdout:
                try:
                    mensagem = json.loads(linha)
                except ValueError:
                    continue
                if isinstance(mensagem, dict):
                    self._fila.put(mensagem)
        except (OSError, ValueError):
            pass
        self._fila.put(None)  # fim da saída: o processo saiu

    def _enviar(self, mensagem: dict[str, Any]) -> None:
        dados = (json.dumps(mensagem, ensure_ascii=False) + "\n").encode("utf-8")
        with self._escrita:
            try:
                self._processo.stdin.write(dados)
                self._processo.stdin.flush()
            except (OSError, ValueError):
                raise ErroMcp("o Playwright MCP parou de responder") from None

    def _pedir(self, metodo: str, parametros: dict[str, Any], limite_s: float) -> Any:
        self._proximo_id += 1
        ident = self._proximo_id
        self._enviar({"jsonrpc": "2.0", "id": ident, "method": metodo, "params": parametros})
        fim = time.monotonic() + limite_s
        while True:
            restante = fim - time.monotonic()
            if restante <= 0:
                raise ErroMcp("o Playwright MCP passou do tempo limite")
            try:
                mensagem = self._fila.get(timeout=restante)
            except queue.Empty:
                raise ErroMcp("o Playwright MCP passou do tempo limite") from None
            if mensagem is None:
                self._fila.put(None)
                raise ProcessoSaiu("o Playwright MCP saiu")
            if "method" in mensagem:
                if "id" in mensagem:  # pedido do servidor: só "ping" é atendido
                    resposta: dict[str, Any] = {"jsonrpc": "2.0", "id": mensagem["id"]}
                    if mensagem["method"] == "ping":
                        resposta["result"] = {}
                    else:
                        resposta["error"] = {"code": -32601, "message": "não suportado"}
                    self._enviar(resposta)
                continue  # notificações são ignoradas
            if mensagem.get("id") != ident:
                continue  # resposta atrasada de um pedido que já passou do tempo
            if "error" in mensagem:
                raise ErroMcp("o Playwright MCP recusou o pedido")
            return mensagem.get("result")
