"""Projudi pelo Playwright MCP: abre o Despacho Inicial do órgão julgador, filtra e ordena.

Aprovado pelo usuário em 2026-12-19 (pedido dele): só navegar, filtrar e ordenar, sempre numa aba
nova (`browser_tabs` com `new`), nunca nas abas do usuário. Passos (etapa `projudi` da configuração:
`url`, `orgao_julgador`, `localizador`):
1. Clica em "Magistrados, Servidores" (se já estiver dentro, pula).
2. Clica no link do `orgao_julgador` (sem diferenciar caixa, acento e espaços).
3. No quadro "Despacho Inicial", clica no primeiro número (com ou sem parênteses). Quadro sem
   número = falha; nunca o número de um quadro vizinho.
4. "Tipo de Conclusão" = "Selecione Para Busca"; "Localizador" = `localizador`. Os selects são
   achados pela opção que contêm e pelo rótulo mais próximo; ambiguidade = falha.
5. Clica em "Filtrar".
6. Clica em "Recebimento" até a ordem atual ficar decrescente: o link propõe a PRÓXIMA ordem, então
   o href terminado em 'ASC' quer dizer que a ordem atual é decrescente. Dois cliques e confere;
   no máximo 4 cliques.

Antes de abrir a aba, uma chamada só de conexão (`browser_tabs` com `list`): se ela falhar, nada do
Projudi foi aberto e o painel abre o Projudi pelo chrome.exe. Depois de conectado, qualquer falha
(inclusive ao abrir a aba) não abre outra: a aba pode já estar lá. A automação inteira tem um teto
(`Limites.teto_s`, inclui o "Allow" da extensão); estourou, falhou.

Em cada leitura, a aba tem de estar no host exato do Projudi (e o elemento clicado, num quadro do
mesmo host). Se a tela de login não passar sozinha, para com "O Projudi pediu login". Cada passo
tem tempo limite; na falha, para e deixa a aba onde está. Nunca digita, nunca aperta tecla.

LGPD: a página lida (que traz números de processo e nomes de partes) fica só na memória. Log,
estado e mensagens só têm textos fixos que dizem qual passo falhou.
"""
from __future__ import annotations

import logging
import re
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

from domains import mcp
from domains.snapshot import No, Pagina, host_de, ler, normalizar

log = logging.getLogger("painel.projudi")

ID_PROJUDI = "projudi"
LIMITE_TEXTO = 120
TIPO_CONCLUSAO = "Selecione Para Busca"
ROTULO_TIPO = "tipo de conclusao"
ROTULO_LOCALIZADOR = "localizador"
MAX_CLIQUES_RECEBIMENTO = 4
NIVEIS_QUADRO = 3  # sem tabela: quanto se sobe a partir do título "Despacho Inicial" para achar o número
_NUMERO = re.compile(r"\(?\s*\d{1,6}\s*\)?")
_ORDEM = re.compile(r"'(ASC|DESC)'\s*\)?\s*;?\s*$", re.I)
_ORDEM_CAMPO = re.compile(r"\[\s*['\"]conclusaoSortOrder['\"]\s*\]\s*\.value\s*=\s*['\"](ASC|DESC)['\"]", re.I)
_PAPEIS_TITULO = frozenset({"heading", "columnheader", "rowheader", "caption", "legend"})
_PAPEIS_ACAO = frozenset({"link", "button", "combobox", "listbox", "textbox", "checkbox", "radio"})

# Mensagens fixas (sem conteúdo de página).
PEDIU_LOGIN = "O Projudi pediu login. Faça o login e siga pelo Projudi."
SEM_CONEXAO = "Não foi possível controlar o navegador pelo Playwright (conexão não permitida ou indisponível). O Projudi foi aberto sem o filtro."
SEM_PACOTE = "O Playwright MCP não está baixado neste computador. O Projudi foi aberto sem o filtro."
ABA_INCERTA = "A conexão com o navegador funcionou, mas não foi possível confirmar a aba do Projudi; confira se ela abriu."
TETO = "A automação do Projudi passou do tempo total e parou; a aba ficou onde estava."
SELECAO_DEPOIS = "Passo 5: depois de filtrar, \"Tipo de Conclusão\" ou \"Localizador\" não ficou como escolhido."
SAIU = "A aba saiu do Projudi; a automação parou."
CONEXAO_CAIU = "A conexão com o navegador caiu no passo {n} ({nome}); a aba ficou onde estava."
FALHA_PASSO = "Passo {n} ({nome}) falhou: a tela esperada não apareceu; a aba ficou onde estava."
NOMES_PASSOS = {
    0: "abrir a aba",
    1: "Magistrados, Servidores",
    2: "órgão julgador",
    3: "Despacho Inicial",
    4: "Tipo de Conclusão e Localizador",
    5: "Filtrar",
    6: "ordenar por Recebimento",
}
FALHAS_ESPECIFICAS = {
    "orgao": "Passo 2 (órgão julgador): o órgão configurado não foi achado (ou apareceu mais de uma vez).",
    "despacho": "Passo 3 (Despacho Inicial): nenhum número achado no quadro (ou quadro ambíguo).",
    "tipo": "Passo 4: o select \"Tipo de Conclusão\" não foi achado sem ambiguidade.",
    "localizador": "Passo 4: o localizador configurado não foi achado sem ambiguidade.",
    "selecao": "Passo 4: a opção escolhida não ficou marcada.",
    "filtrar": "Passo 5: o botão \"Filtrar\" não foi achado (ou apareceu mais de uma vez).",
    "recebimento": "Passo 6: o cabeçalho \"Recebimento\" não foi achado ou não mostrou a ordem.",
    "ordem": "Passo 6: a ordem decrescente não apareceu em 4 cliques.",
}


