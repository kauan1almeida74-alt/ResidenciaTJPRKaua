"""Entrega o build do front-end sem deixar sair da pasta dist/."""
from pathlib import Path, PurePosixPath

from fastapi import APIRouter
from fastapi.responses import FileResponse, PlainTextResponse, Response

TIPOS = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
}


def caminho_seguro(base: Path, relativo: str) -> Path | None:
    """Devolve o arquivo pedido dentro de `base`, ou None se o caminho tentar sair dela."""
    if "\x00" in relativo or "\\" in relativo or ":" in relativo:
        return None
    partes = PurePosixPath(relativo.lstrip("/")).parts
    if any(parte == ".." for parte in partes):
        return None
    base = base.resolve()
    alvo = (base.joinpath(*partes) if partes else base / "index.html").resolve()
    return alvo if alvo.is_relative_to(base) and alvo != base else None


def criar_rotas_estaticas(pasta_front: Path) -> APIRouter:
    rotas = APIRouter()

    @rotas.get("/{caminho:path}", include_in_schema=False)
    def arquivo(caminho: str) -> Response:
        if caminho == "api" or caminho.startswith("api/"):
            return PlainTextResponse("Não encontrado.", status_code=404)
        alvo = caminho_seguro(pasta_front, caminho)
        if alvo is None:
            return PlainTextResponse("Caminho inválido.", status_code=400)
        if not (pasta_front / "index.html").is_file():
            return PlainTextResponse(
                "O front-end ainda não foi compilado. Rode: npm run build", status_code=503
            )
        if not alvo.is_file():
            return PlainTextResponse("Não encontrado.", status_code=404)
        return FileResponse(alvo, media_type=TIPOS.get(alvo.suffix.lower(), "application/octet-stream"))

    return rotas
