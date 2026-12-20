"""Automação do Projudi sem navegador: leitura das telas e passos com um MCP FALSO.

O MCP falso devolve respostas reais capturadas do Projudi FALSO (tests/fixtures/snapshots/, só
dados fictícios) e muda de tela conforme os cliques. Nada abre navegador nem acessa rede.
"""
from pathlib import Path

import pytest

from domains import mcp, projudi
from domains.projudi import (
    ABA_INCERTA,
    CONEXAO_CAIU,
    FALHAS_ESPECIFICAS,
    PEDIU_LOGIN,
    SAIU,
    SELECAO_DEPOIS,
    SEM_CONEXAO,
    SEM_PACOTE,
    TETO,
    Alvo,
    Cancelada,
    Cancelamento,
    ConfigProjudi,
    ExecutorProjudi,
    Falha,
    Limites,
    Passos,
    config_projudi,
    link_do_orgao,
    links_entrar,
    numero_do_despacho,
    ordem_proposta,
    select_com,
)
from domains.snapshot import ler
from tests.conftest import FIXTURES

SNAPSHOTS = FIXTURES / "snapshots"
ALVO = Alvo("http", "127.0.0.1:5000", "localhost:5000")
CFG = ConfigProjudi("http://127.0.0.1:5000/projudi/", "10ª CÂMARA CÍVEL", "SERVIDOR FICTICIO A")
LIMITES = Limites(passo_s=10, entrar_s=20, login_parado_s=5, mudanca_s=3, intervalo_s=1, chamada_s=5, inicio_s=5,
                  conexao_s=5, aba_s=5, teto_s=400)
FERRAMENTAS_USADAS = {"browser_tabs", "browser_snapshot", "browser_click", "browser_select_option"}


def _cancelamento(cancelado: bool = False) -> Cancelamento:
    cancelamento = Cancelamento()
    if cancelado:
        cancelamento.cancelar()
    return cancelamento


def _texto(nome: str) -> str:
    return (SNAPSHOTS / f"{nome}.txt").read_text(encoding="utf-8")


def _pagina(nome: str):
    return ler(_texto(nome))


class Relogio:
    def __init__(self):
        self.agora = 0.0

    def __call__(self) -> float:
        return self.agora

    def dormir(self, segundos: float) -> None:
        self.agora += segundos


class SiteGravado:
    """MCP falso: telas gravadas do Projudi falso, trocadas pelos cliques e escolhas."""

    FILTRADO = {"": "filtrado_sem_ordem", "ASC": "filtrado_asc", "DESC": "filtrado_desc"}
    PROXIMA = {"": "ASC", "ASC": "DESC", "DESC": "ASC"}

    def __init__(self, inicio: str = "publica", atraso: int = 0, pede_login: bool = False, ordem_inicial: str = "",
                 recebimento: str = "normal", url_trocada: str | None = None, perde_selecao: bool = False,
                 filtro_perde: bool = False):
        self.inicio = inicio
        self.tela: str | None = None
        self.atraso = atraso  # leituras que ainda mostram a tela antiga depois de um clique
        self._pendente: tuple[int, str] | None = None
        self.pede_login = pede_login
        self.ordem_inicial = ordem_inicial
        self.ordem = ""
        self.recebimento = recebimento  # normal, ignora (não recarrega) ou nunca_desc
        self.url_trocada = url_trocada
        self.chamadas: list[tuple[str, dict]] = []
        self.cliques: list[str] = []
        self.falhar_em: str | None = None  # ferramenta (ou "browser_tabs:list"/":new") que dá ErroMcp
        self.erro_em: str | None = None  # idem, mas a ferramenta responde com erro (isError)
        self.perde_selecao = perde_selecao  # a tela recarrega e perde as escolhas uma vez, antes do Filtrar
        self.filtro_perde = filtro_perde  # depois do filtro, os selects voltam sem a escolha
        self._leituras_localizador = 0
        self._variante = 0

    def __call__(self, nome: str, argumentos: dict, limite_s: float) -> str:
        assert 0 < limite_s <= 180
        self.chamadas.append((nome, dict(argumentos)))
        chave = f"{nome}:{argumentos['action']}" if nome == "browser_tabs" else nome
        if self.falhar_em in (nome, chave):
            raise mcp.ErroMcp("caiu")
        if self.erro_em in (nome, chave):
            raise mcp.ErroFerramenta("erro")
        if chave == "browser_tabs:list":
            return "### Result\n- 0: (current) [](about:blank)"
        if chave == "browser_tabs:new":
            assert self.tela is None  # uma aba nova só
            self.tela = self.inicio
            return "### Result\n- 1: (current) aba"
        if nome == "browser_snapshot":
            return self._ler()
        if nome == "browser_click":
            self._clicar(argumentos["target"])
            return "### Ran Playwright code"
        if nome == "browser_select_option":
            self._escolher(argumentos["target"], argumentos["values"])
            return "### Ran Playwright code"
        raise AssertionError(f"ferramenta inesperada: {nome}")

    def _texto_atual(self) -> str:
        texto = _texto(self.tela)
        if self.filtro_perde and self.tela.startswith("filtrado"):
            texto = texto.replace('option "SERVIDOR FICTICIO A" [selected]', 'option "SERVIDOR FICTICIO A"')
        if self._variante:
            texto = texto.replace("3 registro(s)", f"{3 + self._variante} registro(s)")
        if self.url_trocada:
            texto = texto.replace("http://127.0.0.1:5000/projudi/mesa", self.url_trocada)
        return texto

    def _ler(self) -> str:
        if self.perde_selecao and self.tela == "lista_localizador":
            self._leituras_localizador += 1
            if self._leituras_localizador == 2:  # já conferida no passo 4; recarrega antes do Filtrar
                self.tela, self.perde_selecao = "lista", False
        if self._pendente is not None:
            faltam, destino = self._pendente
            if faltam <= 0:
                self.tela, self._pendente = destino, None
            else:
                self._pendente = (faltam - 1, destino)
        return self._texto_atual()

    def _ir(self, destino: str) -> None:
        if self.atraso:
            self._pendente = (self.atraso, destino)
        else:
            self.tela = destino

    def _no(self, ref: str):
        pagina = ler(self._texto_atual())
        return next(n for n in pagina.nos if n.ref == ref)

    def _clicar(self, ref: str) -> None:
        nome = self._no(ref).nome
        self.cliques.append(nome)
        if nome == "Magistrados, Servidores":
            self._ir("login_unico" if self.pede_login else "mesa")
        elif nome == "10ª Câmara Cível":
            self._ir("orgao")
        elif nome == "(12)":
            self._ir("lista")
        elif nome == "Filtrar":
            self.ordem = self.ordem_inicial
            self._ir(self.FILTRADO[self.ordem])
        elif nome == "Recebimento":
            if self.recebimento == "ignora":
                return
            if self.recebimento == "nunca_desc":
                self._variante += 1
                self._ir("filtrado_asc")  # recarrega, mas o link continua propondo DESC
                return
            self.ordem = self.PROXIMA[self.ordem]
            self._ir(self.FILTRADO[self.ordem])
        else:
            raise AssertionError("clique inesperado")

    def _escolher(self, ref: str, valores: list[str]) -> None:
        assert self._no(ref).papel == "combobox"
        if self.tela == "lista" and valores == ["Selecione Para Busca"]:
            self._ir("lista_tipo")
        elif self.tela == "lista_tipo" and valores == ["SERVIDOR FICTICIO A"]:
            self._ir("lista_localizador")
        else:
            raise AssertionError("escolha inesperada")