@dataclass(frozen=True)
class Alvo:
    """Onde a automação pode agir. Só os testes de navegador usam outro valor (nunca a API ou a configuração)."""

    esquema: str = "https"
    host: str = "projudi.tjpr.jus.br"
    host_login: str = "sso.tjpr.jus.br"
    hosts_quadro: frozenset[str] = frozenset()


ALVO_REAL = Alvo(hosts_quadro=frozenset({"projudi2.tjpr.jus.br"}))


NAVEGACAO_S = 60  # tempo de navegação do Playwright
FOLGA_S = 30


@dataclass(frozen=True)
class Limites:
    passo_s: float = 30.0
    entrar_s: float = 60.0  # passo 1: inclui a volta do login único
    login_parado_s: float = 15.0  # tela de login por mais que isto = "pediu login"
    mudanca_s: float = 10.0  # espera a página mudar depois de um clique (depois segue pelo conteúdo)
    intervalo_s: float = 1.0
    chamada_s: float = 30.0
    inicio_s: float = 90.0  # npx + initialize
    conexao_s: float = mcp.CDP_TIMEOUT_S + NAVEGACAO_S + FOLGA_S  # 1ª chamada: inclui o "Allow" (cdp-timeout)
    aba_s: float = NAVEGACAO_S + FOLGA_S  # aba nova com navegação
    teto_s: float = 420.0  # a automação inteira, do início ao fim (inclui o "Allow")


TETO_S = int(Limites().teto_s)


@dataclass(frozen=True)
class ConfigProjudi:
    url: str
    orgao_julgador: str
    localizador: str
    tela: str = "principal"
    perfil: str = "Default"
    chave_extensao: str | None = field(default=None, repr=False)
    navegador: str = "chrome"


@dataclass(frozen=True)
class Resultado:
    estado: str  # concluida, falhou ou parado (cancelada)
    mensagem: str = ""
    conectou: bool = False  # False: nada do Projudi foi aberto (o painel pode abrir pelo chrome.exe)


class Falha(Exception):
    def __init__(self, mensagem: str):
        super().__init__(mensagem)
        self.mensagem = mensagem


class Cancelada(Exception):
    pass


class Cancelamento:
    """Cancelamento que age na hora: quem cancela chama `cancelar()`, e as ações registradas
    (ex.: matar o processo do MCP) rodam já, na thread de quem cancelou."""

    def __init__(self) -> None:
        self._feito = threading.Event()
        self._acoes: list[Callable[[], None]] = []
        self._trava = threading.Lock()

    def cancelado(self) -> bool:
        return self._feito.is_set()

    def ao_cancelar(self, acao: Callable[[], None]) -> None:
        with self._trava:
            if not self._feito.is_set():
                self._acoes.append(acao)
                return
        _rodar_sem_erro(acao)

    def cancelar(self) -> None:
        with self._trava:
            if self._feito.is_set():
                return
            self._feito.set()
            acoes, self._acoes = self._acoes, []
        for acao in acoes:
            _rodar_sem_erro(acao)


def _rodar_sem_erro(acao: Callable[[], None]) -> None:
    try:
        acao()
    except Exception:  # noqa: BLE001
        log.warning("Projudi: falha ao encerrar a automação cancelada.")


def _texto_seguro(valor: Any) -> str | None:
    if not isinstance(valor, str):
        return None
    texto = " ".join(valor.split())
    if not texto or len(texto) > LIMITE_TEXTO or any(ord(c) < 32 or ord(c) == 127 for c in valor):
        return None
    return texto


def url_do_alvo(url: Any, alvo: Alvo = ALVO_REAL) -> str | None:
    """A URL só serve se for do esquema e do host exatos do alvo (porta padrão, sem usuário)."""
    if not isinstance(url, str) or len(url) > 2048 or any(c.isspace() or ord(c) < 32 for c in url):
        return None
    try:
        partes = urlsplit(url)
    except ValueError:
        return None
    if partes.scheme != alvo.esquema or host_de(url) != alvo.host:
        return None
    return url


