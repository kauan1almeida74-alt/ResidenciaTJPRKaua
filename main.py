"""Painel local do gabinete: API FastAPI e build do front-end em http://127.0.0.1:8780."""
from pathlib import Path

from fastapi import FastAPI

from core.config import CONFIG_LOCAL, HOST, HOSTS_PERMITIDOS, PASTA_FRONT, PORTA
from core.estaticos import criar_rotas_estaticas
from core.seguranca import ProtecaoLocal
from routers import saude
from routers.etapas import criar_rotas_etapas


def criar_app(config_local: Path = CONFIG_LOCAL, pasta_front: Path = PASTA_FRONT) -> FastAPI:
    # Sem /docs: a página de documentação carrega arquivos de fora do computador.
    app = FastAPI(title="Painel do Gabinete", docs_url=None, redoc_url=None, openapi_url=None)
    app.include_router(saude.rotas)
    app.include_router(criar_rotas_etapas(config_local))
    app.include_router(criar_rotas_estaticas(pasta_front))  # por último: pega o resto
    app.add_middleware(ProtecaoLocal, hosts_permitidos=HOSTS_PERMITIDOS)
    return app


app = criar_app()

if __name__ == "__main__":
    import uvicorn

    print(f"Painel do gabinete: http://{HOST}:{PORTA}")
    uvicorn.run(app, host=HOST, port=PORTA, server_header=False, proxy_headers=False, log_level="warning")
