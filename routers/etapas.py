from pathlib import Path
from typing import Any

from fastapi import APIRouter

from domains.etapas import etapas_publicas


def criar_rotas_etapas(config_local: Path) -> APIRouter:
    rotas = APIRouter(prefix="/api")

    @rotas.get("/etapas")
    def etapas() -> dict[str, Any]:
        # Lido a cada pedido: mudanças no arquivo local valem sem reiniciar.
        return etapas_publicas(config_local)

    return rotas
