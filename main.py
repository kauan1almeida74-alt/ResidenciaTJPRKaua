"""Painel local do gabinete: API FastAPI e build do front-end em http://127.0.0.1:8780."""
import secrets
from collections.abc import Callable
from pathlib import Path

from fastapi import FastAPI

from core.config import CONFIG_LOCAL, HOST, HOSTS_PERMITIDOS, PASTA_FRONT, PORTA
from core.estaticos import criar_rotas_estaticas
from core.seguranca import ORIGEM_VITE, ProtecaoLocal, modo_dev, origens_permitidas
from domains.automacao import Automacao
from domains.navegador import LancadorChrome
from routers import saude
from routers.etapas import criar_rotas_etapas
from routers.rotina import criar_rotas_rotina


def criar_app(
    config_local: Path = CONFIG_LOCAL,
    pasta_front: Path = PASTA_FRONT,
    lancador: LancadorChrome | None = None,
    executar_aviso: Callable[[list[str]], None] | None = None,
    automacao: Automacao | None = None,
) -> FastAPI:
    # Sem /docs: a página de documentação carrega arquivos de fora do computador.
    app = FastAPI(title="Painel do Gabinete", docs_url=None, redoc_url=None, openapi_url=None)
    # Chave da sessão: vale enquanto o servidor estiver no ar e protege os POST contra outros sites.
    chave_sessao = secrets.token_urlsafe(32)
    app.include_router(saude.rotas)
    app.include_router(criar_rotas_etapas(config_local))
    app.include_router(criar_rotas_rotina(config_local, chave_sessao, lancador, executar_aviso, automacao))
    app.include_router(criar_rotas_estaticas(pasta_front))  # por último: pega o resto
    # A origem do Vite (npm run dev) só vale com PAINEL_DEV=1.
    app.add_middleware(
        ProtecaoLocal, hosts_permitidos=HOSTS_PERMITIDOS, chave_sessao=chave_sessao, origens_permitidas=origens_permitidas()
    )
    return app


app = criar_app()

if __name__ == "__main__":
    import uvicorn

    print(f"Painel do gabinete: http://{HOST}:{PORTA}")
    if modo_dev():
        print(f"Modo de desenvolvimento (PAINEL_DEV=1): aceita POST vindo de {ORIGEM_VITE}.")
    uvicorn.run(app, host=HOST, port=PORTA, server_header=False, proxy_headers=False, log_level="warning")