def _navegador_config(valor: Any) -> str:
    return "edge" if isinstance(valor, str) and valor.strip().lower() == "edge" else "chrome"


def config_projudi(
    config: dict[str, Any],
    perfil: str,
    alvo: Alvo = ALVO_REAL,
    navegador: str | None = None,
) -> ConfigProjudi | None:
    """Etapa `projudi` pronta para a automação, ou None (falta campo ou o link não é do Projudi)."""
    etapas = config.get("etapas")
    bruta = next((e for e in etapas if isinstance(e, dict) and e.get("id") == ID_PROJUDI), None) if isinstance(etapas, list) else None
    if bruta is None:
        return None
    url = url_do_alvo(bruta.get("url"), alvo)
    orgao = _texto_seguro(bruta.get("orgao_julgador"))
    localizador = _texto_seguro(bruta.get("localizador"))
    if not url or not orgao or not localizador:
        return None
    tela = bruta.get("tela") if bruta.get("tela") in ("principal", "secundaria") else "principal"
    nav = _navegador_config(config.get("navegador") if navegador is None else navegador)
    return ConfigProjudi(url, orgao, localizador, tela, perfil, mcp.chave_do_navegador(config, nav), nav)


# --- leitura da página (funções puras, testadas com snapshots fictícios) ---


PREFIXO_ENTRAR = "magistrados, servidores"


def links_entrar(pagina: Pagina) -> list[No]:
    """Card/botão/link de entrada "Magistrados, Servidores" (aceita vírgula final e subtítulo)."""
    diretos = [
        n for n in pagina.com_papel("link", "button")
        if normalizar(n.nome).startswith(PREFIXO_ENTRAR)
    ]
    if diretos:
        return diretos
    achados: list[No] = []
    vistos: set[int] = set()
    for n in pagina.nos:
        if not n.texto or not normalizar(n.texto).startswith(PREFIXO_ENTRAR):
            continue
        ancestrais = list(pagina.ancestrais(n))
        if any(a.texto and normalizar(a.texto).startswith(PREFIXO_ENTRAR) for a in ancestrais):
            continue
        alvo = next((a for a in ancestrais if a.papel in ("link", "button")), None)
        if alvo is None:
            clicaveis = [no for no in [n, *ancestrais] if no.ref and "cursor=pointer" in no.marcas]
            alvo = clicaveis[-1] if clicaveis else (n if n.ref else None)
        if alvo is not None and alvo.indice not in vistos:
            vistos.add(alvo.indice)
            achados.append(alvo)
    return achados


def links_com_nome(pagina: Pagina, nome: str) -> list[No]:
    alvo = normalizar(nome)
    return [n for n in pagina.com_papel("link") if normalizar(n.nome) == alvo]


def botoes_com_nome(pagina: Pagina, nome: str) -> list[No]:
    alvo = normalizar(nome)
    return [n for n in pagina.com_papel("button", "link") if normalizar(n.nome) == alvo]


def _ja_no_orgao(pagina: Pagina, orgao: str) -> bool:
    """True só quando a aba já abriu direto na mesa do órgão configurado (sem lista de órgãos)."""
    if not titulos_despacho(pagina) or link_do_orgao(pagina, orgao) is not None:
        return False
    alvo = normalizar(orgao)
    if not alvo:
        return False
    padrao = re.compile(rf"(?<![a-z0-9]){re.escape(alvo)}(?![a-z0-9])")
    return any(
        n.texto and not (n.papel == "option" and not n.selecionado) and padrao.search(normalizar(n.texto))
        for n in pagina.nos
    )


def tem_texto(pagina: Pagina, texto: str) -> bool:
    alvo = normalizar(texto)
    return any(alvo in normalizar(n.texto) for n in pagina.nos if n.texto)


def tem_campo_de_senha(pagina: Pagina) -> bool:
    return any(n.papel == "textbox" and any(p in normalizar(n.nome) for p in ("senha", "password")) for n in pagina.nos)


def _nome_orgao_casa(nome: str, alvo: str) -> bool:
    normalizado = normalizar(nome)
    if normalizado == alvo:
        return True
    return bool(re.fullmatch(rf"{re.escape(alvo)}\s*\(\s*\d+\s*\)", normalizado))


def link_do_orgao(pagina: Pagina, orgao: str) -> No | None | str:
    """Link do órgão (com ou sem contador numérico final); "ambiguo" se houver mais de um."""
    alvo = normalizar(orgao)
    achados = [n for n in pagina.com_papel("link") if _nome_orgao_casa(n.nome, alvo)]
    if len(achados) > 1:
        titulo = next((n for n in pagina.nos if "orgaos julgadores recursais" in normalizar(n.texto)), None)
        if titulo is not None:
            achados = [n for n in achados if n.indice > titulo.indice]
    if len(achados) > 1:
        return "ambiguo"
    return achados[0] if achados else None


