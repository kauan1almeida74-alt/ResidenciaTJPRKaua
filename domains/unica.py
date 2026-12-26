"""Rotina inteira numa sessão só do Playwright MCP: uma janela, um grupo "Gabinete", na ordem certa.

Pedido do usuário em 2026-12-26: o painel tem de deixar o Chrome como a skill
`rotina-abertura-gabinete` deixa. Vale com 1 monitor; com 2, ou se a conexão falhar, o painel
abre as janelas pelo chrome.exe, como antes (`domains/navegador.py`).

Passos (uma thread, `SessaoUnica.rodar`):
1. Conecta à extensão. Com a chave (`chave_extensao`) a tentativa é curta: chave de outro navegador
   não conecta, e aí tenta sem a chave (o usuário clica em "Allow").
2. Abre a Intranet numa aba nova e fecha a aba `about:blank` que a própria conexão criou.
3. Espera o login do TJPR lendo só o endereço das abas da sessão (`browser_tabs` com `list`).
   A página de login NUNCA é lida (`browser_snapshot`): ela traria o valor do campo de senha.
4. Quando o painel pede o grupo `demais`, abre o resto na ordem de `ORDEM` e escolhe, na Planilha
   Gabinete, a aba do mês mais recente.
5. Roda no Projudi os passos de `domains/projudi.py`.
6. Se o SharePoint pediu login da Microsoft, mostra essa aba, espera o usuário e recarrega as outras
   que pararam no login. No fim, seleciona a Intranet.

Só navega, filtra e ordena. Nunca digita, nunca fecha aba que não seja a `about:blank` da sessão.
LGPD: endereço, título e conteúdo ficam só na memória; log e estado têm só textos fixos e ids.
"""
from __future__ import annotations

import logging
import re
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any
from urllib.parse import urlsplit

from domains import mcp, projudi
from domains.snapshot import No, Pagina, host_de, ler, normalizar

log = logging.getLogger("painel.unica")

ID_LOGIN = "tjpr-login"
ID_PLANILHA = "planilha-gabinete"
# Ordem das abas no fim (a mesma da skill). Etapa desconhecida entra antes do Projudi, que é o último.
ORDEM = (ID_LOGIN, "trello", "sharepoint-general", ID_PLANILHA, "sharepoint-kauan", "planilha-2")
EM_BRANCO = "about:blank"
MESES = ("janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro")
_ABA_MES = re.compile(rf"({'|'.join(MESES)})\s*[/-]?\s*(\d{{4}}|\d{{2}})")
_LINHA_ABA = re.compile(r"^- (\d+): (?:\(current\) )?\[.*\]\((\S*)\)\s*$", re.M)


@dataclass(frozen=True)
class Hosts:
    """Endereços esperados. Só os testes usam outro valor."""

    intranet: str = "www.tjpr.jus.br"
    logado: str = "/group/"
    planilha: str = "docs.google.com"
    logins: frozenset[str] = frozenset({
        "login.microsoftonline.com", "login.microsoft.com", "login.live.com", "accounts.google.com",
        "id.atlassian.com", "sso.tjpr.jus.br",
    })
    login_microsoft: frozenset[str] = frozenset({"login.microsoftonline.com", "login.microsoft.com", "login.live.com"})


@dataclass(frozen=True)
class Limites:
    chave_s: float = 25.0  # conexão com a chave: ou é na hora, ou a chave não serve
    inicio_s: float = 90.0
    conexao_s: float = projudi.Limites().conexao_s  # inclui o "Allow"
    aba_s: float = projudi.Limites().aba_s
    chamada_s: float = 30.0
    intervalo_s: float = 2.0
    pedido_s: float = 120.0  # login feito -> pedido `demais` do painel
    mes_s: float = 25.0


