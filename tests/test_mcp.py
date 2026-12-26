"""Cliente do Playwright MCP com um processo FALSO: nenhum Node, navegador ou rede."""
import json
import queue
import subprocess

import pytest

from domains import mcp
from domains.mcp import ClienteMcp, ErroFerramenta, ErroMcp, ambiente_mcp, argumentos_mcp


class Entrada:
    def __init__(self, processo):
        self.processo = processo
        self.fechada = False

    def write(self, dados: bytes) -> None:
        if self.fechada:
            raise ValueError("fechada")
        self.processo.receber(json.loads(dados.decode("utf-8")))

    def flush(self) -> None:
        pass

    def close(self) -> None:
        self.fechada = True


class ProcessoFalso:
    """Responde como o MCP: initialize, tools/call. `respostas` dá o resultado por ferramenta."""

    pid = 4242

    def __init__(self, respostas=None, sai_ao_fechar=True, mudo=False, sai_ao_matar=True):
        self.stdin = Entrada(self)
        self.sai_ao_matar = sai_ao_matar
        self.morto = False
        self.killed = False
        self.recebidas: list[dict] = []
        self._saida: queue.Queue = queue.Queue()
        self.respostas = respostas or {}
        self.sai_ao_fechar = sai_ao_fechar
        self.mudo = mudo
        self.antes: list[dict] = []  # mensagens do servidor mandadas antes de cada resposta

    @property
    def stdout(self):
        return self

    def __iter__(self):
        while True:
            item = self._saida.get()
            if item is None:
                return
            yield item

    def mandar(self, mensagem: dict) -> None:
        self._saida.put((json.dumps(mensagem) + "\n").encode())

    def receber(self, mensagem: dict) -> None:
        self.recebidas.append(mensagem)
        if self.mudo or "id" not in mensagem or "method" not in mensagem:
            return
        for extra in self.antes:
            self.mandar(extra)
        self.antes = []
        if mensagem["method"] == "initialize":
            self.mandar({"jsonrpc": "2.0", "id": mensagem["id"], "result": {"protocolVersion": "2025-06-18"}})
            return
        nome = mensagem["params"]["name"]
        resposta = self.respostas.get(nome, {"content": [{"type": "text", "text": f"ok {nome}"}]})
        if "erro_rpc" in resposta:
            self.mandar({"jsonrpc": "2.0", "id": mensagem["id"], "error": {"code": -1, "message": "x"}})
        elif resposta.get("sair"):
            self._saida.put(None)
        else:
            self.mandar({"jsonrpc": "2.0", "id": mensagem["id"], "result": resposta})

    def wait(self, timeout=None):
        if self.morto or (self.stdin.fechada and self.sai_ao_fechar):
            self._saida.put(None)
            return 0
        raise subprocess.TimeoutExpired("node", timeout)

    def poll(self):
        return 0 if self.morto or (self.stdin.fechada and self.sai_ao_fechar) else None

    def kill(self):
        self.killed = True
        self.morto = True


def _cliente(processo: ProcessoFalso, mortos: list | None = None) -> ClienteMcp:
    mortos = [] if mortos is None else mortos

    def matar_arvore(pid):
        mortos.append(pid)
        if processo.sai_ao_matar:
            processo.morto = True

    cliente = ClienteMcp(["node", "npx"], {}, "C:/tmp/x", popen=lambda *_a: processo, matar_arvore=matar_arvore)
    cliente.iniciar(limite_s=2)
    return cliente


def test_inicia_com_initialize_e_initialized():
    processo = ProcessoFalso()
    _cliente(processo)
    assert [m["method"] for m in processo.recebidas] == ["initialize", "notifications/initialized"]
    assert processo.recebidas[0]["params"]["clientInfo"]["name"] == "painel-gabinete"


def test_ferramenta_devolve_o_texto():
    processo = ProcessoFalso({"browser_snapshot": {"content": [{"type": "text", "text": "### Page"}, {"type": "image"}]}})
    assert _cliente(processo).ferramenta("browser_snapshot", {}, 2) == "### Page"
    chamada = processo.recebidas[-1]
    assert chamada["method"] == "tools/call" and chamada["params"] == {"name": "browser_snapshot", "arguments": {}}


