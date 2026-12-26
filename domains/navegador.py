"""Abertura real dos links da rotina no Chrome do usuário.

Regras (CLAUDE.md, "Sistemas externos" e "LGPD"):
- Só abre páginas: nunca digita, envia nem altera nada. Exceções aprovadas pelo usuário em 2026-12-19:
  - apertar uma vez o botão ENTRAR do login do TJPR na janela que o grupo `login` acabou de abrir
    (ver `domains/entrar.py` e `scripts/clicar-entrar.ps1`);
  - observar essa mesma janela, só lendo o endereço, até a Intranet abrir logada
    (`domains/login.py` e `scripts/esperar-login.ps1`; espera de `espera_login_minutos`, 1 a 30, padrão 5);
  - no grupo `demais`, rodar no Projudi, numa aba nova, os passos de navegar, filtrar e ordenar de
    `domains/projudi.py` (Playwright MCP com a extensão do Chrome). Nesse caso a aba do Projudi não é
    aberta pelo chrome.exe; a automação começa depois de abertas as janelas (a principal por
    último, para a aba cair nela). Se a automação falhar antes de conectar ao Chrome, o Projudi é
    aberto pelo chrome.exe, como antes; depois de conectada, nunca (a aba pode já estar aberta).
    Uma automação do Projudi por vez, com teto de `projudi.TETO_S` segundos (`projudi_teto_s`).
  - um grupo `login` descarta a rotina anterior (observação e automação), mas só depois de pegar a
    trava da abertura: pedido recusado com 409 não descarta nada. Um `demais` de rotina reiniciada
    no meio do pedido não começa o Projudi.
- As URLs vêm só de `config/acessos.local.json`, pelo `id` da etapa; nunca do pedido. Só `https://`
  (e, para a automação, só o host exato do Projudi).
- O Chrome é chamado com lista de argumentos (sem shell).
- Nada de URL, usuário, e-mail ou conteúdo de página em log, resposta ou mensagem de erro.
- Com `PAINEL_SEM_ABRIR=1`, nada é aberto, observado nem automatizado: só se registra quantas
  janelas e abas seriam abertas.
"""
from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import sys
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from domains import entrar as entrar_tjpr
from domains import janelas
from domains import login as login_tjpr
from domains import mcp, projudi, unica
from core.config import HOST, PORTA
from domains.etapas import item_publico

log = logging.getLogger("painel.navegador")

GRUPOS = ("login", "demais")
ID_LOGIN = "tjpr-login"
VARIAVEL_NAVEGADOR = "PAINEL_NAVEGADOR"
NAVEGADOR_PADRAO = "chrome"
NAVEGADORES = ("chrome", "edge")
_CAMINHOS_NAVEGADORES: dict[str, tuple[str, ...]] = {
    "chrome": ("Google", "Chrome", "Application", "chrome.exe"),
    "edge": ("Microsoft", "Edge", "Application", "msedge.exe"),
}
_NOMES_NAVEGADORES: dict[str, str] = {"chrome": "Chrome", "edge": "Edge"}
PERFIL_PADRAO = "Default"
# Começa com letra ou número (nunca "-", que viraria opção do Chrome); até 40 caracteres.
_PERFIL_VALIDO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _-]{0,39}$")
LIMITE_URL = 4096
# Aba de espera (do próprio painel) que abre a janela nova da rotina e se fecha sozinha.
URL_ESPERA = f"http://{HOST}:{PORTA}/abrindo.html"
ESPERA_TRAVA_S = 2.0  # quanto um segundo pedido espera a rotina em andamento antes de desistir


class ErroAbertura(Exception):
    """Erro com mensagem curta e segura para o usuário (sem dado pessoal)."""

    status = 500

    def __init__(self, mensagem: str):
        super().__init__(mensagem)
        self.mensagem = mensagem


class SemConfiguracao(ErroAbertura):
    status = 409


class RotinaEmAndamento(ErroAbertura):
    status = 409


class ChromeNaoEncontrado(ErroAbertura):
    status = 500


@dataclass(frozen=True)
class Aba:
    id: str
    nome: str
    tela: str
    url: str

    def publica(self) -> dict[str, str]:
        return {"id": self.id, "nome": self.nome, "tela": self.tela}