def _e_numero(no: No) -> bool:
    return no.papel == "link" and bool(_NUMERO.fullmatch(no.nome.strip()))


def titulos_despacho(pagina: Pagina) -> list[No]:
    """Nós cujo texto é "Despacho Inicial" (o mais interno de cada grupo)."""
    achados = [n for n in pagina.nos if normalizar(n.texto).rstrip(":(").strip() == "despacho inicial"]
    return [n for n in achados if not any(normalizar(d.texto).rstrip(":(").strip() == "despacho inicial" for d in pagina.descendentes(n))]


def _folha_de_texto(pagina: Pagina, no: No) -> bool:
    """Nó com texto próprio e sem filho com texto (ex.: `cell "Normal"`, `link "(7)"`, `text: x`)."""
    return bool(no.texto) and not any(pagina.nos[f].texto for f in no.filhos)


def _parece_titulo(pagina: Pagina, no: No) -> bool:
    """Texto com cara de título de quadro, mesmo em célula ou bloco comum.

    - papel de título (heading, columnheader...);
    - numa linha (row/listitem): a linha só tem esse texto, sem link, select ou botão;
    - fora de linha: nenhum irmão direto é link (um rótulo como "Normal" fica ao lado do número).
    """
    if no.papel in _PAPEIS_TITULO:
        return True
    if no.papel in ("link", "option", "button") or not _folha_de_texto(pagina, no):
        return False
    linha = next((a for a in pagina.ancestrais(no) if a.papel in ("row", "listitem")), None)
    if linha is not None:
        dentro = pagina.descendentes(linha)
        if any(n.papel in _PAPEIS_ACAO for n in dentro):
            return False
        return sum(1 for n in [linha, *dentro] if _folha_de_texto(pagina, n)) == 1
    if no.pai is None:
        return True
    return not any(pagina.nos[f].papel in _PAPEIS_ACAO for f in pagina.nos[no.pai].filhos)


def numero_do_despacho(pagina: Pagina) -> No | None | str:
    """Primeiro link-número do quadro "Despacho Inicial"; None se o quadro não tiver número;
    "ambiguo" se houver mais de um quadro com esse título.

    O quadro é a primeira tabela (table/rowgroup) que contém o título; sem tabela, sobe no máximo
    NIVEIS_QUADRO níveis. Nunca pega número de quadro vizinho: se entre o título e o número houver
    outro texto com cara de título (`_parece_titulo`), não há número no quadro.
    """
    titulos = titulos_despacho(pagina)
    if len(titulos) != 1:
        return "ambiguo" if titulos else None
    titulo = titulos[0]
    ancestrais = list(pagina.ancestrais(titulo))
    celula = next((a for a in ancestrais if a.papel == "cell"), None)
    tabela = next((a for a in ancestrais if a.papel in ("rowgroup", "table")), None)
    celula_propria = celula is not None and (titulo.texto.rstrip().endswith("(") or not _parece_titulo(pagina, titulo))
    if celula is not None and celula_propria:
        blocos = [celula]
    else:
        blocos = [b for b in (celula, tabela) if b is not None] or ancestrais[:NIVEIS_QUADRO]
    for bloco in blocos:
        dentro = pagina.descendentes(bloco)
        numeros = [n for n in dentro if _e_numero(n) and n.indice > titulo.indice]
        if not numeros:
            continue
        numero = numeros[0]
        do_titulo = {titulo.indice, *(d.indice for d in pagina.descendentes(titulo))}
        entre = [n for n in dentro if titulo.indice < n.indice < numero.indice and n.indice not in do_titulo]
        if any(_parece_titulo(pagina, n) for n in entre):
            return None
        return numero
    return None


def _rotulo(pagina: Pagina, caixa: No) -> str:
    """Rótulo de um select: o nome dele ou o texto de rótulo mais próximo antes dele (até 3 textos)."""
    if caixa.nome:
        return normalizar(caixa.nome).rstrip(":").strip()
    ancestrais = {a.indice for a in pagina.ancestrais(caixa)}
    vistos = 0
    for n in reversed(pagina.nos[: caixa.indice]):
        if n.indice in ancestrais or n.papel in ("option", "combobox", "listbox") or pagina.dentro_de_combobox(n) or not n.texto:
            continue
        texto = normalizar(n.texto)
        if texto.endswith(":") or texto in (ROTULO_TIPO, ROTULO_LOCALIZADOR):
            return texto.rstrip(":").strip()
        vistos += 1
        if vistos >= 3:
            break
    return ""