def _passos(site: SiteGravado, cfg: ConfigProjudi = CFG, cancelada=lambda: False) -> tuple[Passos, Relogio]:
    relogio = Relogio()
    return Passos(site, cfg, ALVO, cancelada, LIMITES, relogio, relogio.dormir), relogio


# --- leitura das telas (funções puras) ---


def test_links_entrar_reconhece_card_link_button_e_ignora_advogados():
    cabeca = "### Page\n- Page URL: http://127.0.0.1:5000/projudi/\n### Snapshot r1\n```yaml\n"
    card_link = (
        cabeca
        + '- link "Magistrados, Servidores, Estagiários e demais usuários que possuem conta do TJPR (single sign-on). Use o mesmo login e senha da intranet do TJPR." [ref=e1]\n'
        + '- link "Advogados, Partes, e demais usuários." [ref=e2]\n'
        + "```\n"
    )
    assert [n.ref for n in links_entrar(ler(card_link))] == ["e1"]

    botao = cabeca + '- button "Magistrados, Servidores," [ref=e3]\n' + '- button "Advogados, Partes," [ref=e4]\n```\n'
    assert [n.ref for n in links_entrar(ler(botao))] == ["e3"]

    heading_em_link = (
        cabeca
        + "- link [ref=e5]:\n"
        + '  - heading "Magistrados, Servidores," [ref=e6]\n'
        + "  - paragraph: Estagiários e demais usuários.\n"
        + "```\n"
    )
    assert [n.ref for n in links_entrar(ler(heading_em_link))] == ["e5"]

    texto_em_button = (
        cabeca
        + "- button [ref=e7]:\n"
        + "  - generic [ref=e8]: Magistrados, Servidores,\n"
        + "```\n"
    )
    assert [n.ref for n in links_entrar(ler(texto_em_button))] == ["e7"]

    card_generico = (
        cabeca
        + "- generic [ref=e9] [cursor=pointer]:\n"
        + '  - heading "Magistrados, Servidores," [ref=e10]\n'
        + "```\n"
    )
    assert [n.ref for n in links_entrar(ler(card_generico))] == ["e9"]

    card_aninhado = (
        cabeca
        + "- generic [ref=e13] [cursor=pointer]:\n"
        + '  - heading "Magistrados, Servidores," [ref=e14] [cursor=pointer]:\n'
        + '    - strong "Magistrados, Servidores," [ref=e15] [cursor=pointer]\n'
        + "```\n"
    )
    assert [n.ref for n in links_entrar(ler(card_aninhado))] == ["e13"]

    so_advogados = (
        cabeca
        + '- link "Advogados, Partes," [ref=e11]\n'
        + '- heading "Advogados, Partes, Estagiários" [ref=e12]\n'
        + "```\n"
    )
    assert links_entrar(ler(so_advogados)) == []


def test_olhar_loga_apenas_codigo_seguro_em_erro_ferramenta(caplog):
    def chamar(nome, argumentos, limite_s):
        raise mcp.ErroFerramenta("a ferramenta respondeu com erro", codigo="alvo_fechado")

    relogio = Relogio()
    passos = Passos(chamar, CFG, ALVO, lambda: False, LIMITES, relogio, relogio.dormir)
    pagina = passos._olhar()
    assert pagina.url == "" and pagina.nos == []
    assert "alvo_fechado" in caplog.text and "http" not in caplog.text


def test_link_do_orgao_com_contador_e_ambiguidade():
    cabeca = "### Page\n- Page URL: https://projudi.tjpr.jus.br/projudi/\n### Snapshot r1\n```yaml\n"
    unico = cabeca + '- link "10ª CÂMARA CÍVEL (39)" [ref=e1]\n- link "11ª CÂMARA CÍVEL (5)" [ref=e2]\n```\n'
    assert link_do_orgao(ler(unico), "10ª CÂMARA CÍVEL").ref == "e1"

    nao_numerico = cabeca + '- link "10ª CÂMARA CÍVEL (abc)" [ref=e1]\n```\n'
    assert link_do_orgao(ler(nao_numerico), "10ª CÂMARA CÍVEL") is None

    desambiguado = (
        cabeca
        + '- link "10ª CÂMARA CÍVEL (1)" [ref=e1]\n'
        + '- columnheader "ÓRGÃOS JULGADORES RECURSAIS" [ref=e2]\n'
        + '- link "10ª CÂMARA CÍVEL (39)" [ref=e3]\n'
        + "```\n"
    )
    assert link_do_orgao(ler(desambiguado), "10ª CÂMARA CÍVEL").ref == "e3"

    ambiguo = (
        cabeca
        + '- columnheader "ÓRGÃOS JULGADORES RECURSAIS" [ref=e1]\n'
        + '- link "10ª CÂMARA CÍVEL (39)" [ref=e2]\n'
        + '- link "10ª CÂMARA CÍVEL (40)" [ref=e3]\n'
        + "```\n"
    )
    assert link_do_orgao(ler(ambiguo), "10ª CÂMARA CÍVEL") == "ambiguo"