@pytest.mark.parametrize(
    "nome", ["browser_run_code_unsafe", "browser_file_upload", "browser_type", "browser_fill_form", "browser_press_key",
             "browser_evaluate", "browser_navigate", "browser_close", "browser_take_screenshot", "browser_find"],
)
def test_ferramenta_fora_da_lista_nao_e_chamada(nome):
    processo = ProcessoFalso()
    cliente = _cliente(processo)
    with pytest.raises(ValueError):
        cliente.ferramenta(nome, {}, 2)
    assert len(processo.recebidas) == 2  # só o início


@pytest.mark.parametrize(
    "nome, argumentos",
    [("browser_snapshot", {"filename": "x.md"}), ("browser_tabs", {"action": "close"}), ("browser_tabs", {"action": "list", "url": "x"}),
     ("browser_tabs", {"action": "select", "index": 0}), ("browser_tabs", {"action": "new", "index": 0}), ("browser_click", {"target": "e1", "modifiers": ["Control"]}),
     ("browser_wait_for", {"text": "x"})],
)
def test_argumento_fora_da_lista_nao_e_chamado(nome, argumentos):
    processo = ProcessoFalso()
    cliente = _cliente(processo)
    with pytest.raises(ValueError):
        cliente.ferramenta(nome, argumentos, 2)
    assert len(processo.recebidas) == 2


def test_erro_da_ferramenta():
    processo = ProcessoFalso({"browser_click": {"content": [{"type": "text", "text": "Ref not found"}], "isError": True}})
    with pytest.raises(ErroFerramenta) as erro:
        _cliente(processo).ferramenta("browser_click", {"target": "e9"}, 2)
    assert "Ref" not in str(erro.value)  # mensagem fixa, sem texto da resposta
    assert erro.value.codigo == ""
    assert ErroFerramenta("só mensagem").codigo == ""  # compatibilidade retroativa


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("Error: browserBackend.callTool: Target page, context or browser has been closed https://projudi.tjpr.jus.br/sigilo", "alvo_fechado"),
        ("TARGET PAGE, CONTEXT OR BROWSER HAS BEEN CLOSED", "alvo_fechado"),
        ("Error: Client disconnected (https://exemplo.test/param=abc)", "desconectado"),
        ("CLIENT DISCONNECTED", "desconectado"),
        ("Outro erro com https://projudi.tjpr.jus.br/processo/123", ""),
    ],
)
def test_erro_da_ferramenta_classifica_codigo_sem_vazar_texto(texto, esperado):
    processo = ProcessoFalso({"browser_tabs": {"content": [{"type": "text", "text": texto}], "isError": True}})
    with pytest.raises(ErroFerramenta) as erro:
        _cliente(processo).ferramenta("browser_tabs", {"action": "list"}, 2)
    assert erro.value.codigo == esperado
    assert str(erro.value) == "a ferramenta respondeu com erro"
    assert "http" not in str(erro.value) and "Target" not in str(erro.value) and "disconnected" not in str(erro.value).lower()


def test_erro_de_protocolo_e_saida_do_processo():
    processo = ProcessoFalso({"browser_click": {"erro_rpc": True}, "browser_snapshot": {"sair": True}})
    cliente = _cliente(processo)
    with pytest.raises(ErroMcp):
        cliente.ferramenta("browser_click", {"target": "e1"}, 2)
    with pytest.raises(ErroMcp):
        cliente.ferramenta("browser_snapshot", {}, 2)
    with pytest.raises(ErroMcp):  # depois de sair, continua dando erro (sem travar)
        cliente.ferramenta("browser_snapshot", {}, 2)


def test_tempo_limite():
    processo = ProcessoFalso()
    cliente = _cliente(processo)
    processo.mudo = True
    with pytest.raises(ErroMcp):
        cliente.ferramenta("browser_snapshot", {}, 0.2)


def test_ping_do_servidor_e_respondido_e_notificacao_ignorada():
    processo = ProcessoFalso()
    cliente = _cliente(processo)
    processo.antes = [
        {"jsonrpc": "2.0", "method": "notifications/tools/list_changed"},
        {"jsonrpc": "2.0", "id": "s1", "method": "ping"},
        {"jsonrpc": "2.0", "id": "s2", "method": "roots/list"},
    ]
    assert cliente.ferramenta("browser_snapshot", {}, 2) == "ok browser_snapshot"
    respostas = {m["id"]: m for m in processo.recebidas if "method" not in m}
    assert respostas["s1"]["result"] == {} and "error" in respostas["s2"]