def select_com(pagina: Pagina, opcao: str, rotulo: str) -> tuple[No, No] | None | str:
    """(select, opção) cujo select tem a opção (texto exato, normalizado) e o rótulo pedido.

    None se não houver; "ambiguo" se houver mais de um select ou mais de uma opção igual.
    """
    alvo = normalizar(opcao)
    achados: list[tuple[No, No]] = []
    for caixa in pagina.com_papel("combobox", "listbox"):
        opcoes = [o for o in pagina.opcoes(caixa) if normalizar(o.nome) == alvo]
        if not opcoes:
            continue
        if len(opcoes) > 1:
            return "ambiguo"
        if _rotulo(pagina, caixa) == rotulo:
            achados.append((caixa, opcoes[0]))
    if len(achados) > 1:
        return "ambiguo"
    return achados[0] if achados else None


def link_recebimento(pagina: Pagina) -> No | None | str:
    achados = links_com_nome(pagina, "Recebimento")
    if len(achados) > 1:
        return "ambiguo"
    return achados[0] if achados else None


def ordem_proposta(href: str) -> str | None:
    """'ASC' ou 'DESC' proposto pelo link (em conclusaoSortOrder ou no fim do href)."""
    texto = (href or "").lstrip()
    baixo = texto.lower()
    if not baixo.startswith("javascript:"):
        return None
    if "conclusaosortorder" in baixo:
        if ".submit()" not in baixo:
            return None
        achou = _ORDEM_CAMPO.search(texto)
        return achou.group(1).upper() if achou else None
    achou = _ORDEM.search(texto)
    return achou.group(1).upper() if achou else None


# --- passos ---


