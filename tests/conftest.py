from pathlib import Path

import pytest
from fastapi.testclient import TestClient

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
    )
    return TestClient(app, base_url=BASE)


@pytest.fixture
def cliente(sistema: Sistema, pasta_front: Path) -> TestClient:
    return novo_cliente(sistema, pasta_front)
