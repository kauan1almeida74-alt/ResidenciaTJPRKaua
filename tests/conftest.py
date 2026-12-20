from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from domains import login, mcp, projudi
from domains.automacao import Automacao
from domains.janelas import Area
from domains.navegador import LancadorChrome
from main import criar_app

FIXTURES = Path(__file__).parent / "fixtures"
BASE = "http://127.0.0.1:8780"
CHROME_FALSO = "C:/falso/chrome.exe"


@pytest.fixture(autouse=True)
def sem_abrir(monkeypatch):
    # Rede de segurança: nenhum teste abre o Chrome nem roda o PowerShell de verdade.
    monkeypatch.setenv("PAINEL_SEM_ABRIR", "1")
    # Sem modo de desenvolvimento, salvo no teste que o liga.
    monkeypatch.delenv("PAINEL_DEV", raising=False)
    # Nem observação do login (PowerShell) nem Playwright MCP (Node) de verdade, mesmo com a
    # Automacao padrão: as peças reais são procuradas no módulo na hora do uso.
    monkeypatch.setattr(login, "disponivel", lambda: False)
    monkeypatch.setattr(mcp, "localizar_node", lambda *_a, **_k: None)


class ExecutorFalso:
    """Faz o papel do Projudi pelo Playwright: só registra a configuração e devolve um resultado fixo."""

    def __init__(self, disponivel: bool = True, resultado: projudi.Resultado | None = None):
        self._disponivel = disponivel
        self.resultado = resultado or projudi.Resultado("concluida", "", True)
        self.execucoes: list[projudi.ConfigProjudi] = []

    def disponivel(self) -> bool:
        return self._disponivel

    def __call__(self, cfg: projudi.ConfigProjudi, _cancelada) -> projudi.Resultado:
        self.execucoes.append(cfg)
        return self.resultado


class Sistema:
    """Chrome, monitores, PowerShell e botão ENTRAR falsos: só registram o que seria feito."""

    def __init__(self, segundo_monitor: Area | None = None, chrome: str | None = CHROME_FALSO, entrar_responde: bool = True):
        self.segundo_monitor = segundo_monitor
        self.chrome = chrome
        self.comandos: list[list[str]] = []
        self.movidas: list[tuple[int, Area]] = []
        self.avisos: list[list[str]] = []
        self.entrar_responde = entrar_responde
        self.entradas: list[int] = []  # janelas em que o ENTRAR (falso) seria apertado
        self._proxima_janela = 100
        self.observacoes: list[tuple[int, int]] = []  # (janela, espera_s) da observação (falsa) do login
        self.resposta_login = "feito"
        self.executor = ExecutorFalso()

    def popen(self, argumentos: list[str]) -> None:
        self.comandos.append(list(argumentos))

    def esperar_nova(self, _chrome: str, _antes: set[int]) -> int:
        self._proxima_janela += 1
        return self._proxima_janela

    def mover(self, hwnd: int, area: Area) -> bool:
        self.movidas.append((hwnd, area))
        return True

    def apertar_entrar(self, hwnd: int) -> bool:
        self.entradas.append(hwnd)
        return self.entrar_responde

    def observar(self, janela: int, espera_s: int, _cancelar) -> str:
        self.observacoes.append((janela, espera_s))
        return self.resposta_login

    def automacao(self) -> Automacao:
        # Threads rodam na hora (síncronas): o estado já vem pronto na resposta.
        return Automacao(observar=self.observar, observar_disponivel=lambda: True, executor=self.executor, em_fundo=lambda f: f())

    def lancador(self) -> LancadorChrome:
        return LancadorChrome(
            localizar=lambda: self.chrome,
            popen=self.popen,
            monitor_secundario=lambda: self.segundo_monitor,
            janelas_chrome=lambda _chrome: set(),
            esperar_nova=self.esperar_nova,
            mover=self.mover,
            apertar_entrar=self.apertar_entrar,
        )


@pytest.fixture
def sistema() -> Sistema:
    return Sistema()


@pytest.fixture
def pasta_front(tmp_path: Path) -> Path:
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><title>Painel fictício</title>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log('ok')", encoding="utf-8")
    # Arquivo fora da pasta pública: nunca pode ser servido.
    (tmp_path / "segredo.json").write_text('{"usuario": "NAO_PODE_SAIR"}', encoding="utf-8")
    return dist


def novo_cliente(sistema: Sistema, pasta_front: Path, config_local: Path = FIXTURES / "acessos.ficticio.json") -> TestClient:
    app = criar_app(
        config_local=config_local,
        pasta_front=pasta_front,
        lancador=sistema.lancador(),
        executar_aviso=sistema.avisos.append,
        automacao=sistema.automacao(),
    )
    return TestClient(app, base_url=BASE)


@pytest.fixture
def cliente(sistema: Sistema, pasta_front: Path) -> TestClient:
    return novo_cliente(sistema, pasta_front)