@dataclass(frozen=True)
class Janela:
    tela: str
    abas: tuple[Aba, ...]


@dataclass(frozen=True)
class Plano:
    perfil: str
    janelas: tuple[Janela, ...]
    abas: tuple[Aba, ...]  # na ordem da configuração
    entrar: bool = False  # apertar ENTRAR na janela aberta (só no grupo `login`)
    navegador: str = NAVEGADOR_PADRAO

    def sem(self, ident: str) -> "Plano":
        """O mesmo plano sem a aba `ident`; janela que fica vazia sai do plano."""
        janelas_restantes = tuple(
            Janela(j.tela, tuple(a for a in j.abas if a.id != ident)) for j in self.janelas
        )
        return Plano(
            self.perfil,
            tuple(j for j in janelas_restantes if j.abas),
            tuple(a for a in self.abas if a.id != ident),
            self.entrar,
            self.navegador,
        )


@dataclass(frozen=True)
class Abertura:
    entrar: bool = False  # o ENTRAR do login foi acionado
    janela: int | None = None  # janela nova do login (só no grupo `login`), para observar


def url_segura(url: Any) -> str | None:
    """Aceita só https com host, sem espaço nem caractere de controle."""
    if not isinstance(url, str) or not url or len(url) > LIMITE_URL:
        return None
    if any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in url):
        return None
    try:
        partes = urlsplit(url)
    except ValueError:
        return None
    if partes.scheme != "https" or not partes.hostname or not url.startswith("https://"):
        return None
    return url


def navegador_seguro(valor: Any) -> str:
    """Aceita "chrome" ou "edge" (sem diferenciar maiúsculas); outro valor vira "chrome"."""
    if isinstance(valor, str):
        limpo = valor.strip().lower()
        if limpo in NAVEGADORES:
            return limpo
    return NAVEGADOR_PADRAO


def navegador_resolvido(config: Mapping[str, Any], ambiente: Mapping[str, str] | None = None) -> str:
    """Resolve o navegador: `PAINEL_NAVEGADOR` válido tem prioridade sobre `config['navegador']`."""
    ambiente = os.environ if ambiente is None else ambiente
    do_ambiente = ambiente.get(VARIAVEL_NAVEGADOR)
    if isinstance(do_ambiente, str) and do_ambiente.strip().lower() in NAVEGADORES:
        return do_ambiente.strip().lower()
    return navegador_seguro(config.get("navegador"))


def perfil_seguro(valor: Any) -> str:
    # fullmatch: o "$" do re.match aceitaria uma quebra de linha no fim.
    return valor if isinstance(valor, str) and _PERFIL_VALIDO.fullmatch(valor) else PERFIL_PADRAO


def ler_config(caminho: Path) -> dict[str, Any]:
    try:
        texto = caminho.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise SemConfiguracao("Configuração local não encontrada. Crie config/acessos.local.json.") from None
    except (OSError, UnicodeDecodeError):
        raise SemConfiguracao("Não foi possível ler config/acessos.local.json.") from None
    try:
        config = json.loads(texto)
    except ValueError:
        config = None
    if not isinstance(config, dict):
        # Sem detalhe do erro: a mensagem do JSON poderia trazer um trecho do arquivo.
        raise SemConfiguracao("Configuração local inválida. Confira o JSON de config/acessos.local.json.")
    return config


def _abas_da_config(config: Mapping[str, Any]) -> list[Aba]:
    """Etapas com id, nome e link https válidos, na ordem do arquivo, sem id repetido."""
    etapas = config.get("etapas")
    abas: list[Aba] = []
    vistos: set[str] = set()
    for bruta in etapas if isinstance(etapas, list) else []:
        publico = item_publico(bruta)
        if publico is None or publico["id"] in vistos:
            continue
        vistos.add(publico["id"])
        url = url_segura(bruta.get("url"))
        if url is not None:
            abas.append(Aba(publico["id"], publico["nome"], publico["tela"], url))
    return abas


