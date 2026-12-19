"""Etapas e atalhos da rotina, sem dado sensível.

Lê `config/acessos.local.json` e devolve só `id`, `nome` e `tela` de cada item:
nunca usuário, e-mail, links nem outros campos.
"""
import json
from pathlib import Path
from typing import Any

TELAS = ("principal", "secundaria")
LIMITE_ID = 60
LIMITE_NOME = 120
AVISO_SEM_CONFIG = "config/acessos.local.json não encontrado ou inválido"


def _item_publico(bruto: Any) -> dict[str, str] | None:
    if not isinstance(bruto, dict):
        return None
    ident, nome = bruto.get("id"), bruto.get("nome")
    if not isinstance(ident, str) or not isinstance(nome, str) or not ident.strip() or not nome.strip():
        return None
    tela = bruto.get("tela") if bruto.get("tela") in TELAS else "principal"
    return {"id": ident.strip()[:LIMITE_ID], "nome": nome.strip()[:LIMITE_NOME], "tela": tela}


def _lista_publica(bruta: Any) -> list[dict[str, str]]:
    if not isinstance(bruta, list):
        return []
    itens: list[dict[str, str]] = []
    vistos: set[str] = set()
    for item in map(_item_publico, bruta):
        if item is None or item["id"] in vistos:
            continue
        vistos.add(item["id"])
        itens.append(item)
    return itens


def etapas_publicas(caminho: Path) -> dict[str, Any]:
    """Etapas da rotina e atalhos prontos para a tela. Sem a configuração local, devolve listas vazias e um aviso."""
    try:
        config = json.loads(caminho.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        config = None
    if not isinstance(config, dict):
        return {"monitores": 1, "etapas": [], "atalhos": [], "aviso": AVISO_SEM_CONFIG}

    etapas = _lista_publica(config.get("etapas"))
    resposta: dict[str, Any] = {
        "monitores": 2 if config.get("monitores") == 2 else 1,
        "etapas": etapas,
        # Sem lista própria de atalhos, cada etapa vira um atalho.
        "atalhos": _lista_publica(config["atalhos"]) if "atalhos" in config else etapas,
    }
    titulo = config.get("titulo_painel")
    if isinstance(titulo, str) and titulo.strip():
        resposta["titulo"] = titulo.strip()[:LIMITE_NOME]
    return resposta