def test_numero_do_despacho_estrutura_real_em_celula():
    texto = (
        "### Page\n- Page URL: https://projudi.tjpr.jus.br/projudi/\n### Snapshot r1\n```yaml\n"
        "- rowgroup [ref=e99]:\n"
        "  - row [ref=e101]:\n"
        "    - cell [ref=e102]:\n"
        "      - generic [ref=e103]:\n"
        "        - text: Despacho Inicial (\n"
        '        - link "014" [ref=e105] [cursor=pointer]\n'
        '        - text: ") ("\n'
        '        - link "000" [ref=e107] [cursor=pointer]\n'
        '        - text: ")"\n'
        '        - link "ASSESSORIA (000)" [ref=e109]\n'
        "    - cell [ref=e110]:\n"
        '      - link "999" [ref=e111]\n'
        "```\n"
    )
    achado = numero_do_despacho(ler(texto))
    assert achado.ref == "e105" and achado.nome == "014"

    celula_vazia = (
        "### Page\n- Page URL: https://projudi.tjpr.jus.br/projudi/\n### Snapshot r1\n```yaml\n"
        "- rowgroup [ref=e99]:\n"
        "  - row [ref=e101]:\n"
        "    - cell [ref=e102]:\n"
        "      - generic [ref=e103]:\n"
        "        - text: Despacho Inicial (\n"
        '        - text: "0"\n'
        '        - text: ")"\n'
        "    - cell [ref=e110]:\n"
        '      - text: Decisão (\n'
        '      - link "999" [ref=e111]\n'
        '      - text: ")"\n'
        "```\n"
    )
    assert numero_do_despacho(ler(celula_vazia)) is None


def test_quadro_projudi2_permitido_e_terceiro_bloqueado():
    from domains.snapshot import No

    chamadas = []

    def chamar(nome, argumentos, limite_s):
        chamadas.append((nome, dict(argumentos)))
        return "ok"

    passos = Passos(chamar, CFG, projudi.ALVO_REAL)
    no_projudi2 = No(0, 0, "link", "014", ref="f2e10", base="https://projudi2.tjpr.jus.br/projudi/usuario/x.do")
    no_terceiro = No(1, 0, "link", "014", ref="f2e11", base="https://evil.example/projudi/")
    passos._clicar(no_projudi2)
    assert chamadas == [("browser_click", {"target": "f2e10"})]
    with pytest.raises(Falha):
        passos._clicar(no_terceiro)
    assert passos._host_quadro_ok("https://projudi.tjpr.jus.br/projudi/") is True
    assert passos._host_quadro_ok("https://projudi2.tjpr.jus.br/projudi/") is True
    for invalido in (
        "http://projudi2.tjpr.jus.br/projudi/",
        "https://x.projudi2.tjpr.jus.br/projudi/",
        "https://projudi3.tjpr.jus.br/projudi/",
        "https://projudi2.tjpr.jus.br.evil.example/",
        "https://projudi2.tjpr.jus.br:8443/projudi/",
        "https://evil.example/",
    ):
        assert passos._host_quadro_ok(invalido) is False
    # _no_projudi aceita projudi.tjpr.jus.br e projudi2.tjpr.jus.br em https; rejeita http e terceiros.
    assert passos._no_projudi(ler("### Page\n- Page URL: https://projudi.tjpr.jus.br/projudi/\n### Snapshot r1\n```yaml\n```\n")) is True
    assert passos._no_projudi(ler("### Page\n- Page URL: https://projudi2.tjpr.jus.br/projudi/\n### Snapshot r1\n```yaml\n```\n")) is True
    assert passos._no_projudi(ler("### Page\n- Page URL: http://projudi2.tjpr.jus.br/projudi/\n### Snapshot r1\n```yaml\n```\n")) is False
    assert passos._no_projudi(ler("### Page\n- Page URL: https://evil.example/projudi/\n### Snapshot r1\n```yaml\n```\n")) is False

    # _escolher também valida _host_quadro_ok (permite projudi2 e bloqueia terceiro).
    def snap_select(base: str) -> str:
        return (
            "### Page\n- Page URL: https://projudi.tjpr.jus.br/projudi/\n### Snapshot r1\n```yaml\n"
            "- iframe [ref=f1e1]:\n"
            f"  - /baseURI: {base}\n"
            '  - cell "Tipo de Conclusão:" [ref=f2e1]\n'
            "  - cell [ref=f2e2]:\n"
            "    - combobox [ref=f2e3]:\n"
            '      - option "Selecione Para Busca"\n'
            "```\n"
        )

    chamadas_select = []

    def chamar_select(nome, argumentos, limite_s):
        chamadas_select.append((nome, dict(argumentos)))
        if nome == "browser_snapshot":
            return snap_select(base_atual).replace('option "Selecione Para Busca"', 'option "Selecione Para Busca" [selected]') if len(chamadas_select) > 1 else snap_select(base_atual)
        return "ok"

    base_atual = "https://projudi2.tjpr.jus.br/projudi/lista.do"
    Passos(chamar_select, CFG, projudi.ALVO_REAL)._escolher("Selecione Para Busca", "tipo de conclusao", "tipo")
    assert ("browser_select_option", {"target": "f2e3", "values": ["Selecione Para Busca"]}) in chamadas_select

    chamadas_select.clear()
    base_atual = "https://evil.example/projudi/lista.do"
    with pytest.raises(Falha):
        Passos(chamar_select, CFG, projudi.ALVO_REAL)._escolher("Selecione Para Busca", "tipo de conclusao", "tipo")
    assert not any(n == "browser_select_option" for n, _ in chamadas_select)


def test_link_do_orgao_sem_caixa_acento_e_espacos():
    pagina = _pagina("mesa")
    assert link_do_orgao(pagina, "10ª CÂMARA CÍVEL").ref == "f3e16"
    assert link_do_orgao(pagina, "1ª câmara cível").ref == "f3e13"
    assert link_do_orgao(pagina, "99ª CÂMARA CÍVEL") is None
    assert link_do_orgao(pagina, "CÂMARA") is None  # nada de pedaço de nome