def planejar(config: Mapping[str, Any], grupo: str, monitores: int = 2) -> Plano:
    """Quais janelas e abas abrir. `login`: só a etapa tjpr-login. `demais`: o resto, uma janela por
    tela; com 1 monitor, tudo numa janela só, na ordem de `unica.ORDEM`."""
    abas = _abas_da_config(config)
    perfil = perfil_seguro(config.get("perfil_chrome"))
    navegador = navegador_resolvido(config)
    if grupo == "login":
        login = [aba for aba in abas if aba.id == ID_LOGIN]
        if not login:
            raise SemConfiguracao("A etapa de login do TJPR não está configurada com um link https.")
        return Plano(perfil, (Janela(login[0].tela, (login[0],)),), (login[0],), entrar=True, navegador=navegador)
    demais = [aba for aba in abas if aba.id != ID_LOGIN]
    if not demais:
        raise SemConfiguracao("Nenhuma outra etapa está configurada com um link https.")
    if monitores == 1:
        ordem = unica.ordenar([a.id for a in demais])
        demais.sort(key=lambda a: ordem.index(a.id))
        return Plano(perfil, (Janela("principal", tuple(demais)),), tuple(demais), navegador=navegador)
    por_tela = [Janela(tela, tuple(a for a in demais if a.tela == tela)) for tela in ("principal", "secundaria")]
    return Plano(perfil, tuple(j for j in por_tela if j.abas), tuple(demais), navegador=navegador)


def argumentos_chrome(chrome: str, perfil: str, urls: Sequence[str]) -> list[str]:
    return [chrome, f"--profile-directory={perfil}", "--new-window", *urls]


def localizar_navegador(navegador: str = NAVEGADOR_PADRAO, ambiente: Mapping[str, str] | None = None) -> str | None:
    """Procura chrome.exe ou msedge.exe em %ProgramFiles%, %ProgramW6432%, %ProgramFiles(x86)% e %LOCALAPPDATA%."""
    ambiente = os.environ if ambiente is None else ambiente
    relativo = _CAMINHOS_NAVEGADORES[navegador_seguro(navegador)]
    bases = [ambiente.get(n) for n in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)", "LOCALAPPDATA")]
    for base in filter(None, bases):
        candidato = Path(base).joinpath(*relativo)
        if candidato.is_file():
            return str(candidato)
    return None


def localizar_chrome(ambiente: Mapping[str, str] | None = None) -> str | None:
    """Procura o chrome.exe em %ProgramFiles%, %ProgramW6432%, %ProgramFiles(x86)% e %LOCALAPPDATA%."""
    return localizar_navegador("chrome", ambiente)


