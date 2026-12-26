"""Ajudante do `iniciar-painel.cmd`: porta ocupada, front-end desatualizado e espera do painel.

Uso (a partir da raiz do projeto):
  python scripts/iniciar_painel.py porta             -> sai com 1 se a porta 8780 já estiver em uso
  python scripts/iniciar_painel.py precisa-compilar  -> sai com 1 se o front-end precisar de `npm run build`
  python scripts/iniciar_painel.py abrir-quando-pronto -> espera /api/saude responder e só então abre o navegador

Fica em Python (e não no .cmd) para as mensagens com acento saírem certas no console.
Só fala com 127.0.0.1:8780 (o próprio painel); nada de site externo.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parent.parent
HOST, PORTA = "127.0.0.1", 8780
URL_PAINEL = f"http://{HOST}:{PORTA}"
URL_SAUDE = f"{URL_PAINEL}/api/saude"
FRONT = RAIZ / "frontend"
VARIAVEL_NAVEGADOR = "PAINEL_NAVEGADOR"

MSG_PORTA_OCUPADA = "O painel já está aberto. Feche a janela do painel antigo e rode de novo."
MSG_SEM_RESPOSTA = "O painel não respondeu a tempo. Veja as mensagens acima nesta janela."


def porta_em_uso(host: str = HOST, porta: int = PORTA) -> bool:
    """True se alguém já escuta na porta (conecta) ou se ela não pode ser reservada (bind falha)."""
    try:
        with socket.create_connection((host, porta), timeout=1):
            return True
    except OSError:
        pass
    teste = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        teste.bind((host, porta))
    except OSError:
        return True
    finally:
        teste.close()
    return False


def _arquivos_do_front(front: Path) -> Iterable[Path]:
    for pasta in (front / "src", front / "public"):
        if pasta.is_dir():
            yield from (p for p in pasta.rglob("*") if p.is_file())
    for nome in ("index.html", "package.json", "vite.config.ts", "tsconfig.json"):
        caminho = front / nome
        if caminho.is_file():
            yield caminho


def precisa_compilar(front: Path = FRONT) -> bool:
    """True se `dist/index.html` não existe ou se algum fonte do front-end é mais novo que ele."""
    construido = front / "dist" / "index.html"
    try:
        referencia = construido.stat().st_mtime
    except OSError:
        return True
    return any(p.stat().st_mtime > referencia for p in _arquivos_do_front(front))


def painel_respondeu(url: str = URL_SAUDE, timeout: float = 2.0) -> bool:
    # Sem proxy: o pedido vai direto para 127.0.0.1.
    abridor = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with abridor.open(url, timeout=timeout) as resposta:
            return resposta.status == 200 and json.loads(resposta.read(256)).get("ok") is True
    except (OSError, ValueError, AttributeError):
        return False


def esperar_e_abrir(
    abrir: Callable[[str], None],
    respondeu: Callable[[], bool] = painel_respondeu,
    limite_s: float = 60.0,
    intervalo_s: float = 0.5,
) -> bool:
    """Abre o navegador só depois que /api/saude responder. False se o tempo acabar (sem abrir)."""
    fim = time.monotonic() + limite_s
    while True:
        if respondeu():
            abrir(URL_PAINEL)
            return True
        if time.monotonic() >= fim:
            return False
        time.sleep(intervalo_s)


def _navegador_do_ambiente(ambiente: Mapping[str, str] | None = None) -> str | None:
    ambiente = os.environ if ambiente is None else ambiente
    valor = ambiente.get(VARIAVEL_NAVEGADOR)
    if isinstance(valor, str):
        limpo = valor.strip().lower()
        if limpo in ("chrome", "edge"):
            return limpo
    return None


def _localizar_executavel(navegador: str) -> str | None:
    if str(RAIZ) not in sys.path:
        sys.path.insert(0, str(RAIZ))
    from domains.navegador import localizar_navegador

    return localizar_navegador(navegador)


def _abrir_navegador(
    url: str,
    ambiente: Mapping[str, str] | None = None,
    localizar: Callable[[str], str | None] = _localizar_executavel,
    popen: Callable[..., Any] = subprocess.Popen,
) -> None:  # pragma: no cover - abre o navegador real
    navegador = _navegador_do_ambiente(ambiente)
    if navegador is not None:
        executavel = localizar(navegador)
        if executavel:
            opcoes: dict[str, Any] = {
                "stdin": subprocess.DEVNULL,
                "stdout": subprocess.DEVNULL,
                "stderr": subprocess.DEVNULL,
                "close_fds": True,
            }
            if sys.platform == "win32":
                opcoes["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
            try:
                popen([executavel, url], **opcoes)  # noqa: S603 - lista de argumentos, sem shell
                return
            except OSError:
                pass
    if sys.platform == "win32":
        os.startfile(url)  # noqa: S606 - endereço fixo do painel local
    else:
        import webbrowser

        webbrowser.open(url)


def main(argumentos: list[str]) -> int:
    comando = argumentos[0] if argumentos else ""
    if comando == "porta":
        if porta_em_uso():
            print(MSG_PORTA_OCUPADA)
            return 1
        return 0
    if comando == "precisa-compilar":
        return 1 if precisa_compilar() else 0
    if comando == "abrir-quando-pronto":
        if esperar_e_abrir(_abrir_navegador):
            return 0
        print(MSG_SEM_RESPOSTA)
        return 1
    print("Uso: iniciar_painel.py porta | precisa-compilar | abrir-quando-pronto")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