def test_link_do_orgao_repetido_usa_so_os_recursais_ou_falha():
    texto = _texto("mesa").replace('link "Vara Fictícia"', 'link "10ª Câmara Cível"')
    assert link_do_orgao(ler(texto), "10ª CÂMARA CÍVEL").ref == "f3e16"  # o de antes do título fica de fora
    texto = texto.replace('link "11ª CÂMARA CÍVEL"', 'link "10ª CÂMARA CÍVEL"')
    assert link_do_orgao(ler(texto), "10ª CÂMARA CÍVEL") == "ambiguo"


def test_numero_do_despacho_e_o_primeiro_do_quadro():
    numero = numero_do_despacho(_pagina("orgao"))
    assert numero.nome == "(12)" and numero.ref == "f3e18"


def test_quadro_sem_numero_nao_pega_numero_de_outro_quadro():
    texto = _texto("orgao").replace('link "(12)"', 'link "abrir"').replace('link "(3)"', 'link "ver"')
    assert numero_do_despacho(ler(texto)) is None


def test_numero_sem_parenteses_tambem_vale_e_texto_longo_nao():
    texto = _texto("orgao").replace('link "(12)"', 'link "12"')
    assert numero_do_despacho(ler(texto)).nome == "12"
    texto = _texto("orgao").replace('link "(12)"', 'link "(1234567)"').replace('link "(3)"', 'link "(x)"')
    assert numero_do_despacho(ler(texto)) is None


def test_titulos_em_celula_comum_numero_do_proprio_quadro():
    numero = numero_do_despacho(_pagina("orgao_titulos_texto"))
    assert numero.nome == "(12)" and numero.ref == "f3e10"


def test_titulos_em_celula_comum_e_quadro_vazio_nao_pega_o_vizinho():
    # Tudo numa tabela só; o "(7)" depois do título "Conclusos" (célula comum) é de outro quadro.
    assert numero_do_despacho(_pagina("orgao_titulos_texto_vazio")) is None


def test_primeira_linha_vazia_ainda_acha_o_numero_do_quadro():
    texto = _texto("orgao_titulos_texto").replace('link "(12)"', 'link "ver"')  # primeira linha sem número
    numero = numero_do_despacho(ler(texto))
    assert numero.nome == "(3)"  # "Urgente (3)" ainda é do quadro Despacho Inicial


def test_titulo_em_bloco_sem_tabela():
    texto = (
        "### Page\n- Page URL: http://127.0.0.1:5000/x\n### Snapshot r1\n```yaml\n"
        "- generic [ref=e1]:\n"
        "  - generic [ref=e2]: Despacho Inicial\n"
        "  - generic [ref=e3]:\n"
        "    - text: Normal\n"
        "    - text: \"-\"\n"
        "  - generic [ref=e4]: Conclusos\n"
        "  - generic [ref=e5]:\n"
        "    - text: Normal\n"
        "    - link \"(7)\" [ref=e6]\n"
        "```\n"
    )
    assert numero_do_despacho(ler(texto)) is None
    cheio = texto.replace('    - text: \"-\"\n', '    - link \"(12)\" [ref=e9]\n')
    assert numero_do_despacho(ler(cheio)).ref == "e9"


def test_dois_quadros_despacho_inicial_e_ambiguo():
    texto = _texto("orgao").replace('columnheader "Conclusos"', 'columnheader "Despacho Inicial"')
    assert numero_do_despacho(ler(texto)) == "ambiguo"


def test_selects_sem_label_pelo_rotulo_vizinho_e_pela_opcao():
    pagina = _pagina("lista")
    caixa, opcao = select_com(pagina, "Selecione Para Busca", "tipo de conclusao")
    assert caixa.ref == "f3e12" and opcao.nome == "Selecione Para Busca"  # o select de "Assunto" fica de fora
    caixa, opcao = select_com(pagina, "servidor ficticio a", "localizador")
    assert caixa.ref == "f3e16" and opcao.nome == "SERVIDOR FICTICIO A"  # exato: não pega o "AB"
    assert select_com(pagina, "SERVIDOR FICTICIO", "localizador") is None
    assert select_com(pagina, "Selecione Para Busca", "localizador") is None


def test_select_sem_rotulo_por_perto_nao_e_escolhido():
    texto = _texto("lista").replace('cell "Tipo de Conclusão:"', 'cell "Outra coisa:"')
    assert select_com(ler(texto), "Selecione Para Busca", "tipo de conclusao") is None


def test_select_ambiguo_falha():
    texto = _texto("lista").replace('cell "Assunto:"', 'cell "Tipo de Conclusão:"')
    assert select_com(ler(texto), "Selecione Para Busca", "tipo de conclusao") == "ambiguo"
    texto = _texto("lista").replace('option "SERVIDOR FICTICIO B"', 'option "SERVIDOR FICTICIO A"')
    assert select_com(ler(texto), "SERVIDOR FICTICIO A", "localizador") == "ambiguo"


@pytest.mark.parametrize(
    "href, esperado",
    [
        ("javascript:ordenar('dataRecebimento','ASC')", "ASC"),
        ("javascript:ordenar('dataRecebimento','DESC');", "DESC"),
        ("javascript:ordenar('x','asc')", "ASC"),
        ("javascript:ordenar('ASC','x')", None),
        ("", None),
        ("#", None),
        (
            "javascript:document.forms['conclusaoTurmaJuizBuscaForm']['conclusaoPageNumber'].value='1';"
            "document.forms['conclusaoTurmaJuizBuscaForm']['conclusaoSortColumn'].value='ct.dataEnvio';"
            "document.forms['conclusaoTurmaJuizBuscaForm']['conclusaoSortOrder'].value='ASC';"
            "document.forms['conclusaoTurmaJuizBuscaForm'].submit();",
            "ASC",
        ),
        (
            "javascript:document.forms['conclusaoTurmaJuizBuscaForm']['conclusaoPageNumber'].value='1';"
            "document.forms['conclusaoTurmaJuizBuscaForm']['conclusaoSortColumn'].value='ct.dataEnvio';"
            "document.forms['conclusaoTurmaJuizBuscaForm']['conclusaoSortOrder'].value='DESC';"
            "document.forms['conclusaoTurmaJuizBuscaForm'].submit();",
            "DESC",
        ),
        ("https://exemplo.test/?x=conclusaoSortOrder].value='ASC'", None),
        ("javascript:document.forms['f']['outroCampo'].value='ASC';document.forms['f'].submit();", None),
        ("javascript:document.forms['f']['conclusaoSortOrder'].value='ASC';", None),
        ("javascript:document.forms['f']['conclusaoSortOrder'].value='INVALIDO';document.forms['f'].submit();", None),
    ],
)
def test_ordem_proposta(href, esperado):
    assert ordem_proposta(href) == esperado