def test_fechar_espera_sair_sem_matar():
    processo = ProcessoFalso()
    mortos: list = []
    _cliente(processo, mortos).fechar(espera_s=0.1)
    assert processo.stdin.fechada and mortos == []


def test_fechar_mata_so_a_arvore_do_proprio_pid_se_nao_sair():
    processo = ProcessoFalso(sai_ao_fechar=False)
    mortos: list = []
    _cliente(processo, mortos).fechar(espera_s=0.1)
    assert mortos == [4242] and not processo.killed


def test_taskkill_repetido_se_o_processo_continuar():
    processo = ProcessoFalso(sai_ao_fechar=False, sai_ao_matar=False)
    mortos: list = []
    _cliente(processo, mortos).fechar(espera_s=0.1)
    assert mortos == [4242, 4242] and processo.killed  # duas vezes a árvore, depois o próprio processo


def test_matar_de_outra_thread_encerra_a_chamada_em_andamento():
    import threading

    processo = ProcessoFalso(sai_ao_fechar=False)
    mortos: list = []
    cliente = _cliente(processo, mortos)
    processo.mudo = True

    def matar_depois():
        import time

        time.sleep(0.1)
        cliente.matar()
        processo._saida.put(None)  # o processo morto fecha a saída

    threading.Thread(target=matar_depois).start()
    with pytest.raises(mcp.ProcessoSaiu):
        cliente.ferramenta("browser_snapshot", {}, 5)
    assert mortos == [4242]
    cliente.matar()  # de novo: já saiu, nada a fazer
    assert mortos == [4242]


def test_processo_que_sai_no_inicio_e_processo_saiu():
    processo = ProcessoFalso(mudo=True)
    cliente = ClienteMcp(["node", "npx"], {}, ".", popen=lambda *_a: processo)
    processo._saida.put(None)  # npx --offline sem o pacote: sai na hora
    with pytest.raises(mcp.ProcessoSaiu):
        cliente.iniciar(2)


def test_limpar_pastas_antigas(tmp_path):
    import os

    antiga = tmp_path / (mcp.PREFIXO_PASTA + "antiga")
    nova = tmp_path / (mcp.PREFIXO_PASTA + "nova")
    outra = tmp_path / "outra-coisa"
    for pasta in (antiga, nova, outra):
        pasta.mkdir()
        (pasta / "console.log").write_text("x", encoding="utf-8")
    os.utime(antiga, (1000, 1000))
    os.utime(outra, (1000, 1000))
    mcp.limpar_pastas_antigas(str(tmp_path), idade_s=900, agora=1000 + 901)
    assert not antiga.exists() and nova.exists() and outra.exists()


def test_apagar_pasta(tmp_path):
    pasta = tmp_path / "p"
    (pasta / "sub").mkdir(parents=True)
    assert mcp.apagar_pasta(str(pasta)) and not pasta.exists()


def test_popen_que_falha_vira_erro_mcp():
    def falhar(*_a):
        raise OSError("sem node")

    with pytest.raises(ErroMcp):
        ClienteMcp(["x"], {}, ".", popen=falhar).iniciar(1)


def test_argumentos_com_a_extensao():
    args = argumentos_mcp("C:/n/node.exe", "C:/n/npx-cli.js", "Perfil Ficticio 1", "C:/tmp/saida")
    assert args == [
        "C:/n/node.exe", "C:/n/npx-cli.js", "--offline", "-y", "@playwright/mcp@0.0.88",
        "--extension", "--browser", "chrome", "--profile-dir-name", "Perfil Ficticio 1",
        "--session-name", "Gabinete", "--session-color", "blue", "--cdp-timeout", "120000",
        "--snapshot-mode", "none", "--console-level", "error", "--output-dir", "C:/tmp/saida",
        "--redact-url-params", "state,nonce,code,code_challenge,session_state,access_token,id_token",
    ]


def test_argumentos_do_navegador_de_teste_nao_usam_a_extensao():
    args = argumentos_mcp("node", "npx", "Default", "saida", navegador_de_teste=True)
    assert "--extension" not in args and "--profile-dir-name" not in args
    assert {"--headless", "--isolated"} <= set(args)
    assert args[args.index("--browser") + 1] == "chrome"