@dataclass(frozen=True)
class Config:
    abas: tuple[tuple[str, str], ...]  # (id, url), já na ordem; a primeira é a Intranet
    perfil: str
    navegador: str = "chrome"
    chave_extensao: str | None = field(default=None, repr=False)
    projudi: projudi.ConfigProjudi | None = None
    espera_login_s: int = 300


def ordenar(ids: list[str]) -> list[str]:
    """Ordem final das abas: `ORDEM`, depois as desconhecidas, e o Projudi por último."""
    def posicao(ident: str) -> int:
        if ident == projudi.ID_PROJUDI:
            return len(ORDEM) + 1
        return ORDEM.index(ident) if ident in ORDEM else len(ORDEM)

    return sorted(ids, key=posicao)  # estável: mantém a ordem da configuração nos empates


def ler_abas(texto: str) -> list[tuple[int, str]]:
    """(índice, endereço) das abas da sessão. O título é descartado."""
    return [(int(i), url) for i, url in _LINHA_ABA.findall(texto.replace("\r\n", "\n"))]


def mes_da_aba(nome: str) -> tuple[int, int] | None:
    """"DEZEMBRO 26" -> (2026, 12); outro nome -> None."""
    achou = _ABA_MES.fullmatch(normalizar(nome))
    if not achou:
        return None
    ano = int(achou.group(2))
    return (ano if ano >= 100 else 2000 + ano, MESES.index(achou.group(1)) + 1)


def aba_mais_recente(pagina: Pagina) -> No | None:
    """Botão da aba (rodapé da planilha) com mês e ano mais recentes; None se não houver ou empatar."""
    achadas = [(mes, n) for n in pagina.com_papel("button") if (mes := mes_da_aba(n.nome)) is not None]
    if not achadas:
        return None
    maior = max(mes for mes, _ in achadas)
    do_mes = [n for mes, n in achadas if mes == maior]
    return do_mes[0] if len(do_mes) == 1 else None


def _aba_ativa(no: No) -> bool:
    # No Google Planilhas só as abas que não estão abertas têm o cursor de clique.
    return "cursor=pointer" not in no.marcas


class _Fim(Exception):
    """Encerra a sessão sem mais nada a fazer (motivo já publicado)."""