# --- configuração ---


def _config(**etapa) -> dict:
    base = {"id": "projudi", "nome": "Projudi", "url": "https://projudi.tjpr.jus.br/projudi/",
            "orgao_julgador": "10ª CÂMARA CÍVEL", "localizador": "SERVIDOR FICTICIO A", "tela": "principal"}
    base.update(etapa)
    return {"etapas": [{"id": "outra", "nome": "x"}, base]}


def test_config_projudi_valida():
    cfg = config_projudi(_config(), "Perfil Ficticio 1")
    assert cfg == ConfigProjudi("https://projudi.tjpr.jus.br/projudi/", "10ª CÂMARA CÍVEL", "SERVIDOR FICTICIO A", "principal", "Perfil Ficticio 1")
    assert cfg.chave_extensao is None
    assert cfg.navegador == "chrome"


def test_config_projudi_edge_e_executor_repassa_msedge():
    config = _config()
    config["navegador"] = "edge"
    cfg = config_projudi(config, "Default")
    assert cfg.navegador == "edge"
    cliente = ClienteFalso(SiteGravado())
    resultado = _executor(cliente)(cfg, _cancelamento())
    assert (resultado.estado, resultado.conectou) == ("concluida", True)
    argumentos, _ambiente, _pasta = cliente.criado_com
    assert argumentos[argumentos.index("--browser") + 1] == "msedge"


@pytest.mark.parametrize(
    "campo, valor",
    [("url", "http://projudi.tjpr.jus.br/projudi/"), ("url", "https://projudi.tjpr.jus.br.exemplo.test/"),
     ("url", "https://usuario" + "@projudi.tjpr.jus.br/"), ("url", "https://projudi.tjpr.jus.br:8443/"),
     ("url", "https://outro.tjpr.jus.br/"), ("url", "COLE_O_LINK_AQUI"), ("url", None),
     ("orgao_julgador", ""), ("orgao_julgador", None), ("orgao_julgador", 10), ("localizador", "   "),
     ("localizador", "x" * 121), ("localizador", "A\nB"), ("orgao_julgador", "A\tB")],
)
def test_config_projudi_incompleta_ou_fora_do_projudi_da_none(campo, valor):
    assert config_projudi(_config(**{campo: valor}), "Default") is None


def test_config_sem_etapa_projudi():
    assert config_projudi({"etapas": [{"id": "outra"}]}, "Default") is None
    assert config_projudi({}, "Default") is None


@pytest.mark.parametrize("valor, esperado", [("abcDEF123_-+/=.x", "abcDEF123_-+/=.x"), ("curta", None), ("com espaco 123", None), (123, None), ("a" * 201, None)])
def test_chave_extensao_validada(valor, esperado):
    config = _config()
    config["chave_extensao"] = valor
    assert config_projudi(config, "Default").chave_extensao == esperado


def test_chave_extensao_fora_do_repr():
    cfg = ConfigProjudi("https://projudi.tjpr.jus.br/", "o", "l", chave_extensao="ChaveFicticia123")
    assert "ChaveFicticia123" not in repr(cfg)


# --- passos com o MCP falso ---


def test_fluxo_completo():
    site = SiteGravado()
    passos, _ = _passos(site)
    passos.executar()
    assert site.cliques == ["Magistrados, Servidores", "10ª Câmara Cível", "(12)", "Filtrar", "Recebimento", "Recebimento"]
    assert site.ordem == "DESC" and passos.cliques_recebimento == 2
    escolhas = [a["values"] for n, a in site.chamadas if n == "browser_select_option"]
    assert escolhas == [["Selecione Para Busca"], ["SERVIDOR FICTICIO A"]]
    assert {n for n, _ in site.chamadas} <= FERRAMENTAS_USADAS
    # Primeiro só conecta (lista as abas da sessão), depois abre a aba nova; nunca navega noutra aba.
    assert site.chamadas[:2] == [("browser_tabs", {"action": "list"}), ("browser_tabs", {"action": "new", "url": CFG.url})]
    assert [a for n, a in site.chamadas if n == "browser_tabs"] == [{"action": "list"}, {"action": "new", "url": CFG.url}]


def test_fluxo_com_telas_lentas():
    site = SiteGravado(atraso=2)
    passos, _ = _passos(site)
    passos.executar()
    assert site.ordem == "DESC"
    assert site.cliques.count("Magistrados, Servidores") == 1  # não clica de novo enquanto a tela troca


def test_terceiro_clique_quando_a_ordem_comeca_crescente():
    site = SiteGravado(ordem_inicial="ASC")
    passos, _ = _passos(site)
    passos.executar()
    assert passos.cliques_recebimento == 3 and site.ordem == "DESC"


def test_no_maximo_quatro_cliques():
    site = SiteGravado(recebimento="nunca_desc")
    passos, _ = _passos(site)
    with pytest.raises(Falha) as falha:
        passos.executar()
    assert falha.value.mensagem == FALHAS_ESPECIFICAS["ordem"]
    assert site.cliques.count("Recebimento") == 4


def test_recebimento_que_nao_recarrega_falha_no_passo_6():
    site = SiteGravado(recebimento="ignora")
    passos, _ = _passos(site)
    with pytest.raises(Falha) as falha:
        passos.executar()
    assert falha.value.mensagem == FALHAS_ESPECIFICAS["recebimento"]
    assert site.cliques.count("Recebimento") == 1