@pytest.mark.parametrize("navegador, esperado", [("chrome", "chrome"), ("edge", "msedge"), ("EDGE", "msedge"), ("outro", "chrome")])
def test_argumentos_mcp_seleciona_browser_chrome_ou_msedge(navegador, esperado):
    args_real = argumentos_mcp("node", "npx", "Default", "saida", navegador=navegador)
    args_teste = argumentos_mcp("node", "npx", "Default", "saida", navegador_de_teste=True, navegador=navegador)
    assert args_real[args_real.index("--browser") + 1] == esperado
    assert args_teste[args_teste.index("--browser") + 1] == esperado


def test_ambiente_sem_variaveis_herdadas_e_chave_so_se_valida():
    base = {"PATH": "C:/x", "PLAYWRIGHT_MCP_ALLOWED_HOSTS": "*"}
    base["playwright_mcp_extension_" + "token"] = "herdada"  # variável herdada (minúsculas) também sai
    assert ambiente_mcp(None, base) == {"PATH": "C:/x"}
    assert ambiente_mcp("ChaveFicticia123", base) == {"PATH": "C:/x", mcp.VARIAVEL_EXTENSAO: "ChaveFicticia123"}
    assert ambiente_mcp("curta", base) == {"PATH": "C:/x"}
    assert ambiente_mcp("com espaco e mais", base) == {"PATH": "C:/x"}


def test_rede_de_seguranca_esconde_o_node():
    assert mcp.localizar_node() is None  # o conftest troca a função: nenhum teste comum roda o MCP


def test_localizar_node_real(tmp_path, monkeypatch):
    monkeypatch.undo()  # volta a função real só neste teste (procura em pastas temporárias)
    from domains import mcp as modulo

    assert modulo.localizar_node({"ProgramFiles": str(tmp_path), "PATH": ""}) is None
    node = tmp_path / "nodejs" / "node.exe"
    npx = tmp_path / "nodejs" / "node_modules" / "npm" / "bin" / "npx-cli.js"
    npx.parent.mkdir(parents=True)
    node.write_bytes(b"")
    assert modulo.localizar_node({"ProgramFiles": str(tmp_path), "PATH": ""}) is None  # falta o npx-cli.js
    npx.write_bytes(b"")
    assert modulo.localizar_node({"ProgramFiles": str(tmp_path), "PATH": ""}) == (str(node), str(npx))


# --- chamadas extras da rotina de sessão única ---

LINK = "https://example.com/pasta"


def _cliente_da_rotina(processo):
    cliente = ClienteMcp(["node", "npx"], {}, ".", popen=lambda *_a: processo, urls_da_rotina=frozenset({LINK}))
    cliente.iniciar(2)
    return cliente


@pytest.mark.parametrize("nome, argumentos", [
    ("browser_tabs", {"action": "close", "index": 0}), ("browser_tabs", {"action": "select", "index": 1}), ("browser_navigate", {"url": LINK}),
])
def test_rotina_aceita_as_chamadas_extras_na_forma_exata(nome, argumentos):
    assert _cliente_da_rotina(ProcessoFalso()).ferramenta(nome, argumentos, 2) == f"ok {nome}"


@pytest.mark.parametrize("nome, argumentos", [
    ("browser_tabs", {"action": "close"}), ("browser_tabs", {"action": "close", "index": -1}), ("browser_tabs", {"action": "close", "index": True}),
    ("browser_tabs", {"action": "select", "index": "0"}), ("browser_navigate", {"url": "https://outro.example.com/"}),
    ("browser_evaluate", {"function": "x"}), ("browser_type", {"target": "e1", "text": "x"}),
])
def test_rotina_recusa_o_resto(nome, argumentos):
    with pytest.raises(ValueError):
        _cliente_da_rotina(ProcessoFalso()).ferramenta(nome, argumentos, 2)


def test_chave_de_cada_navegador():
    duas = {"chave_extensao": "ChaveFicticiaChrome", "chave_extensao_edge": "ChaveFicticiaEdge"}
    assert mcp.chave_do_navegador(duas, "chrome") == "ChaveFicticiaChrome"
    assert mcp.chave_do_navegador(duas, "edge") == "ChaveFicticiaEdge"
    assert mcp.chave_do_navegador({"chave_extensao": "ChaveFicticiaChrome"}, "edge") == "ChaveFicticiaChrome"
    assert mcp.chave_do_navegador({"chave_extensao": "", "chave_extensao_edge": "ChaveFicticiaEdge"}, "chrome") is None