class Passos:
    """Os passos 1 a 6 sobre um cliente MCP (`chamar(ferramenta, argumentos, limite_s) -> texto`)."""

    def __init__(
        self,
        chamar: Callable[[str, dict[str, Any], float], str],
        cfg: ConfigProjudi,
        alvo: Alvo = ALVO_REAL,
        cancelada: Callable[[], bool] = lambda: False,
        limites: Limites = Limites(),
        relogio: Callable[[], float] = time.monotonic,
        dormir: Callable[[float], None] = time.sleep,
        prazo: float | None = None,
    ):
        self._chamar = chamar
        self.cfg = cfg
        self.alvo = alvo
        self._cancelada = cancelada
        self.limites = limites
        self._relogio = relogio
        self._dormir = dormir
        self.conectou = False
        self.passo = 0
        self.cliques_recebimento = 0
        self.prazo = prazo  # relógio em que a automação inteira tem de terminar (teto)

    def executar(self) -> None:
        if self.prazo is None:
            self.prazo = self._relogio() + self.limites.teto_s
        self._abrir_aba()
        self.executar_na_aba()

    def executar_na_aba(self) -> None:
        """Passos 1 a 6 na aba atual, que já tem de estar no Projudi."""
        if self.prazo is None:
            self.prazo = self._relogio() + self.limites.teto_s
        self.conectou = True
        if self._passo1_entrar() != "despacho":
            self._passo2_orgao()
        self._passo3_despacho()
        self._passo4_selects()
        self._passo5_filtrar()
        self._passo6_ordenar()

    # --- peças ---

    def _ferramenta(self, nome: str, argumentos: dict[str, Any], limite_s: float | None = None) -> str:
        if self._cancelada():
            raise Cancelada()
        limite = limite_s or self.limites.chamada_s
        if self.prazo is not None:
            restante = self.prazo - self._relogio()
            if restante <= 0:
                raise Falha(TETO)
            limite = min(limite, restante)
        try:
            return self._chamar(nome, argumentos, limite)
        except mcp.ErroFerramenta:
            raise
        except mcp.ErroMcp:
            if self._cancelada():
                raise Cancelada() from None
            if self.prazo is not None and self._relogio() >= self.prazo:
                raise Falha(TETO) from None
            raise Falha(CONEXAO_CAIU.format(n=self.passo, nome=NOMES_PASSOS[self.passo])) from None

    def _falha(self, chave: str | None = None) -> Falha:
        if chave:
            return Falha(FALHAS_ESPECIFICAS[chave])
        return Falha(FALHA_PASSO.format(n=self.passo, nome=NOMES_PASSOS[self.passo]))

    def _no_projudi(self, pagina: Pagina) -> bool:
        return pagina.esquema == self.alvo.esquema and (pagina.host == self.alvo.host or pagina.host in self.alvo.hosts_quadro)

    def _host_quadro_ok(self, base: str) -> bool:
        try:
            esquema = urlsplit(base).scheme
        except ValueError:
            return False
        if esquema != self.alvo.esquema:
            return False
        host = host_de(base)
        return host == self.alvo.host or host in self.alvo.hosts_quadro

    def _olhar(self) -> Pagina:
        try:
            return ler(self._ferramenta("browser_snapshot", {}))
        except mcp.ErroFerramenta as erro:
            if erro.codigo:
                log.warning("Projudi: falha ao ler a página (%s).", erro.codigo)
            return Pagina("", [])  # página trocando no meio da leitura: tenta de novo

    def _clicar(self, no: No) -> None:
        # O elemento tem de estar num documento (aba ou quadro) do próprio Projudi.
        if not no.ref or not self._host_quadro_ok(no.base):
            raise self._falha()
        try:
            self._ferramenta("browser_click", {"target": no.ref})
        except mcp.ErroFerramenta:
            pass  # a tela pode ter mudado no meio; quem chamou confere pelo resultado

    @staticmethod
    def _marca(pagina: Pagina, no: No) -> tuple[str | None, str]:
        """(iframe do nó, assinatura desse iframe) antes de um clique, para saber se ele recarregou."""
        quadro = pagina.quadro(no)
        ref = quadro.ref if quadro is not None else None
        return ref, pagina.assinatura(ref)

    def _esperar(
        self,
        pronto: Callable[[Pagina], Any],
        limite_s: float,
        antes: tuple[str | None, str] | None = None,
        chave: str | None = None,
    ) -> tuple[Pagina, Any]:
        """Lê a página até `pronto` devolver algo (nem None nem False).

        Com `antes` (marca do quadro clicado, ver `_marca`), espera também o quadro mudar, por no
        máximo `mudanca_s`; depois segue só pelo conteúdo. Fora do Projudi por mais que
        `login_parado_s`: "pediu login" (tela de login) ou "saiu". Tempo esgotado: falha do passo
        (`chave` escolhe a mensagem específica).
        """
        inicio = self._relogio()
        fora_desde: float | None = None
        while True:
            pagina = self._olhar()
            agora = self._relogio()
            if pagina.nos and not self._no_projudi(pagina):
                fora_desde = agora if fora_desde is None else fora_desde
                if agora - fora_desde >= self.limites.login_parado_s:
                    raise self._fora(pagina)
            elif pagina.nos:
                fora_desde = None
                if tem_campo_de_senha(pagina) and agora - inicio >= self.limites.login_parado_s:
                    raise Falha(PEDIU_LOGIN)
                if antes is None or pagina.assinatura(antes[0]) != antes[1] or agora - inicio >= self.limites.mudanca_s:
                    resultado = pronto(pagina)
                    if resultado is not None and resultado is not False:
                        return pagina, resultado
            if agora - inicio >= limite_s:
                if pagina.nos and (not self._no_projudi(pagina) or tem_campo_de_senha(pagina)):
                    raise self._fora(pagina)
                raise self._falha(chave)
            self._dormir(self.limites.intervalo_s)

    def _fora(self, pagina: Pagina) -> Falha:
        if pagina.host == self.alvo.host_login or tem_campo_de_senha(pagina):
            return Falha(PEDIU_LOGIN)
        return Falha(SAIU)

    def _unico(self, achado: Any, chave: str) -> Any:
        """Repassa o achado; "ambiguo" vira falha na hora (não chuta)."""
        if isinstance(achado, str):
            raise self._falha(chave)
        return achado

    # --- passos ---

    def _abrir_aba(self) -> None:
        self.passo = 0
        # 1) Só conectar (listar as abas da sessão): falhou aqui, nada do Projudi foi aberto.
        for tentativa in range(2):
            try:
                self._ferramenta("browser_tabs", {"action": "list"}, self.limites.conexao_s)
                break
            except mcp.ErroFerramenta as erro:
                if erro.codigo == "alvo_fechado" and tentativa == 0:
                    log.warning("Projudi: falha ao conectar (%s); tentando mais uma vez.", erro.codigo)
                    if self._cancelada():
                        raise Cancelada() from None
                    self._dormir(1.0)
                    continue
                if erro.codigo:
                    log.warning("Projudi: falha ao conectar (%s).", erro.codigo)
                raise Falha(SEM_CONEXAO) from None
            except Falha as falha:
                raise falha if falha.mensagem == TETO else Falha(SEM_CONEXAO) from None
        self.conectou = True
        # 2) Aba nova. Erro ou tempo esgotado aqui pode ter deixado a aba aberta: não abre outra.
        try:
            self._ferramenta("browser_tabs", {"action": "new", "url": self.cfg.url}, self.limites.aba_s)
        except mcp.ErroFerramenta:
            raise Falha(ABA_INCERTA) from None
        except Falha as falha:
            raise falha if falha.mensagem == TETO else Falha(ABA_INCERTA) from None

    def _passo1_entrar(self) -> str:
        self.passo = 1
        clicou = False

        def pronto(pagina: Pagina):
            nonlocal clicou
            if _ja_no_orgao(pagina, self.cfg.orgao_julgador):
                return "despacho"  # já direto na mesa do órgão configurado
            if link_do_orgao(pagina, self.cfg.orgao_julgador) is not None or tem_texto(pagina, "Órgãos julgadores recursais"):
                return "orgaos"  # já dentro na lista de órgãos
            links = links_entrar(pagina)
            if len(links) > 1:
                raise self._falha()
            if links and not clicou:
                self._clicar(links[0])
                clicou = True
            return None

        _pagina, destino = self._esperar(pronto, self.limites.entrar_s)
        return destino

    def _passo2_orgao(self) -> None:
        self.passo = 2
        pagina, link = self._esperar(
            lambda p: self._unico(link_do_orgao(p, self.cfg.orgao_julgador), "orgao"), self.limites.passo_s, chave="orgao"
        )
        antes = self._marca(pagina, link)
        self._clicar(link)
        self.passo = 3
        self._esperar(lambda p: bool(titulos_despacho(p)), self.limites.passo_s, antes)

    def _passo3_despacho(self) -> None:
        self.passo = 3
        pagina, numero = self._esperar(
            lambda p: self._unico(numero_do_despacho(p), "despacho"), self.limites.passo_s, chave="despacho"
        )
        antes = self._marca(pagina, numero)
        self._clicar(numero)
        self.passo = 4
        self._esperar(lambda p: select_com(p, TIPO_CONCLUSAO, ROTULO_TIPO), self.limites.passo_s, antes, "tipo")

    def _escolher(self, opcao: str, rotulo: str, chave: str) -> None:
        """Escolhe a opção no select do rótulo e confere que ficou marcada (até 3 tentativas)."""
        for _ in range(3):
            _pagina, (caixa, item) = self._esperar(
                lambda p: self._unico(select_com(p, opcao, rotulo), chave), self.limites.passo_s, chave=chave
            )
            if item.selecionado:
                return
            if not caixa.ref or not self._host_quadro_ok(caixa.base):
                raise self._falha(chave)
            try:
                self._ferramenta("browser_select_option", {"target": caixa.ref, "values": [item.nome]})
            except mcp.ErroFerramenta:
                pass
            try:
                self._esperar(lambda p: _marcado(p, opcao, rotulo), self.limites.mudanca_s)
                return
            except Falha as falha:
                if falha.mensagem != self._falha().mensagem:
                    raise  # pediu login ou saiu do Projudi
        raise self._falha("selecao")

    def _passo4_selects(self) -> None:
        self.passo = 4
        self._escolher(TIPO_CONCLUSAO, ROTULO_TIPO, "tipo")
        self._escolher(self.cfg.localizador, ROTULO_LOCALIZADOR, "localizador")

    def _selects_marcados(self, pagina: Pagina) -> bool:
        return _marcado(pagina, TIPO_CONCLUSAO, ROTULO_TIPO) and _marcado(pagina, self.cfg.localizador, ROTULO_LOCALIZADOR)

    def _passo5_filtrar(self) -> None:
        self.passo = 5

        def achar(pagina: Pagina):
            botoes = botoes_com_nome(pagina, "Filtrar")
            if len(botoes) > 1:
                raise self._falha("filtrar")
            return botoes[0] if botoes else None

        pagina, botao = self._esperar(achar, self.limites.passo_s, chave="filtrar")
        # Confere de novo os dois selects logo antes de filtrar (a tela pode ter recarregado).
        if not self._selects_marcados(pagina):
            self._passo4_selects()
            self.passo = 5
            pagina, botao = self._esperar(achar, self.limites.passo_s, chave="filtrar")
            if not self._selects_marcados(pagina):
                raise self._falha("selecao")
        antes = self._marca(pagina, botao)
        self._clicar(botao)
        self.passo = 6
        pagina, _link = self._esperar(self._recebimento, self.limites.passo_s, antes, "recebimento")
        # Depois do filtro: se os selects continuam na tela, têm de estar como escolhidos.
        tipo = select_com(pagina, TIPO_CONCLUSAO, ROTULO_TIPO)
        local = select_com(pagina, self.cfg.localizador, ROTULO_LOCALIZADOR)
        presentes = [par for par in (tipo, local) if isinstance(par, tuple)]
        if any(not item.selecionado for _caixa, item in presentes) or "ambiguo" in (tipo, local):
            raise Falha(SELECAO_DEPOIS)

    def _recebimento(self, pagina: Pagina) -> No | None:
        """Link "Recebimento" com a ordem no href; None se ainda não apareceu."""
        link = self._unico(link_recebimento(pagina), "recebimento")
        return link if link is not None and ordem_proposta(link.url) else None

    def _passo6_ordenar(self) -> None:
        self.passo = 6
        pagina, link = self._esperar(self._recebimento, self.limites.passo_s, chave="recebimento")
        while self.cliques_recebimento < MAX_CLIQUES_RECEBIMENTO:
            if self.cliques_recebimento >= 2 and ordem_proposta(link.url) == "ASC":
                return  # o link propõe ASC: a ordem atual é decrescente (seta para baixo)
            antes_href, (quadro, antes) = link.url, self._marca(pagina, link)
            self._clicar(link)
            self.cliques_recebimento += 1

            def recarregou(p: Pagina, antes_href: str = antes_href, quadro: str | None = quadro, antes: str = antes):
                novo = self._recebimento(p)
                return novo if novo is not None and (novo.url != antes_href or p.assinatura(quadro) != antes) else None

            pagina, link = self._esperar(recarregou, self.limites.passo_s, chave="recebimento")
        if ordem_proposta(link.url) != "ASC":
            raise self._falha("ordem")


