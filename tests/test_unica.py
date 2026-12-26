"""Rotina de sessão única com um navegador FALSO em memória: nenhum Node, navegador ou rede."""
import pytest

from domains import mcp, projudi, unica
from domains.snapshot import ler
from tests.conftest import Sistema, novo_cliente
from tests.test_rotina import ABRIR, ESTADO, _post

LOGADO = "https://www.tjpr.jus.br/group/guest"
SSO = "https://sso.tjpr.jus.br/auth"
MICROSOFT = "https://login.microsoftonline.com/x"
PLANILHA = "https://docs.google.com/planilha"
ABAS = (
    ("tjpr-login", "https://www.tjpr.jus.br/entrar"), ("trello", "https://trello.example.com/q"),
    ("sharepoint-general", "https://sp.example.com/general"), ("planilha-gabinete", PLANILHA),
    ("sharepoint-kauan", "https://sp.example.com/k"), ("planilha-2", "https://docs.google.com/outra"),
)
LIMITES = unica.Limites(pedido_s=5, mes_s=10)


class NavegadorFalso:
    """Abas da sessão e respostas do MCP. `destinos`: para onde cada link redireciona."""

    def __init__(self, destinos=None, recusar_chave=False, meses=("NOVEMBRO 26", "DEZEMBRO 26", "JANEIRO 26", "MODELO")):
        self.abas = ["about:blank"]
        self.atual = 0
        self.destinos = destinos or {}
        self.recusar_chave = recusar_chave
        self.meses = meses
        self.mes_ativo = meses[0] if meses else ""
        self.chamadas: list[tuple[str, dict]] = []
        self.lidas: list[str] = []
        self.chaves: list[str | None] = []
        self.ao_listar = lambda _nav: None

    def criar(self, _args, ambiente, _pasta, urls_da_rotina=frozenset()):
        self.chave = ambiente.get(mcp.VARIAVEL_EXTENSAO)
        self.chaves.append(self.chave)
        return self

    def iniciar(self, _limite_s):
        pass

    def matar(self):
        pass

    fechar = matar

    def ferramenta(self, nome, argumentos, _limite_s):
        if self.recusar_chave and self.chave:
            raise mcp.ErroMcp("sem resposta")
        self.chamadas.append((nome, argumentos))
        acao = argumentos.get("action")
        if acao == "new":
            self.abas.append(self.destinos.get(argumentos["url"], argumentos["url"]))
            self.atual = len(self.abas) - 1
        elif acao == "close":
            self.abas.pop(argumentos["index"])
            self.atual = min(self.atual, len(self.abas) - 1)
        elif acao == "select":
            self.atual = argumentos["index"]
        elif acao == "list":
            self.ao_listar(self)
        elif nome == "browser_navigate":
            self.abas[self.atual] = argumentos["url"]
        elif nome == "browser_snapshot":
            self.lidas.append(self.abas[self.atual])
            botoes = "\n".join(
                f'- button "{m}" [ref=e{i}]' + ("" if m == self.mes_ativo else " [cursor=pointer]") for i, m in enumerate(self.meses)
            )
            return f"### Page\n- Page URL: {self.abas[self.atual]}\n### Snapshot\n```yaml\n{botoes}\n```"
        elif nome == "browser_click":
            self.mes_ativo = self.meses[int(argumentos["target"][1:])]
        return "\n".join(f"- {i}: {'(current) ' if i == self.atual else ''}[T]({u})" for i, u in enumerate(self.abas))


def _sessao(nav, chave=None, abas=ABAS, cfg_projudi=None, espera=5, avanco=1.0):
    publicados: list = []
    agora = [0.0]

    def dormir(_s):
        agora[0] += avanco

    sessao = unica.SessaoUnica(
        unica.Config(abas, "Default", "chrome", chave, cfg_projudi, espera), lambda c, v: publicados.append((c, v)),
        localizar=lambda: ("node", "npx"), criar_cliente=nav.criar, limites=LIMITES, relogio=lambda: agora[0], dormir=dormir,
    )
    return sessao, publicados


def test_ordem_final():
    ids = ["tjpr-login", "sharepoint-general", "sharepoint-kauan", "planilha-gabinete", "planilha-2", "projudi", "nova", "trello"]
    assert unica.ordenar(ids) == [
        "tjpr-login", "trello", "sharepoint-general", "planilha-gabinete", "sharepoint-kauan", "planilha-2", "nova", "projudi",
    ]


@pytest.mark.parametrize("nome, esperado", [
    ("DEZEMBRO 26", (2026, 12)), ("Março 2027", (2027, 3)), ("janeiro/27", (2027, 1)), ("MODELO", None), ("DEZEMBRO", None), ("Adicionar DEZEMBRO 26", None),
])
def test_mes_da_aba(nome, esperado):
    assert unica.mes_da_aba(nome) == esperado