def test_ja_dentro_pula_magistrados_servidores():
    site = SiteGravado(inicio="mesa")
    passos, _ = _passos(site)
    passos.executar()
    assert "Magistrados, Servidores" not in site.cliques


def test_ja_no_orgao_pula_passos_1_e_2_e_conclui():
    class SiteNoOrgao(SiteGravado):
        def _texto_atual(self) -> str:
            return super()._texto_atual().replace("Mesa do órgão (fictício)", "Mesa - 10ª Câmara Cível")

    site = SiteNoOrgao(inicio="orgao")
    passos, _ = _passos(site)
    passos.executar()
    assert site.cliques == ["(12)", "Filtrar", "Recebimento", "Recebimento"]
    assert site.ordem == "DESC"


def test_despacho_de_outro_orgao_nao_pula_para_passo_3():
    class SiteOutroOrgao(SiteGravado):
        def _texto_atual(self) -> str:
            return super()._texto_atual().replace("Mesa do órgão (fictício)", "Mesa - 9ª Câmara Cível")

    site = SiteOutroOrgao(inicio="orgao")
    passos, _ = _passos(site)
    with pytest.raises(Falha) as falha:
        passos.executar()
    assert falha.value.mensagem == projudi.FALHA_PASSO.format(n=1, nome=projudi.NOMES_PASSOS[1])
    assert site.cliques == []


def test_ja_no_orgao_nao_confunde_sufixo_numerico_nem_option_nao_selecionado():
    class Site11a(SiteGravado):
        def _texto_atual(self) -> str:
            return super()._texto_atual().replace("Mesa do órgão (fictício)", "Mesa - 11ª Câmara Cível")

    cfg_1a = ConfigProjudi(CFG.url, "1ª CÂMARA CÍVEL", CFG.localizador)
    site_11a = Site11a(inicio="orgao")
    passos, _ = _passos(site_11a, cfg_1a)
    with pytest.raises(Falha) as falha:
        passos.executar()
    assert falha.value.mensagem == projudi.FALHA_PASSO.format(n=1, nome=projudi.NOMES_PASSOS[1])
    assert site_11a.cliques == []

    class SiteDropdown(SiteGravado):
        def _texto_atual(self) -> str:
            return super()._texto_atual().replace(
                'heading "Mesa do órgão (fictício)" [level=2] [ref=f3e2]',
                'heading "Mesa - 9ª Câmara Cível" [level=2] [ref=f3e2]\n'
                '      - combobox [ref=f3e99]:\n'
                '        - option "9ª CÂMARA CÍVEL" [selected]\n'
                '        - option "10ª CÂMARA CÍVEL"',
            )

    site_dd = SiteDropdown(inicio="orgao")
    passos, _ = _passos(site_dd)
    with pytest.raises(Falha) as falha:
        passos.executar()
    assert falha.value.mensagem == projudi.FALHA_PASSO.format(n=1, nome=projudi.NOMES_PASSOS[1])
    assert site_dd.cliques == []


def test_login_que_nao_passa_para_com_pediu_login():
    site = SiteGravado(pede_login=True)
    passos, relogio = _passos(site)
    with pytest.raises(Falha) as falha:
        passos.executar()
    assert falha.value.mensagem == PEDIU_LOGIN
    assert passos.conectou and passos.passo == 1
    assert relogio.agora <= LIMITES.entrar_s + 1
    assert not any(n in ("browser_select_option",) for n, _ in site.chamadas)


def test_pagina_de_outro_host_para_sem_clicar():
    site = SiteGravado(inicio="mesa", url_trocada="https://outro.exemplo.test/x")
    passos, _ = _passos(site)
    with pytest.raises(Falha) as falha:
        passos.executar()
    assert falha.value.mensagem == SAIU
    assert site.cliques == []


def test_quadro_de_outro_host_nao_e_clicado():
    texto = _texto("orgao").replace("/baseURI: http://127.0.0.1:5000/", "/baseURI: https://outro.exemplo.test/")
    passos, _ = _passos(SiteGravado())
    numero = numero_do_despacho(ler(texto))
    with pytest.raises(Falha):
        passos._clicar(numero)


def test_orgao_inexistente_falha_no_passo_2():
    cfg = ConfigProjudi(CFG.url, "99ª CÂMARA CÍVEL", CFG.localizador)
    site = SiteGravado()
    passos, _ = _passos(site, cfg)
    with pytest.raises(Falha) as falha:
        passos.executar()
    # O título "Órgãos julgadores recursais" aparece: o passo 1 passa e o 2 falha, sem clicar em outro órgão.
    assert falha.value.mensagem == FALHAS_ESPECIFICAS["orgao"]
    assert site.cliques == ["Magistrados, Servidores"]


def test_localizador_inexistente_falha_no_passo_4_sem_filtrar():
    cfg = ConfigProjudi(CFG.url, CFG.orgao_julgador, "SERVIDOR QUE NAO EXISTE")
    site = SiteGravado()
    passos, _ = _passos(site, cfg)
    with pytest.raises(Falha) as falha:
        passos.executar()
    assert falha.value.mensagem == FALHAS_ESPECIFICAS["localizador"]
    assert "Filtrar" not in site.cliques


@pytest.mark.parametrize("como", ["falhar_em", "erro_em"])
def test_conexao_que_falha_e_sem_conexao_sem_abrir_aba(como):
    site = SiteGravado()
    setattr(site, como, "browser_tabs:list")
    passos, _ = _passos(site)
    with pytest.raises(Falha) as falha:
        passos.executar()
    assert falha.value.mensagem == SEM_CONEXAO and not passos.conectou
    assert [a for n, a in site.chamadas if n == "browser_tabs"] == [{"action": "list"}]  # nenhuma aba nova


def test_conexao_alvo_fechado_tenta_mais_uma_vez_e_conclui(caplog):
    site = SiteGravado()
    tentativas = 0

    def chamar(nome, argumentos, limite_s):
        nonlocal tentativas
        if nome == "browser_tabs" and argumentos.get("action") == "list":
            tentativas += 1
            if tentativas == 1:
                raise mcp.ErroFerramenta("a ferramenta respondeu com erro", codigo="alvo_fechado")
        return site(nome, argumentos, limite_s)

    relogio = Relogio()
    passos = Passos(chamar, CFG, ALVO, lambda: False, LIMITES, relogio, relogio.dormir)
    passos._abrir_aba()
    assert tentativas == 2 and passos.conectou
    assert relogio.agora == 1.0
    assert [a for n, a in site.chamadas if n == "browser_tabs"] == [{"action": "list"}, {"action": "new", "url": CFG.url}]
    assert "alvo_fechado" in caplog.text and "http" not in caplog.text


