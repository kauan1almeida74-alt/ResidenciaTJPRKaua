"""Ponta a ponta com o Playwright MCP de verdade, em Chrome headless e isolado, contra o Projudi FALSO.

Pulado por padrão (a CI não tem navegador nem rede). Para rodar:
    $env:PAINEL_TESTE_NAVEGADOR="1"; .venv\\Scripts\\python.exe -m pytest tests/test_projudi_navegador.py

Nunca usa a extensão nem o Chrome do usuário: `navegador_de_teste=True` troca `--extension` por
`--headless --isolated`. O alvo de teste (http em 127.0.0.1) só existe aqui, no código do teste.
"""
import os
from pathlib import Path

import pytest

from domains import mcp
from domains.projudi import (
    FALHAS_ESPECIFICAS,
    PEDIU_LOGIN,
    SEM_PACOTE,
    Alvo,
    Cancelamento,
    ConfigProjudi,
    ExecutorProjudi,
    Limites,
)
from tests.fixtures.projudi_falso import ProjudiFalso

pytestmark = pytest.mark.skipif(
    os.environ.get("PAINEL_TESTE_NAVEGADOR") != "1", reason="teste com navegador: ligue com PAINEL_TESTE_NAVEGADOR=1"
)

LOCALIZAR_NODE = mcp.localizar_node  # a função real (o conftest troca a do módulo durante os testes)
LIMITES = Limites(passo_s=20, entrar_s=30, login_parado_s=4, mudanca_s=3, intervalo_s=0.5, chamada_s=30, inicio_s=90,
                  conexao_s=90, aba_s=60, teto_s=180)


def _rodar(falso: ProjudiFalso, localizador: str = "SERVIDOR FICTICIO A", orgao: str = "10ª CÂMARA CÍVEL"):
    executor = ExecutorProjudi(
        alvo=Alvo("http", falso.host, falso.host_login), navegador_de_teste=True, localizar=LOCALIZAR_NODE, limites=LIMITES
    )
    assert executor.disponivel(), "Node e npx não encontrados"
    return executor(ConfigProjudi(falso.url_inicial, orgao, localizador), Cancelamento())


def test_fluxo_completo_filtra_e_deixa_recebimento_decrescente():
    with ProjudiFalso() as falso:
        resultado = _rodar(falso)
    assert (resultado.estado, resultado.mensagem, resultado.conectou) == ("concluida", "", True)
    assert falso.entrou
    # 1 filtro + 2 cliques em Recebimento (sem ordem -> ASC -> DESC).
    assert [f["ordem"] for f in falso.filtros] == ["", "ASC", "DESC"]
    assert all(f["tipo"] == "-1" and f["loc"] == "1" and f["quadro"] == "despacho" for f in falso.filtros)


def test_terceiro_clique_quando_a_ordem_comeca_crescente():
    with ProjudiFalso() as falso:
        falso.ordem_inicial = "ASC"
        resultado = _rodar(falso)
    assert resultado.estado == "concluida"
    assert [f["ordem"] for f in falso.filtros] == ["ASC", "DESC", "ASC", "DESC"]


def test_login_que_nao_passa_sozinho_para_com_pediu_login():
    with ProjudiFalso() as falso:
        falso.pede_login = True
        resultado = _rodar(falso)
    assert (resultado.estado, resultado.mensagem, resultado.conectou) == ("falhou", PEDIU_LOGIN, True)
    assert falso.filtros == []


def test_quadro_sem_numero_falha_no_passo_3():
    with ProjudiFalso() as falso:
        falso.despacho_vazio = True
        resultado = _rodar(falso)
    assert (resultado.estado, resultado.mensagem) == ("falhou", FALHAS_ESPECIFICAS["despacho"])
    assert falso.filtros == []


def test_localizador_inexistente_falha_no_passo_4():
    with ProjudiFalso() as falso:
        resultado = _rodar(falso, localizador="SERVIDOR QUE NAO EXISTE")
    assert (resultado.estado, resultado.mensagem) == ("falhou", FALHAS_ESPECIFICAS["localizador"])
    assert falso.filtros == []


def test_quadros_com_titulo_em_celula_comum():
    with ProjudiFalso() as falso:
        falso.titulos_texto = True
        resultado = _rodar(falso)
    assert resultado.estado == "concluida"
    assert {f["quadro"] for f in falso.filtros} == {"despacho"}


def test_quadro_vazio_com_titulos_em_celula_comum_nao_clica_no_vizinho():
    with ProjudiFalso() as falso:
        falso.titulos_texto = True
        falso.despacho_vazio = True
        resultado = _rodar(falso)
    assert (resultado.estado, resultado.mensagem) == ("falhou", FALHAS_ESPECIFICAS["despacho"])
    assert falso.filtros == []


def test_pacote_fora_do_cache_com_offline_nao_baixa_e_falha_sem_conectar(monkeypatch):
    # Versão que não está no cache: com --offline o npx sai na hora, sem baixar nada.
    cache = Path(os.environ.get("LOCALAPPDATA", "")) / "npm-cache" / "_npx"
    antes = set(cache.iterdir()) if cache.is_dir() else set()
    monkeypatch.setattr(mcp, "PACOTE", "@playwright/mcp@0.0.1")
    try:
        with ProjudiFalso() as falso:
            resultado = _rodar(falso)
    finally:
        for nova in (set(cache.iterdir()) if cache.is_dir() else set()) - antes:
            assert not any(nova.iterdir()), "o npx baixou algo"
            nova.rmdir()  # o npx cria uma pasta vazia mesmo sem baixar
    assert (resultado.estado, resultado.mensagem, resultado.conectou) == ("falhou", SEM_PACOTE, False)
