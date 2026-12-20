"""Rotas que agem no computador: abrir a rotina no Chrome e mostrar aviso do Windows.

Chave de sessão, Origin, Sec-Fetch-Site e Content-Type são conferidos antes, em `core/seguranca.py`.
`GET /api/rotina/estado` só lê o estado das automações (login do TJPR e Projudi), sem efeito colateral.
"""
from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from domains import avisos, navegador
from domains.automacao import Automacao

LIMITE_CORPO = 4096
CAMPO_SESSAO = "chave"  # nome do campo em GET /api/sessao


def _erro(status: int, mensagem: str) -> JSONResponse:
    return JSONResponse({"erro": mensagem}, status_code=status)


def _grande_demais() -> JSONResponse:
    return _erro(413, "O pedido é grande demais.")


async def _corpo_json(pedido: Request) -> dict[str, Any] | JSONResponse:
    """Lê o corpo JSON (um objeto) sem passar de LIMITE_CORPO. Devolve o objeto ou a resposta de erro."""
    declarado = pedido.headers.get("content-length")
    if declarado is not None:
        # Confere o tamanho declarado antes de ler qualquer byte.
        if not declarado.isascii() or not declarado.isdigit():
            return _erro(400, "O pedido não é um JSON válido.")
        if int(declarado) > LIMITE_CORPO:
            return _grande_demais()
    # Confere também o tamanho real, pedaço a pedaço (vale para corpo sem content-length).
    bruto = bytearray()
    async for pedaco in pedido.stream():
        bruto += pedaco
        if len(bruto) > LIMITE_CORPO:
            return _grande_demais()
    try:
        corpo = json.loads(bytes(bruto))
    except (ValueError, UnicodeDecodeError):
        corpo = None
    return corpo if isinstance(corpo, dict) else _erro(400, "O pedido não é um JSON válido.")


def criar_rotas_rotina(
    config_local: Path,
    chave_sessao: str,
    lancador: navegador.LancadorChrome | None = None,
    executar_aviso: Callable[[list[str]], None] | None = None,
    automacao: Automacao | None = None,
) -> APIRouter:
    rotas = APIRouter(prefix="/api")
    lancador = lancador or navegador.LancadorChrome()
    automacao = automacao or Automacao()

    @rotas.get("/sessao")
    def sessao() -> dict[str, str]:
        return {CAMPO_SESSAO: chave_sessao}

    @rotas.post("/rotina/abrir")
    async def abrir(pedido: Request) -> JSONResponse:
        corpo = await _corpo_json(pedido)
        if isinstance(corpo, JSONResponse):
            return corpo
        grupo, monitores = corpo.get("grupo"), corpo.get("monitores")
        if grupo not in navegador.GRUPOS:
            return _erro(400, "Grupo inválido.")
        if type(monitores) is not int or monitores not in (1, 2):
            return _erro(400, "Número de monitores inválido.")
        try:
            resposta = await run_in_threadpool(
                navegador.abrir, config_local, grupo, monitores, lancador, navegador.simulacao_ligada(), automacao
            )
        except navegador.ErroAbertura as erro:
            return _erro(erro.status, erro.mensagem)
        return JSONResponse(resposta)

    @rotas.get("/rotina/estado")
    def estado() -> dict[str, str]:
        return automacao.estado()

    @rotas.post("/avisar")
    async def avisar(pedido: Request) -> JSONResponse:
        corpo = await _corpo_json(pedido)
        if isinstance(corpo, JSONResponse):
            return corpo
        motivo = corpo.get("motivo")
        if not isinstance(motivo, str) or motivo not in avisos.MENSAGENS:
            return _erro(400, "Motivo de aviso não permitido.")
        try:
            if executar_aviso is None:
                resposta = avisos.avisar(motivo, navegador.simulacao_ligada())
            else:
                resposta = avisos.avisar(motivo, navegador.simulacao_ligada(), executar_aviso)
        except OSError:
            return _erro(500, "Não foi possível mostrar o aviso do Windows.")
        return JSONResponse(resposta)

    return rotas