def test_conexao_alvo_fechado_falha_na_segunda_tentativa_e_sem_conexao(caplog):
    chamadas = []

    def chamar(nome, argumentos, limite_s):
        chamadas.append((nome, dict(argumentos)))
        raise mcp.ErroFerramenta("a ferramenta respondeu com erro", codigo="alvo_fechado")

    relogio = Relogio()
    passos = Passos(chamar, CFG, ALVO, lambda: False, LIMITES, relogio, relogio.dormir)
    with pytest.raises(Falha) as falha:
        passos._abrir_aba()
    assert falha.value.mensagem == SEM_CONEXAO and not passos.conectou
    assert chamadas == [("browser_tabs", {"action": "list"}), ("browser_tabs", {"action": "list"})]
    assert relogio.agora == 1.0
    assert "alvo_fechado" in caplog.text


@pytest.mark.parametrize("codigo", ["desconectado", ""])
def test_conexao_outro_erro_ferramenta_nao_tenta_de_novo(codigo, caplog):
    chamadas = []

    def chamar(nome, argumentos, limite_s):
        chamadas.append((nome, dict(argumentos)))
        raise mcp.ErroFerramenta("a ferramenta respondeu com erro", codigo=codigo)

    relogio = Relogio()
    passos = Passos(chamar, CFG, ALVO, lambda: False, LIMITES, relogio, relogio.dormir)
    with pytest.raises(Falha) as falha:
        passos._abrir_aba()
    assert falha.value.mensagem == SEM_CONEXAO and not passos.conectou
    assert chamadas == [("browser_tabs", {"action": "list"})]
    assert relogio.agora == 0.0
    if codigo:
        assert codigo in caplog.text


def test_conexao_alvo_fechado_respeita_cancelamento_antes_da_pausa():
    cancelada = False
    chamadas = []

    def chamar(nome, argumentos, limite_s):
        nonlocal cancelada
        chamadas.append((nome, dict(argumentos)))
        cancelada = True
        raise mcp.ErroFerramenta("a ferramenta respondeu com erro", codigo="alvo_fechado")

    relogio = Relogio()
    passos = Passos(chamar, CFG, ALVO, lambda: cancelada, LIMITES, relogio, relogio.dormir)
    with pytest.raises(Cancelada):
        passos._abrir_aba()
    assert chamadas == [("browser_tabs", {"action": "list"})]
    assert relogio.agora == 0.0


@pytest.mark.parametrize("como", ["falhar_em", "erro_em"])
def test_aba_nova_que_falha_depois_de_conectar_nao_e_sem_conexao(como):
    site = SiteGravado()
    setattr(site, como, "browser_tabs:new")
    passos, _ = _passos(site)
    with pytest.raises(Falha) as falha:
        passos.executar()
    # A aba pode ter aberto: o painel não abre outra pelo Chrome.
    assert falha.value.mensagem == ABA_INCERTA and passos.conectou


def test_teto_da_automacao_inteira():
    site = SiteGravado(atraso=1000)  # a tela nunca muda
    relogio = Relogio()
    limites = Limites(passo_s=100, entrar_s=100, login_parado_s=50, mudanca_s=3, intervalo_s=1, chamada_s=5,
                      conexao_s=5, aba_s=5, teto_s=12)
    passos = Passos(site, CFG, ALVO, lambda: False, limites, relogio, relogio.dormir)
    with pytest.raises(Falha) as falha:
        passos.executar()
    assert falha.value.mensagem == TETO
    assert relogio.agora <= 13


def test_chamada_nunca_passa_do_teto():
    limites_vistos = []
    site = SiteGravado()

    def chamar(nome, argumentos, limite_s):
        limites_vistos.append(limite_s)
        return site(nome, argumentos, limite_s)

    relogio = Relogio()
    relogio.agora = 100.0
    limites = Limites(conexao_s=210, aba_s=90, teto_s=400)
    passos = Passos(chamar, CFG, ALVO, lambda: False, limites, relogio, relogio.dormir, prazo=103.0)
    passos.executar()
    assert max(limites_vistos) <= 3.0


def test_selects_conferidos_de_novo_antes_de_filtrar():
    site = SiteGravado(perde_selecao=True)
    passos, _ = _passos(site)
    passos.executar()
    escolhas = [a["values"] for n, a in site.chamadas if n == "browser_select_option"]
    assert escolhas == [["Selecione Para Busca"], ["SERVIDOR FICTICIO A"]] * 2
    assert site.ordem == "DESC"


def test_selects_sem_a_escolha_depois_do_filtro_falham():
    site = SiteGravado(filtro_perde=True)
    passos, _ = _passos(site)
    with pytest.raises(Falha) as falha:
        passos.executar()
    assert falha.value.mensagem == SELECAO_DEPOIS
    assert "Recebimento" not in site.cliques


def test_conexao_que_cai_no_meio_diz_o_passo():
    site = SiteGravado()
    site.falhar_em = "browser_select_option"
    passos, _ = _passos(site)
    with pytest.raises(Falha) as falha:
        passos.executar()
    assert falha.value.mensagem == CONEXAO_CAIU.format(n=4, nome=projudi.NOMES_PASSOS[4])
    assert passos.conectou


def test_cancelada_para_na_proxima_chamada():
    site = SiteGravado()
    passos, _ = _passos(site, cancelada=lambda: len(site.chamadas) >= 4)
    with pytest.raises(Cancelada):
        passos.executar()
    assert len(site.chamadas) == 4


def test_mensagens_sao_fixas_e_sem_conteudo_de_pagina():
    todas = [PEDIU_LOGIN, SEM_CONEXAO, SEM_PACOTE, ABA_INCERTA, TETO, SELECAO_DEPOIS, SAIU, *FALHAS_ESPECIFICAS.values()]
    todas += [projudi.FALHA_PASSO.format(n=n, nome=nome) for n, nome in projudi.NOMES_PASSOS.items()]
    for mensagem in todas:
        assert "FICTICIO" not in mensagem and "http" not in mensagem and "{" not in mensagem