def test_aba_mais_recente_compara_o_ano_antes_do_mes_e_recusa_empate():
    def pagina(*nomes):
        return ler("### Page\n- Page URL: https://docs.google.com/x\n### Snapshot\n```yaml\n" + "\n".join(f'- button "{n}" [ref=e{i}]' for i, n in enumerate(nomes)) + "\n```")

    assert unica.aba_mais_recente(pagina("DEZEMBRO 26", "JANEIRO 27")).nome == "JANEIRO 27"
    assert unica.aba_mais_recente(pagina("MODELO")) is None
    assert unica.aba_mais_recente(pagina("JANEIRO 27", "Janeiro 2027")) is None


def test_rotina_inteira_numa_janela_na_ordem_certa():
    nav = NavegadorFalso({ABAS[0][1]: LOGADO})
    sessao, publicados = _sessao(nav)
    sessao._pedido.set()
    sessao.rodar()
    assert nav.abas == [LOGADO] + [u for _, u in ABAS[1:]]  # sem about:blank
    assert nav.atual == 0 and nav.mes_ativo == "DEZEMBRO 26"
    assert sessao.abertas == [i for i, _ in ABAS] and sessao.pendencias == {}
    assert [a for a in nav.chamadas if a[1].get("action") == "close"] == [("browser_tabs", {"action": "close", "index": 0})]
    assert nav.lidas and set(nav.lidas) == {PLANILHA}
    assert publicados == [("abertura", "aberta"), ("abertura", "parada")]


def test_espera_o_login_sem_ler_a_pagina():
    nav = NavegadorFalso({ABAS[0][1]: SSO})
    sessao, publicados = _sessao(nav)
    vezes = [0]

    def logar(n):
        vezes[0] += 1
        if vezes[0] == 6:
            n.abas[0] = LOGADO

    nav.ao_listar = logar
    original = sessao._publicar

    def publicar(campo, valor):
        original(campo, valor)
        if (campo, valor) == ("login", "feito"):
            sessao._pedido.set()

    sessao._publicar = publicar
    sessao.rodar()
    assert ("login", "feito") in publicados
    assert SSO not in nav.lidas and len(sessao.abertas) == 6


def test_login_que_nao_vem_termina_em_tempo_sem_abrir_o_resto():
    nav = NavegadorFalso({ABAS[0][1]: SSO})
    sessao, publicados = _sessao(nav)
    sessao.rodar()
    assert [v for c, v in publicados if c == "login"] == ["tempo"] and nav.abas == [SSO] and nav.lidas == []
    assert not sessao.ativa()


def test_planilha_no_login_do_google_vira_pendencia_e_nao_e_lida():
    google = "https://accounts.google.com/x"
    nav = NavegadorFalso({ABAS[0][1]: LOGADO, PLANILHA: google})
    sessao, _ = _sessao(nav)
    sessao._pedido.set()
    sessao.rodar()
    assert sessao.pendencias == {"planilha-gabinete": "login"} and nav.lidas == []


def test_planilha_sem_aba_de_mes_vira_pendencia():
    nav = NavegadorFalso({ABAS[0][1]: LOGADO}, meses=("MODELO",))
    sessao, _ = _sessao(nav)
    sessao._pedido.set()
    sessao.rodar()
    assert sessao.pendencias == {"planilha-gabinete": "mes"} and len(sessao.abertas) == 6


def test_login_da_microsoft_mostra_a_aba_e_recarrega_a_outra():
    nav = NavegadorFalso({ABAS[0][1]: LOGADO, ABAS[2][1]: MICROSOFT, ABAS[4][1]: MICROSOFT})
    sessao, _ = _sessao(nav)
    sessao._pedido.set()
    vezes = [0]

    def logar(n):
        if n.atual == 2 and len(n.abas) == 6:
            vezes[0] += 1
            if vezes[0] == 3:
                n.abas[2] = ABAS[2][1]

    nav.ao_listar = logar
    sessao.rodar()
    assert sessao.pendencias == {"sharepoint-general": "login", "sharepoint-kauan": "login"}
    assert nav.abas[2] == ABAS[2][1] and nav.abas[4] == ABAS[4][1] and nav.atual == 0
    assert [a["url"] for n, a in nav.chamadas if n == "browser_navigate"] == [ABAS[4][1]]
    assert MICROSOFT not in nav.lidas


def test_login_da_microsoft_que_nao_vem_deixa_a_aba_a_vista():
    nav = NavegadorFalso({ABAS[0][1]: LOGADO, ABAS[2][1]: MICROSOFT})
    sessao, _ = _sessao(nav)
    sessao._pedido.set()
    sessao.rodar()
    assert nav.atual == 2


def test_chave_recusada_tenta_de_novo_sem_a_chave():
    nav = NavegadorFalso({ABAS[0][1]: LOGADO}, recusar_chave=True)
    sessao, _ = _sessao(nav, chave="ChaveFicticia123")
    sessao._pedido.set()
    sessao.rodar()
    assert nav.chaves == ["ChaveFicticia123", None] and len(sessao.abertas) == 6