def _popen_destacado(argumentos: list[str]) -> None:
    opcoes: dict[str, Any] = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "close_fds": True}
    if sys.platform == "win32":
        # Sem console e fora do grupo do servidor: fechar o painel não fecha o Chrome.
        opcoes["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(argumentos, **opcoes)  # noqa: S603 - lista de argumentos, sem shell


class LancadorChrome:
    """Abre o plano no Chrome. As peças do sistema podem ser trocadas nos testes."""

    def __init__(
        self,
        localizar: Callable[[], str | None] = localizar_chrome,
        popen: Callable[[list[str]], None] = _popen_destacado,
        monitor_secundario: Callable[[], janelas.Area | None] = janelas.area_monitor_secundario,
        janelas_chrome: Callable[[str], set[int]] = janelas.janelas_do_chrome,
        esperar_nova: Callable[[str, set[int]], int | None] = janelas.esperar_janela_nova,
        mover: Callable[[int, janelas.Area], bool] = janelas.mover_e_maximizar,
        apertar_entrar: Callable[[int], bool] = entrar_tjpr.apertar_entrar,
        espera_trava_s: float = ESPERA_TRAVA_S,
    ):
        self.localizar = localizar
        self.popen = popen
        self.monitor_secundario = monitor_secundario
        self.janelas_chrome = janelas_chrome
        self.esperar_nova = esperar_nova
        self.mover = mover
        self.apertar_entrar = apertar_entrar
        self.espera_trava_s = espera_trava_s
        self._trava = threading.Lock()

    def abrir(self, plano: Plano, monitores: int) -> bool:
        """Abre as janelas do plano. Devolve True só se o ENTRAR do login foi acionado."""
        return self.abrir_detalhado(plano, monitores).entrar

    def abrir_detalhado(self, plano: Plano, monitores: int, ao_travar: Callable[[], None] | None = None) -> Abertura:
        """Abre as janelas do plano e diz se o ENTRAR foi acionado e qual é a janela nova do login.

        `ao_travar` roda só depois de pegar a trava (pedido recusado com 409 não chega a chamá-lo).
        """
        nav = navegador_seguro(plano.navegador)
        nome = _NOMES_NAVEGADORES[nav]
        chrome = localizar_navegador(nav) if self.localizar is localizar_chrome else self.localizar()
        if not chrome:
            raise ChromeNaoEncontrado(f"{nome} não encontrado neste computador.")
        # Dois cliques seguidos não misturam as janelas. Sem esperar para sempre: se a rotina
        # anterior ficar presa, o pedido novo recebe 409 em vez de prender outra thread.
        if not self._trava.acquire(timeout=self.espera_trava_s):
            raise RotinaEmAndamento("Rotina já em andamento.")
        try:
            if ao_travar is not None:
                try:
                    ao_travar()
                except Exception:  # noqa: BLE001
                    log.warning("Não foi possível descartar a rotina anterior.")
            return self._abrir_janelas(chrome, plano, monitores)
        finally:
            self._trava.release()

    def abrir_unica(self, plano: Plano, iniciar: Callable[[], Any], ao_travar: Callable[[], None],
                    desistir: Callable[[], None]) -> tuple[Abertura, Any]:
        """Janela nova para a rotina de sessão única e ENTRAR só nela. Devolve (abertura, sessão).

        Se a sessão não abrir a Intranet, abre o login pelo navegador, como antes (sessão None).
        """
        nav = navegador_seguro(plano.navegador)
        nome = _NOMES_NAVEGADORES[nav]
        chrome = localizar_navegador(nav) if self.localizar is localizar_chrome else self.localizar()
        if not chrome:
            raise ChromeNaoEncontrado(f"{nome} não encontrado neste computador.")
        if not self._trava.acquire(timeout=self.espera_trava_s):
            raise RotinaEmAndamento("Rotina já em andamento.")
        try:
            ao_travar()
            antes = self._janelas_antes(chrome)
            try:
                self.popen(argumentos_chrome(chrome, plano.perfil, [URL_ESPERA]))
            except OSError:
                desistir()
                raise ErroAbertura(f"Não foi possível abrir o {nome}.") from None
            # A conexão da extensão abre na última janela usada: espera a nova aparecer.
            nova = self._achar_nova(chrome, antes) if antes is not None else None
            sessao = iniciar()
            if sessao.esperar_intranet():
                return Abertura(self._apertar(nova, plano.navegador), nova), sessao
            desistir()
            return self._abrir_janelas(chrome, plano, 1), None
        finally:
            self._trava.release()

    def _abrir_janelas(self, chrome: str, plano: Plano, monitores: int) -> Abertura:
        nome = _NOMES_NAVEGADORES[navegador_seguro(plano.navegador)]
        area = self._segundo_monitor() if monitores == 2 else None
        acionado = False
        janela_login: int | None = None
        # A secundária abre antes: assim a janela nova achada é ela, e a principal fica na frente.
        for janela in sorted(plano.janelas, key=lambda j: j.tela != "secundaria"):
            mover = area is not None and janela.tela == "secundaria"
            # ENTRAR só na janela que este pedido abriu, achada pela diferença antes/depois.
            antes = self._janelas_antes(chrome) if mover or plano.entrar else None
            try:
                self.popen(argumentos_chrome(chrome, plano.perfil, [aba.url for aba in janela.abas]))
            except OSError:
                raise ErroAbertura(f"Não foi possível abrir o {nome}.") from None
            if antes is None:
                continue
            nova = self._achar_nova(chrome, antes)
            if mover:
                self._mover(nova, area)
            if plano.entrar and janela_login is None:
                janela_login = nova
                acionado = self._apertar(nova, plano.navegador)
        return Abertura(acionado, janela_login)

    # Achar e mover janela e apertar ENTRAR são extras: erro do Win32 (ctypes) ou do UI Automation
    # nunca impede abrir as páginas. Os avisos de log não têm URL, título nem identificador de janela.

    def _segundo_monitor(self) -> janelas.Area | None:
        try:
            return self.monitor_secundario()
        except Exception:  # noqa: BLE001
            log.warning("Não foi possível consultar os monitores; tudo abre no monitor principal.")
            return None

    def _janelas_antes(self, chrome: str) -> set[int] | None:
        try:
            return set(self.janelas_chrome(chrome))
        except Exception:  # noqa: BLE001
            log.warning("Não foi possível listar as janelas do Chrome; a janela nova não será movida nem terá o ENTRAR apertado.")
            return None

    def _achar_nova(self, chrome: str, antes: set[int]) -> int | None:
        try:
            nova = self.esperar_nova(chrome, antes)
        except Exception:  # noqa: BLE001
            log.warning("Falha ao achar a janela nova do Chrome; ela fica onde o Chrome abriu.")
            return None
        if nova is None:
            log.warning("Janela nova do Chrome não encontrada (ou mais de uma); ela não será movida nem terá o ENTRAR apertado.")
        return nova

    def _mover(self, nova: int | None, area: janelas.Area) -> None:
        if nova is None:
            return
        try:
            movida = self.mover(nova, area)
        except Exception:  # noqa: BLE001
            log.warning("Falha ao mover a janela da tela secundária; ela fica onde o Chrome abriu.")
            return
        if not movida:
            log.warning("Janela da tela secundária não foi movida para o segundo monitor.")

    def _apertar(self, nova: int | None, navegador: str = NAVEGADOR_PADRAO) -> bool:
        if nova is None:
            return False
        try:
            if self.apertar_entrar is entrar_tjpr.apertar_entrar:
                return self.apertar_entrar(nova, navegador=navegador) is True
            return self.apertar_entrar(nova) is True
        except Exception:  # noqa: BLE001
            log.warning("Falha ao apertar ENTRAR; faça o login na janela aberta.")
            return False


def espera_login_s(config: Mapping[str, Any]) -> int:
    return login_tjpr.espera_minutos(config.get("espera_login_minutos")) * 60


TENTATIVAS_ABRIR_NORMAL = 5


def _abrir_projudi_normal(lancador: LancadorChrome, plano: Plano, monitores: int) -> bool:
    """Abre só a aba do Projudi pelo chrome.exe (quando a automação não conseguiu abrir a aba)."""
    for _ in range(TENTATIVAS_ABRIR_NORMAL):
        try:
            lancador.abrir(plano, monitores)
            return True
        except RotinaEmAndamento:
            continue  # outra abertura em andamento: tenta de novo (cada tentativa espera a trava)
        except ErroAbertura:
            break
    log.warning("Não foi possível abrir o Projudi pelo Chrome.")
    return False


def abrir(
    config_local: Path,
    grupo: str,
    monitores: int,
    lancador: LancadorChrome,
    simular: bool,
    automacao: Any = None,
) -> dict[str, Any]:
    """Abre o grupo pedido e devolve só id, nome e tela do que foi aberto, se o ENTRAR foi acionado
    e se a observação do login (`login`) ou a automação do Projudi (`demais`) começou."""
    config = ler_config(config_local)
    plano = planejar(config, grupo, monitores)
    total_abas = len(plano.abas)
    resposta: dict[str, Any] = {"abertas": [aba.publica() for aba in plano.abas], "simulado": simular, "entrar": False}
    # Rotina nova (login) zera as automações; o reinício só vale depois de pegar a trava da abertura.
    reiniciar = automacao.reiniciar if automacao is not None and grupo == "login" else None
    # `demais`: lembra a geração da rotina agora; se ela for reiniciada no meio, o Projudi não começa.
    geracao = automacao.geracao_rotina() if automacao is not None and grupo == "demais" else None
    if grupo == "login":
        resposta.update(detecta_login=False, espera_s=espera_login_s(config))
    else:
        resposta.update(projudi_automatico=False, projudi_teto_s=projudi.TETO_S)
    if simular:
        # Nada é aberto, clicado, observado nem automatizado (só o estado volta a "parado").
        if reiniciar is not None:
            reiniciar()
        log.warning("Simulação (PAINEL_SEM_ABRIR=1): %d janela(s) e %d aba(s) seriam abertas.", len(plano.janelas), total_abas)
        return resposta
    if grupo == "login":
        cfg_unica = _config_unica(config, monitores, automacao)
        if cfg_unica is not None:
            def comecar() -> None:
                automacao.reiniciar()
                automacao.preparar_unica()

            abertura, sessao = lancador.abrir_unica(
                plano, lambda: automacao.iniciar_unica(cfg_unica), comecar, automacao.desistir_unica
            )
            if sessao is not None:
                resposta.update(entrar=abertura.entrar is True, detecta_login=True)
                log.info("Intranet aberta no grupo da rotina.")
                return resposta
        else:
            abertura = lancador.abrir_detalhado(plano, monitores, ao_travar=reiniciar)
        resposta["entrar"] = abertura.entrar is True
        if automacao is not None and abertura.janela is not None:
            if plano.navegador == NAVEGADOR_PADRAO:
                resposta["detecta_login"] = automacao.observar_login(abertura.janela, resposta["espera_s"]) is True
            else:
                resposta["detecta_login"] = automacao.observar_login(abertura.janela, resposta["espera_s"], plano.navegador) is True
        log.info("Abertas %d janela(s) e %d aba(s).", len(plano.janelas), total_abas)
        return resposta
    sessao = automacao.sessao_unica() if automacao is not None else None
    if sessao is not None:
        automatico = sessao.cfg.projudi is not None
        if automatico:
            automacao.projudi_da_unica()
        if sessao.abrir_demais():
            abertas = [a.publica() for a in plano.abas if a.id in sessao.abertas]
            resposta.update(
                abertas=abertas, unica=True, pendencias=dict(sessao.pendencias),
                projudi_automatico=automatico and projudi.ID_PROJUDI in sessao.abertas,
            )
            log.info("Abertas %d aba(s) no grupo da rotina.", len(sessao.abertas))
            return resposta
        automacao.desistir_unica()
    cfg = _projudi_automatico(config, plano, automacao)
    plano_chrome = plano.sem(projudi.ID_PROJUDI) if cfg is not None else plano
    if plano_chrome.janelas:
        # A secundária abre antes e a principal por último: a aba do Playwright cai na principal.
        lancador.abrir(plano_chrome, monitores)
    if cfg is not None:
        aba = next(a for a in plano.abas if a.id == projudi.ID_PROJUDI)
        plano_projudi = Plano(plano.perfil, (Janela(aba.tela, (aba,)),), (aba,), navegador=plano.navegador)
        situacao = automacao.iniciar_projudi(cfg, lambda: _abrir_projudi_normal(lancador, plano_projudi, monitores), geracao)
        if situacao == "iniciada":
            resposta["projudi_automatico"] = True
        elif situacao == "ocupada":
            # Outra automação começou no meio tempo: o Projudi abre pelo chrome.exe, como antes.
            lancador.abrir(plano_projudi, monitores)
        # "descartada": a rotina foi reiniciada durante este pedido; o Projudi não abre.
    log.info("Abertas %d janela(s) e %d aba(s).", len(plano.janelas), total_abas)
    return resposta


def _config_unica(config: Mapping[str, Any], monitores: int, automacao: Any) -> unica.Config | None:
    """Configuração da rotina de sessão única; None se ela não vale agora (2 monitores, sem Node)."""
    if monitores != 1 or automacao is None or not automacao.unica_disponivel():
        return None
    perfil = perfil_seguro(config.get("perfil_chrome"))
    navegador = navegador_resolvido(config)
    return unica.montar(
        [(a.id, a.url) for a in _abas_da_config(config)], perfil, navegador,
        mcp.chave_do_navegador(config, navegador),
        projudi.config_projudi(dict(config), perfil, navegador=navegador), espera_login_s(config),
    )


def _projudi_automatico(config: Mapping[str, Any], plano: Plano, automacao: Any) -> projudi.ConfigProjudi | None:
    """Configuração da automação do Projudi, se ela puder rodar agora; senão None (abre como antes)."""
    if automacao is None or not any(a.id == projudi.ID_PROJUDI for a in plano.abas):
        return None
    cfg = projudi.config_projudi(dict(config), plano.perfil, navegador=plano.navegador)
    if cfg is None or not automacao.projudi_livre() or not automacao.projudi_disponivel():
        return None
    return cfg


def simulacao_ligada() -> bool:
    return os.environ.get("PAINEL_SEM_ABRIR") == "1"