class SessaoUnica:
    """Dona da conexão. Só a thread de `rodar` fala com o MCP; as outras usam os eventos.

    `publicar(campo, valor)`: avisa `Automacao` ("abertura", "login" ou "projudi").
    """

    def __init__(
        self,
        cfg: Config,
        publicar: Callable[[str, Any], None],
        localizar: Callable[[], tuple[str, str] | None] | None = None,
        criar_cliente: Callable[..., Any] = mcp.ClienteMcp,
        hosts: Hosts = Hosts(),
        limites: Limites = Limites(),
        alvo: projudi.Alvo = projudi.ALVO_REAL,
        limites_projudi: projudi.Limites = projudi.Limites(),
        navegador_de_teste: bool = False,
        relogio: Callable[[], float] = time.monotonic,
        dormir: Callable[[float], None] = time.sleep,
    ):
        self.cfg = cfg
        self.hosts = hosts
        self.limites = limites
        self.cancelamento = projudi.Cancelamento()
        self.abertas: list[str] = []
        self.pendencias: dict[str, str] = {}  # id -> "login" ou "mes"
        self._publicar = publicar
        self._localizar = localizar or (lambda: mcp.localizar_node())
        self._criar_cliente = criar_cliente
        self._alvo = alvo
        self._limites_projudi = limites_projudi
        self._teste = navegador_de_teste
        self._relogio = relogio
        self._dormir = dormir
        self._cliente: Any = None
        self._pasta: str | None = None
        self._ok_intranet = False
        self._login_publicado = False  # "feito" ou "tempo" já saiu: o fim da sessão não troca
        self._intranet = threading.Event()
        self._pedido = threading.Event()
        self._prontas = threading.Event()
        self._fim = threading.Event()

    # --- usado por outras threads ---

    def cancelar(self) -> None:
        self.cancelamento.cancelar()

    def esperar_intranet(self, limite_s: float | None = None) -> bool:
        """Espera a aba da Intranet abrir. False: a conexão falhou e nada foi aberto por aqui."""
        lim = self.limites
        self._intranet.wait(limite_s or lim.chave_s * 2 + lim.inicio_s + lim.conexao_s + lim.aba_s + 30)
        return self._ok_intranet

    def ativa(self) -> bool:
        return self._ok_intranet and not self._fim.is_set() and not self.cancelamento.cancelado()

    def abrir_demais(self, limite_s: float | None = None) -> bool:
        """Pede as outras abas e espera abrirem. False se nenhuma abriu (o painel usa o chrome.exe)."""
        self._pedido.set()
        self._prontas.wait(limite_s or self.limites.aba_s * len(self.cfg.abas) + self.limites.mes_s + 30)
        if len(self.abertas) > 1:
            return True
        self.cancelar()  # demorou demais ou caiu antes de abrir: não disputa com a abertura normal
        return False

    # --- thread da sessão ---

    def rodar(self) -> None:
        projudi_pendente = self.cfg.projudi is not None
        try:
            self._conectar()
            self._abrir_intranet()
            self._esperar_login()
            self._abrir_resto()
            if projudi_pendente and projudi.ID_PROJUDI in self.abertas:
                resultado = self._rodar_projudi()
                projudi_pendente = False
                self._publicar("projudi", resultado)
            self._esperar_microsoft()
        except (_Fim, projudi.Cancelada):
            pass
        except mcp.ErroMcp:
            log.warning("Rotina no navegador: a conexão com o Playwright caiu; as abas ficaram onde estavam.")
        except Exception:  # noqa: BLE001 - sem detalhe: poderia trazer texto de página
            log.warning("Rotina no navegador: falha inesperada; as abas ficaram onde estavam.")
        finally:
            self._fim.set()
            if projudi_pendente and self._pedido.is_set():
                self._publicar("projudi", projudi.Resultado("falhou", projudi.ABA_INCERTA, True))
            if not self._pedido.is_set() and not self._login_publicado:
                self._publicar("login", "indisponivel")
            self._publicar("abertura", "parada")
            self._soltar_cliente()
            self._intranet.set()
            self._prontas.set()

    def _chamar(self, nome: str, argumentos: dict[str, Any], limite_s: float | None = None) -> str:
        if self.cancelamento.cancelado():
            raise projudi.Cancelada()
        return self._cliente.ferramenta(nome, argumentos, limite_s or self.limites.chamada_s)

    def _abas(self) -> list[tuple[int, str]]:
        return ler_abas(self._chamar("browser_tabs", {"action": "list"}))

    # 1) conexão

    def _conectar(self) -> None:
        node = self._localizar()
        if node is None:
            raise _Fim()
        mcp.limpar_pastas_antigas()
        lim = self.limites
        tentativas = [(self.cfg.chave_extensao, lim.chave_s)] if self.cfg.chave_extensao else []
        tentativas.append((None, lim.conexao_s))
        for chave, limite_s in tentativas:
            self._pasta = tempfile.mkdtemp(prefix=mcp.PREFIXO_PASTA)
            self._cliente = self._criar_cliente(
                mcp.argumentos_mcp(node[0], node[1], self.cfg.perfil, self._pasta, self._teste, self.cfg.navegador),
                mcp.ambiente_mcp(chave),
                self._pasta,
                urls_da_rotina=frozenset(url for _, url in self.cfg.abas),
            )
            self.cancelamento.ao_cancelar(self._cliente.matar)
            try:
                self._cliente.iniciar(lim.inicio_s)
                self._chamar("browser_tabs", {"action": "list"}, limite_s)
                return
            except mcp.ProcessoSaiu:
                if self.cancelamento.cancelado():
                    raise projudi.Cancelada() from None
                log.warning("Rotina no navegador: o Playwright MCP não iniciou (pacote fora do cache?).")
                raise _Fim() from None
            except mcp.ErroMcp:
                if self.cancelamento.cancelado():
                    raise projudi.Cancelada() from None
                if chave:
                    log.warning("Rotina no navegador: `chave_extensao` não foi aceita por este perfil; clique em Allow na página do Playwright.")
                else:
                    log.warning("Rotina no navegador: conexão com a extensão do Playwright não permitida ou indisponível.")
                self._cliente.matar()
                self._soltar_cliente()
        raise _Fim()

    def _soltar_cliente(self) -> None:
        cliente, self._cliente = self._cliente, None
        pasta, self._pasta = self._pasta, None
        if cliente is not None:
            try:
                cliente.fechar()
            except Exception:  # noqa: BLE001
                log.warning("Rotina no navegador: não foi possível fechar o Playwright MCP.")
        if pasta is not None and not mcp.apagar_pasta(pasta):
            log.warning("Rotina no navegador: a pasta temporária não pôde ser apagada agora.")

    # 2) Intranet

    def _nova(self, ident: str, url: str) -> bool:
        antes = len(self._abas())
        try:
            self._chamar("browser_tabs", {"action": "new", "url": url}, self.limites.aba_s)
        except mcp.ErroFerramenta:
            pass  # página lenta ou com erro: a aba pode existir mesmo assim
        if len(self._abas()) <= antes:
            log.warning("Rotina no navegador: a etapa %s não abriu.", ident)
            return False
        self.abertas.append(ident)
        return True

    def _abrir_intranet(self) -> None:
        if not self._nova(*self.cfg.abas[0]):
            raise _Fim()
        # Só a aba em branco da conexão, e só se ela for mesmo about:blank.
        for indice, url in self._abas():
            if url == EM_BRANCO:
                try:
                    self._chamar("browser_tabs", {"action": "close", "index": indice})
                except mcp.ErroFerramenta:
                    log.warning("Rotina no navegador: a aba em branco não pôde ser fechada.")
                break
        self._ok_intranet = True
        self._publicar("abertura", "aberta")
        self._intranet.set()

    # 3) login do TJPR

    def _logado(self) -> bool:
        try:
            abas = self._abas()
        except mcp.ErroFerramenta:
            return False
        return any(
            url.startswith("http") and host_de(url) == self.hosts.intranet and urlsplit(url).path.startswith(self.hosts.logado)
            for _, url in abas
        )

    def _esperar_login(self) -> None:
        fim = self._relogio() + self.cfg.espera_login_s
        seguidas = 0
        while not self._pedido.is_set():
            seguidas = seguidas + 1 if self._logado() else 0
            if seguidas >= 2:
                self._login_publicado = True
                self._publicar("login", "feito")
                log.info("Login do TJPR: feito.")
                limite = self._relogio() + self.limites.pedido_s
                while not self._pedido.is_set():
                    if self.cancelamento.cancelado():
                        raise projudi.Cancelada()
                    if self._relogio() >= limite:
                        self._pedido_nao_veio()
                    self._pedido.wait(0.5)
                return
            if self._relogio() >= fim:
                self._login_publicado = True
                self._publicar("login", "tempo")
                self._pedido_nao_veio()
            self._pausa()

    def _pedido_nao_veio(self) -> None:
        self.cancelamento.cancelar()
        raise _Fim()

    def _pausa(self) -> None:
        if self.cancelamento.cancelado():
            raise projudi.Cancelada()
        self._dormir(self.limites.intervalo_s)

    # 4) as outras abas

    def _abrir_resto(self) -> None:
        for ident, url in self.cfg.abas[1:]:
            if not self._nova(ident, url):
                continue
            if ident == ID_PLANILHA:
                self._escolher_mes()
        for ident, url in self._por_etapa():
            if host_de(url) in self.hosts.logins:
                self.pendencias[ident] = "login"
        self._prontas.set()

    def _por_etapa(self) -> list[tuple[str, str]]:
        """(id, endereço atual), só se o número de abas ainda bate (o usuário não abriu nem fechou nada)."""
        abas = self._abas()
        if len(abas) != len(self.abertas):
            return []
        return [(ident, url) for ident, (_, url) in zip(self.abertas, abas)]

    def _escolher_mes(self) -> None:
        fim = self._relogio() + self.limites.mes_s
        clicou = False
        while self._relogio() < fim:
            try:
                # Endereço antes da leitura: página de login nunca é lida.
                abas = self._abas()
                destino = host_de(abas[-1][1]) if abas else ""
                if destino in self.hosts.logins:
                    return  # vira pendência de login
                if destino != self.hosts.planilha:
                    self._pausa()
                    continue
                pagina = ler(self._chamar("browser_snapshot", {}))
                aba = aba_mais_recente(pagina) if pagina.host == self.hosts.planilha else None
                if aba is not None and _aba_ativa(aba):
                    return
                if aba is not None and aba.ref and not clicou:
                    self._chamar("browser_click", {"target": aba.ref})
                    clicou = True
            except mcp.ErroFerramenta:
                pass  # planilha ainda carregando
            self._pausa()
        self.pendencias[ID_PLANILHA] = "mes"

    # 5) Projudi

    def _rodar_projudi(self) -> projudi.Resultado:
        passos = projudi.Passos(
            self._cliente.ferramenta, self.cfg.projudi, self._alvo, self.cancelamento.cancelado, self._limites_projudi,
            self._relogio, self._dormir,
        )
        try:
            passos.executar_na_aba()
        except projudi.Falha as falha:
            log.warning("Projudi: a automação parou no passo %d.", passos.passo)
            return projudi.Resultado("falhou", falha.mensagem, True)
        log.info("Projudi: Despacho Inicial filtrado e ordenado.")
        return projudi.Resultado("concluida", "", True)

    # 6) login da Microsoft e seleção final

    def _esperar_microsoft(self) -> None:
        def paradas() -> list[int]:
            return [i for i, (_, url) in enumerate(self._por_etapa()) if host_de(url) in self.hosts.login_microsoft]

        pendentes = paradas()
        if pendentes:
            primeira = pendentes[0]
            self._selecionar(primeira)
            fim = self._relogio() + self.cfg.espera_login_s
            while primeira in (agora := paradas()):
                if self._relogio() >= fim:
                    return  # deixa a aba do login à vista
                self._pausa()
            urls = dict(self.cfg.abas)
            for i in agora:
                self._selecionar(i)
                try:
                    self._chamar("browser_navigate", {"url": urls[self.abertas[i]]}, self.limites.aba_s)
                except mcp.ErroFerramenta:
                    log.warning("Rotina no navegador: a etapa %s não recarregou depois do login.", self.abertas[i])
        abas = self._abas()
        if abas and host_de(abas[0][1]) == self.hosts.intranet:
            self._selecionar(0)

    def _selecionar(self, indice: int) -> None:
        try:
            self._chamar("browser_tabs", {"action": "select", "index": indice})
        except mcp.ErroFerramenta:
            pass


def montar(cfg_abas: list[tuple[str, str]], perfil: str, navegador: str, chave: str | None,
           cfg_projudi: projudi.ConfigProjudi | None, espera_login_s: int) -> Config | None:
    """Config da sessão, ou None sem a etapa de login (a Intranet é sempre a primeira aba)."""
    urls = dict(cfg_abas)
    if ID_LOGIN not in urls:
        return None
    ordem = ordenar(list(urls))
    if cfg_projudi is not None:
        cfg_projudi = replace(cfg_projudi, perfil=perfil, navegador=navegador)
    return Config(tuple((i, urls[i]) for i in ordem), perfil, navegador, chave, cfg_projudi, espera_login_s)
