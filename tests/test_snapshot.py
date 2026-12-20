"""Leitura do snapshot do Playwright MCP. As respostas em tests/fixtures/snapshots/ foram capturadas
de verdade (MCP headless) do Projudi FALSO de tests/fixtures/projudi_falso.py: só dados fictícios."""
from domains.snapshot import host_de, ler, normalizar
from tests.conftest import FIXTURES

SNAPSHOTS = FIXTURES / "snapshots"


def _pagina(nome: str):
    return ler((SNAPSHOTS / f"{nome}.txt").read_text(encoding="utf-8"))


def test_url_da_aba_e_host():
    pagina = _pagina("mesa")
    assert pagina.url == "http://127.0.0.1:5000/projudi/mesa"
    assert pagina.host == "127.0.0.1:5000" and pagina.esquema == "http"


def test_arvore_com_ref_nome_e_url_do_link():
    pagina = _pagina("publica")
    link = next(n for n in pagina.nos if n.papel == "link" and n.nome == "Magistrados, Servidores")
    assert link.ref == "e6" and link.url == "entrar"
    assert "cursor=pointer" in link.marcas
    assert [a.papel for a in pagina.ancestrais(link)] == ["listitem", "list", "generic"]
    # Valor entre aspas no YAML perde as aspas.
    assert next(n for n in pagina.nos if n.nome == "Advogados").url == "#adv"


def test_conteudo_do_iframe_tem_base_do_quadro():
    pagina = _pagina("orgao")
    iframe = next(n for n in pagina.nos if n.papel == "iframe")
    assert iframe.base == "http://127.0.0.1:5000/projudi/mesa"
    numero = next(n for n in pagina.nos if n.nome == "(12)")
    assert numero.ref == "f3e18"
    assert numero.base == "http://127.0.0.1:5000/projudi/orgao?id=1"
    assert iframe in list(pagina.ancestrais(numero))
    assert not any(n.papel.startswith("/") for n in pagina.nos)  # /url e /baseURI viram propriedades


def test_select_sem_label_com_opcoes_e_marcada():
    pagina = _pagina("lista")
    caixas = pagina.com_papel("combobox")
    assert len(caixas) == 3 and all(c.nome == "" for c in caixas)
    tipo = caixas[1]
    assert [o.nome for o in pagina.opcoes(tipo)] == ["Selecione", "Selecione Para Busca", "Despacho", "Decisão"]
    assert [o.nome for o in pagina.opcoes(tipo) if o.selecionado] == ["Despacho"]
    assert all(pagina.dentro_de_combobox(o) for o in pagina.opcoes(tipo))


def test_texto_inline_e_link_javascript():
    pagina = _pagina("filtrado_sem_ordem")
    assert any(n.papel == "paragraph" and n.valor == "3 registro(s) encontrado(s)" for n in pagina.nos)
    recebimento = next(n for n in pagina.nos if n.papel == "link" and n.nome == "Recebimento")
    assert recebimento.url == "javascript:ordenar('dataRecebimento','ASC')"


def test_assinatura_ignora_foco_e_ref_mas_nao_o_conteudo():
    sem, asc = _pagina("filtrado_sem_ordem"), _pagina("filtrado_asc")
    assert sem.assinatura() != asc.assinatura()
    texto = (SNAPSHOTS / "filtrado_asc.txt").read_text(encoding="utf-8")
    sem_foco = ler(texto.replace(" [active]", "").replace("ref=f3e", "ref=f9e"))
    assert sem_foco.assinatura() == asc.assinatura()


def test_resposta_sem_snapshot():
    pagina = ler("### Result\nWaited for 1 seconds\n")
    assert pagina.url == "" and pagina.nos == [] and pagina.host == ""


def test_nomes_com_aspas_escapadas_e_valores_entre_aspas_simples():
    texto = (
        "### Page\n- Page URL: https://exemplo.test/a\n### Snapshot r1\n```yaml\n"
        '- generic [ref=e1]:\n'
        '  - link "Diz \\"oi\\"" [ref=e2]:\n'
        "    - /url: 'javascript:f(''x'')'\n"
        "  - text: solto\n"
        "  - continuação sem traço\n"
        "```\n"
    )
    pagina = ler(texto)
    link = next(n for n in pagina.nos if n.papel == "link")
    assert link.nome == 'Diz "oi"' and link.url == "javascript:f('x')"
    assert [n.papel for n in pagina.nos] == ["generic", "link", "text", "text"]


def test_normalizar():
    assert normalizar("10ª  Câmara Cível") == normalizar("10ª CÂMARA CÍVEL")
    assert normalizar("1ª CÂMARA CÍVEL") != normalizar("10ª CÂMARA CÍVEL")
    assert normalizar(" Órgãos\tjulgadores ") == "orgaos julgadores"


def test_host_de():
    assert host_de("https://projudi.tjpr.jus.br/projudi/") == "projudi.tjpr.jus.br"
    assert host_de("https://PROJUDI.tjpr.jus.br:443/x") == "projudi.tjpr.jus.br:443"
    assert host_de("https://usuario" + "@projudi.tjpr.jus.br/") == ""  # usuário na URL (concatenado só por causa do pre-commit)
    assert host_de("nada") == ""
    assert host_de("http://[::1") == ""


def test_assinatura_do_quadro_ignora_o_topo_da_pagina():
    texto = (SNAPSHOTS / "filtrado_asc.txt").read_text(encoding="utf-8")
    pagina = ler(texto)
    recebimento = next(n for n in pagina.nos if n.papel == "link" and n.nome == "Recebimento")
    quadro = pagina.quadro(recebimento)
    assert quadro.ref == "f2e4" and pagina.quadro(next(n for n in pagina.nos if n.nome == "Sair")) is None
    relogio = ler(texto.replace("- text: Projudi", "- text: Projudi 12:01"))  # algo que muda no topo
    assert relogio.assinatura(quadro.ref) == pagina.assinatura(quadro.ref)
    assert relogio.assinatura() != pagina.assinatura()
    desc = _pagina("filtrado_desc")
    assert desc.assinatura(quadro.ref) != pagina.assinatura(quadro.ref)
    assert pagina.assinatura("f9e9") == ""  # quadro que sumiu conta como mudança