def test_cancelada_nao_abre_nada():
    nav = NavegadorFalso()
    sessao, _ = _sessao(nav)
    sessao.cancelar()
    sessao.rodar()
    assert nav.abas == ["about:blank"] and not sessao.esperar_intranet(0.1)


def test_projudi_falho_e_publicado(monkeypatch):
    def falhar(_self):
        raise projudi.Falha(projudi.PEDIU_LOGIN)

    monkeypatch.setattr(projudi.Passos, "executar_na_aba", falhar)
    nav = NavegadorFalso({ABAS[0][1]: LOGADO})
    cfg = projudi.ConfigProjudi("https://projudi.tjpr.jus.br/projudi/", "O", "L")
    sessao, publicados = _sessao(nav, abas=ABAS + (("projudi", cfg.url),), cfg_projudi=cfg)
    sessao._pedido.set()
    sessao.rodar()
    assert ("projudi", projudi.Resultado("falhou", projudi.PEDIU_LOGIN, True)) in publicados
    assert nav.atual == 0  # termina na Intranet mesmo assim


# --- painel ---


class SessaoFalsa:
    def __init__(self, cfg, publicar, conecta=True, abre=True):
        self.cfg, self.publicar, self.conecta, self.abre = cfg, publicar, conecta, abre
        self.abertas, self.pendencias, self.cancelada = [], {"sharepoint-general": "login"}, False

    def rodar(self):
        if self.conecta:
            self.publicar("abertura", "aberta")
            self.publicar("login", "feito")

    def esperar_intranet(self):
        return self.conecta

    def ativa(self):
        return self.conecta and not self.cancelada

    def cancelar(self):
        self.cancelada = True

    def abrir_demais(self):
        if self.abre:
            self.abertas = [i for i, _ in self.cfg.abas]
            self.publicar("projudi", projudi.Resultado("concluida", "", True))
        return self.abre


@pytest.fixture
def painel(pasta_front, monkeypatch, request):
    monkeypatch.delenv("PAINEL_SEM_ABRIR")
    opcoes = getattr(request, "param", {})
    sistema = Sistema()
    criadas = []
    automacao = sistema.automacao()

    def criar(cfg, publicar):
        criadas.append(SessaoFalsa(cfg, publicar, **opcoes))
        return criadas[-1]

    automacao._criar_unica = criar
    sistema.automacao = lambda: automacao
    return novo_cliente(sistema, pasta_front), sistema, criadas


def test_painel_com_1_monitor_usa_a_sessao_unica(painel):
    cliente, sistema, criadas = painel
    corpo = _post(cliente, ABRIR, {"grupo": "login", "monitores": 1}).json()
    assert corpo["entrar"] is True and corpo["detecta_login"] is True
    assert [c[-1] for c in sistema.comandos] == ["http://127.0.0.1:8780/abrindo.html"]
    assert sistema.entradas == [101] and sistema.observacoes == []  # ENTRAR só na janela nova, uma vez
    assert cliente.get(ESTADO).json()["login"] == "feito"
    corpo = _post(cliente, ABRIR, {"grupo": "demais", "monitores": 1}).json()
    assert corpo["unica"] is True and corpo["pendencias"] == {"sharepoint-general": "login"}
    assert len(sistema.comandos) == 1 and len(criadas) == 1
    assert "http" not in str(corpo)


@pytest.mark.parametrize("painel", [{"conecta": False}], indirect=True)
def test_painel_sem_conexao_abre_o_login_como_antes(painel):
    cliente, sistema, criadas = painel
    corpo = _post(cliente, ABRIR, {"grupo": "login", "monitores": 1}).json()
    assert corpo["detecta_login"] is True and len(sistema.comandos) == 2 and criadas[0].cancelada
    assert sistema.observacoes and len(sistema.entradas) == 1
    assert _post(cliente, ABRIR, {"grupo": "demais", "monitores": 1}).json().get("unica") is None
    assert len(sistema.comandos) == 3


@pytest.mark.parametrize("painel", [{"abre": False}], indirect=True)
def test_painel_que_nao_abre_as_outras_usa_o_chrome(painel):
    cliente, sistema, criadas = painel
    _post(cliente, ABRIR, {"grupo": "login", "monitores": 1})
    corpo = _post(cliente, ABRIR, {"grupo": "demais", "monitores": 1}).json()
    assert corpo.get("unica") is None and len(sistema.comandos) == 2 and criadas[0].cancelada
    assert cliente.get(ESTADO).json()["projudi"] == "parado"


def test_painel_com_2_monitores_continua_como_antes(painel):
    cliente, sistema, criadas = painel
    _post(cliente, ABRIR, {"grupo": "login", "monitores": 2})
    assert criadas == [] and "abrindo.html" not in str(sistema.comandos)