# --- execução completa com cliente falso (sem processo) ---


class ClienteFalso:
    def __init__(self, site: SiteGravado | None = None, falhar_inicio: Exception | None = None):
        self.site = site
        self.falhar_inicio = falhar_inicio
        self.criado_com: tuple | None = None
        self.fechado = False
        self.morto = 0
        self.ao_chamar = None  # ação extra a cada ferramenta (ex.: cancelar no meio)

    def __call__(self, argumentos, ambiente, pasta):
        self.criado_com = (argumentos, ambiente, pasta)
        assert Path(pasta).is_dir()
        return self

    def iniciar(self, limite_s):
        assert 0 < limite_s <= 90
        if self.falhar_inicio:
            raise self.falhar_inicio

    def ferramenta(self, nome, argumentos, limite_s):
        if self.ao_chamar:
            self.ao_chamar()
        if self.morto:
            raise mcp.ProcessoSaiu("morto")
        return self.site(nome, argumentos, limite_s)

    def matar(self):
        self.morto += 1

    def fechar(self):
        self.fechado = True


def _executor(cliente: ClienteFalso, localizar=lambda: ("C:/falso/node.exe", "C:/falso/npx-cli.js")) -> ExecutorProjudi:
    limites = Limites(passo_s=0.5, entrar_s=0.5, login_parado_s=0.3, mudanca_s=0.1, intervalo_s=0.01, chamada_s=5,
                      inicio_s=5, conexao_s=5, aba_s=5, teto_s=30)
    return ExecutorProjudi(alvo=ALVO, localizar=localizar, criar_cliente=cliente, limites=limites)


def test_executor_sem_node_falha_sem_aba():
    resultado = _executor(ClienteFalso(), localizar=lambda: None)(CFG, _cancelamento())
    assert (resultado.estado, resultado.mensagem, resultado.conectou) == ("falhou", SEM_CONEXAO, False)


@pytest.mark.parametrize(
    "erro, mensagem", [(mcp.ErroMcp("tempo"), SEM_CONEXAO), (mcp.ProcessoSaiu("saiu"), SEM_PACOTE)]
)
def test_executor_que_nao_inicia_fecha_e_apaga_a_pasta(erro, mensagem):
    cliente = ClienteFalso(falhar_inicio=erro)
    resultado = _executor(cliente)(CFG, _cancelamento())
    assert (resultado.estado, resultado.mensagem, resultado.conectou) == ("falhou", mensagem, False)
    assert cliente.fechado
    assert not Path(cliente.criado_com[2]).exists()


def test_executor_apaga_pastas_antigas_antes(monkeypatch):
    chamadas = []
    monkeypatch.setattr(mcp, "limpar_pastas_antigas", lambda *a, **k: chamadas.append(1))
    _executor(ClienteFalso(SiteGravado()))(CFG, _cancelamento())
    assert chamadas == [1]


def test_executor_cancelado_no_meio_mata_o_processo_e_para():
    cliente = ClienteFalso(SiteGravado())
    cancelamento = _cancelamento()
    cliente.ao_chamar = lambda: len(cliente.site.chamadas) == 3 and cancelamento.cancelar()
    resultado = _executor(cliente)(CFG, cancelamento)
    assert resultado.estado == "parado" and cliente.morto == 1 and cliente.fechado


def test_executor_concluido_usa_a_extensao_e_o_perfil():
    cliente = ClienteFalso(SiteGravado())
    cfg = ConfigProjudi(CFG.url, CFG.orgao_julgador, CFG.localizador, perfil="Perfil Ficticio 1", chave_extensao="ChaveFicticia123")
    resultado = _executor(cliente)(cfg, _cancelamento())
    assert (resultado.estado, resultado.conectou) == ("concluida", True)
    argumentos, ambiente, pasta = cliente.criado_com
    assert "--extension" in argumentos and "--headless" not in argumentos and "--isolated" not in argumentos
    assert "--offline" in argumentos and "--prefer-offline" not in argumentos and "--background" not in argumentos
    assert argumentos[argumentos.index("--cdp-timeout") + 1] == "120000"
    assert argumentos[argumentos.index("--profile-dir-name") + 1] == "Perfil Ficticio 1"
    assert argumentos[argumentos.index("--output-dir") + 1] == pasta
    assert ambiente[mcp.VARIAVEL_EXTENSAO] == "ChaveFicticia123"
    assert "ChaveFicticia123" not in " ".join(argumentos)  # a chave nunca vai na linha de comando
    assert cliente.fechado and not Path(pasta).exists()


def test_executor_falha_no_meio_mantem_aba_e_mensagem_fixa(caplog):
    cliente = ClienteFalso(SiteGravado(pede_login=True))
    resultado = _executor(cliente)(CFG, _cancelamento())
    assert (resultado.estado, resultado.mensagem, resultado.conectou) == ("falhou", PEDIU_LOGIN, True)
    assert "FICTICIO" not in caplog.text and "http" not in caplog.text


def test_executor_cancelado():
    cliente = ClienteFalso(SiteGravado())
    resultado = _executor(cliente)(CFG, _cancelamento(cancelado=True))
    assert resultado.estado == "parado" and cliente.site.chamadas == []
    assert cliente.morto == 1  # cancelado antes: a ação de matar roda na hora do registro


def test_alvo_de_teste_nao_vem_da_configuracao():
    # A configuração não escolhe esquema nem host: só o Projudi real (https, host exato).
    config = _config(url="http://127.0.0.1:5000/projudi/")
    config["alvo"] = {"esquema": "http", "host": "127.0.0.1:5000"}
    assert config_projudi(config, "Default") is None
    assert ExecutorProjudi().alvo == projudi.ALVO_REAL and ExecutorProjudi().navegador_de_teste is False
    assert projudi.ALVO_REAL == Alvo("https", "projudi.tjpr.jus.br", "sso.tjpr.jus.br", frozenset({"projudi2.tjpr.jus.br"}))