def _marcado(pagina: Pagina, opcao: str, rotulo: str) -> bool:
    par = select_com(pagina, opcao, rotulo)
    return isinstance(par, tuple) and par[1].selecionado


# --- execução completa (processo do MCP, pasta temporária, fechamento) ---


class ExecutorProjudi:
    """Roda os passos com um MCP novo. `alvo` e `navegador_de_teste` só mudam nos testes de navegador."""

    def __init__(
        self,
        alvo: Alvo = ALVO_REAL,
        navegador_de_teste: bool = False,
        localizar: Callable[[], tuple[str, str] | None] | None = None,
        criar_cliente: Callable[..., mcp.ClienteMcp] = mcp.ClienteMcp,
        limites: Limites = Limites(),
        relogio: Callable[[], float] = time.monotonic,
    ):
        self.alvo = alvo
        self.navegador_de_teste = navegador_de_teste
        # Sem peça indicada, procura o Node só na hora do uso (os testes trocam no módulo).
        self._localizar = localizar or (lambda: mcp.localizar_node())
        self._criar_cliente = criar_cliente
        self.limites = limites
        self._relogio = relogio

    def disponivel(self) -> bool:
        try:
            return self._localizar() is not None
        except Exception:  # noqa: BLE001
            return False

    def __call__(self, cfg: ConfigProjudi, cancelamento: Cancelamento) -> Resultado:
        prazo = self._relogio() + self.limites.teto_s
        mcp.limpar_pastas_antigas()
        node = self._localizar()
        if node is None:
            return Resultado("falhou", SEM_CONEXAO, False)
        pasta = tempfile.mkdtemp(prefix=mcp.PREFIXO_PASTA)
        cliente = self._criar_cliente(
            mcp.argumentos_mcp(node[0], node[1], cfg.perfil, pasta, self.navegador_de_teste, cfg.navegador),
            mcp.ambiente_mcp(cfg.chave_extensao),
            pasta,
        )
        passos = Passos(cliente.ferramenta, cfg, self.alvo, cancelamento.cancelado, self.limites, self._relogio, prazo=prazo)
        # Rotina nova durante a automação: mata o processo do MCP na hora.
        cancelamento.ao_cancelar(cliente.matar)
        try:
            if cancelamento.cancelado():
                return Resultado("parado", "", False)
            try:
                cliente.iniciar(max(1.0, min(self.limites.inicio_s, prazo - self._relogio())))
            except mcp.ProcessoSaiu:
                # Com --offline, o npx sai na hora se o pacote não estiver no cache.
                if cancelamento.cancelado():
                    return Resultado("parado", "", False)
                log.warning("Projudi: o Playwright MCP não iniciou (pacote fora do cache?).")
                return Resultado("falhou", SEM_PACOTE, False)
            if cancelamento.cancelado():  # cancelado enquanto o processo subia
                return Resultado("parado", "", False)
            passos.executar()
            log.info("Projudi: Despacho Inicial filtrado e ordenado.")
            return Resultado("concluida", "", True)
        except Cancelada:
            return Resultado("parado", "", passos.conectou)
        except Falha as falha:
            if cancelamento.cancelado():
                return Resultado("parado", "", passos.conectou)
            log.warning("Projudi: a automação parou no passo %d.", passos.passo)
            return Resultado("falhou", falha.mensagem, passos.conectou)
        except Exception:  # noqa: BLE001 - qualquer outra falha: mensagem fixa, sem detalhe
            if cancelamento.cancelado():
                return Resultado("parado", "", passos.conectou)
            log.warning("Projudi: falha inesperada no passo %d.", passos.passo)
            mensagem = SEM_CONEXAO if not passos.conectou else FALHA_PASSO.format(n=passos.passo, nome=NOMES_PASSOS[passos.passo])
            return Resultado("falhou", mensagem, passos.conectou)
        finally:
            try:
                cliente.fechar()
            except Exception:  # noqa: BLE001
                log.warning("Projudi: não foi possível fechar o Playwright MCP.")
            if not mcp.apagar_pasta(pasta):
                log.warning("Projudi: a pasta temporária da automação não pôde ser apagada agora.")
