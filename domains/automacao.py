"""Estado e threads das automações da rotina: observar o login do TJPR e rodar o Projudi.

- `reiniciar` (todo grupo `login`, depois de pegar a trava da abertura): descarta a observação
  anterior (encerra o processo dela) e a automação do Projudi em andamento (mata o processo do
  MCP na hora); login e Projudi voltam a "parado"; a geração da rotina muda.
- `observar_login`: thread que espera a janela do login ficar logada (`domains/login.py`).
- `iniciar_projudi`: uma automação do Projudi por vez (`domains/projudi.py`), e só se a rotina não
  foi reiniciada desde o começo do pedido `demais` (`geracao_rotina`). Se falhar antes de conectar
  ao Chrome (nada do Projudi foi aberto), chama `abrir_normal` (Projudi pelo chrome.exe); depois de
  conectado, nunca (a aba pode já estar aberta).
- `estado`: só leitura, sem efeito colateral. Só palavras e mensagens fixas.

Cada observação e cada automação levam um número de geração: resultado de uma geração antiga é
ignorado.
"""
from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import Any

from domains import login as login_tjpr
from domains import mcp, projudi, unica

log = logging.getLogger("painel.automacao")

ESTADOS_LOGIN = ("parado", "esperando", "feito", "tempo", "indisponivel")
ESTADOS_PROJUDI = ("parado", "andamento", "concluida", "falhou")
INICIADA, OCUPADA, DESCARTADA = "iniciada", "ocupada", "descartada"
SEM_ABRIR = "Não foi possível controlar o Chrome pelo Playwright, e o Projudi também não abriu pelo Chrome. Abra-o pelo atalho."


def _em_fundo(alvo: Callable[[], None]) -> None:
    threading.Thread(target=alvo, daemon=True).start()


class Automacao:
    def __init__(
        self,
        observar: Callable[[int, int, threading.Event], str | None] | None = None,
        observar_disponivel: Callable[[], bool] | None = None,
        executor: Any = None,
        em_fundo: Callable[[Callable[[], None]], None] = _em_fundo,
        criar_unica: Callable[..., Any] | None = None,
    ):
        # Rotina de sessão única (`domains/unica.py`); sem peça indicada, precisa do Node.
        self._criar_unica = criar_unica
        self._unica: Any = None
        self._abertura = "parada"  # parada, conectando ou aberta
        # Sem peça indicada, usa a real, procurada só na hora do uso (os testes trocam no módulo).
        self._observar_padrao = observar is None
        self._observar = observar or (
            lambda janela, espera_s, cancelar, navegador="chrome": login_tjpr.observar(janela, espera_s, cancelar, navegador=navegador)
        )
        self._observar_disponivel = observar_disponivel or (lambda: login_tjpr.disponivel())
        self.executor = executor if executor is not None else projudi.ExecutorProjudi()
        self._em_fundo = em_fundo
        self._trava = threading.Lock()
        self._login = "parado"
        self._geracao_login = 0
        self._cancelar_login: threading.Event | None = None
        self._projudi = "parado"
        self._mensagem = ""
        self._geracao_projudi = 0
        self._cancelar_projudi: projudi.Cancelamento | None = None
        self._projudi_rodando = False
        self._geracao_rotina = 0

    def estado(self) -> dict[str, str]:
        with self._trava:
            return {"login": self._login, "projudi": self._projudi, "projudi_mensagem": self._mensagem, "abertura": self._abertura}

    def geracao_rotina(self) -> int:
        with self._trava:
            return self._geracao_rotina

    def reiniciar(self) -> None:
        with self._trava:
            self._geracao_rotina += 1
            self._geracao_login += 1
            login_antigo, self._cancelar_login = self._cancelar_login, None
            self._login = "parado"
            self._geracao_projudi += 1
            projudi_antigo, self._cancelar_projudi = self._cancelar_projudi, None
            self._projudi = "parado"
            self._mensagem = ""
            unica_antiga, self._unica = self._unica, None
            self._abertura = "parada"
        # Fora da trava: encerrar processos pode levar um instante.
        if login_antigo is not None:
            login_antigo.set()
        if projudi_antigo is not None:
            projudi_antigo.cancelar()
        if unica_antiga is not None:
            unica_antiga.cancelar()

    # --- rotina de sessão única ---

    def unica_disponivel(self) -> bool:
        if self._criar_unica is not None:
            return True
        try:
            return mcp.localizar_node() is not None
        except Exception:  # noqa: BLE001
            return False

    def preparar_unica(self) -> None:
        """Marca "conectando" antes de a janela abrir (a aba de espera consulta este estado)."""
        with self._trava:
            self._abertura = "conectando"

    def desistir_unica(self) -> None:
        """A sessão não abriu a Intranet: o painel segue pela abertura normal."""
        with self._trava:
            antiga, self._unica = self._unica, None
            self._abertura = "parada"
            self._login = "parado"
            self._projudi, self._mensagem = "parado", ""
        if antiga is not None:
            antiga.cancelar()

    def iniciar_unica(self, cfg: unica.Config) -> Any:
        """Começa a sessão numa thread e a devolve. Sessão antiga não muda mais o estado."""
        sessao: Any = None

        def publicar(campo: str, valor: Any) -> None:
            with self._trava:
                if sessao is None or self._unica is not sessao:
                    return
                if campo == "abertura":
                    self._abertura = valor
                elif campo == "login":
                    self._login = valor
                elif campo == "projudi":
                    ok = valor.estado == "concluida"
                    self._projudi, self._mensagem = ("concluida", "") if ok else ("falhou", valor.mensagem)

        sessao = (self._criar_unica or unica.SessaoUnica)(cfg, publicar)
        with self._trava:
            self._unica = sessao
            self._login = "esperando"
        self._em_fundo(sessao.rodar)
        return sessao

    def sessao_unica(self) -> Any:
        with self._trava:
            sessao = self._unica
        return sessao if sessao is not None and sessao.ativa() else None

    def projudi_da_unica(self) -> None:
        """O Projudi passa a "andamento" antes de a sessão começar os passos dele."""
        with self._trava:
            self._projudi, self._mensagem = "andamento", ""

    # --- login ---

    def observar_login(self, janela: int, espera_s: int, navegador: str = "chrome") -> bool:
        """Começa a observar a janela do login. True só se a observação começou."""
        if type(janela) is not int or janela <= 0 or not self._observar_disponivel():
            return False
        with self._trava:
            self._geracao_login += 1
            geracao = self._geracao_login
            if self._cancelar_login is not None:
                self._cancelar_login.set()
            cancelar = threading.Event()
            self._cancelar_login = cancelar
            self._login = "esperando"

        def rodar() -> None:
            try:
                if self._observar_padrao:
                    resultado = self._observar(janela, espera_s, cancelar, navegador)
                else:
                    resultado = self._observar(janela, espera_s, cancelar)
            except Exception:  # noqa: BLE001
                log.warning("Falha ao observar o login do TJPR; use o botão do painel.")
                resultado = "indisponivel"
            with self._trava:
                if geracao != self._geracao_login or cancelar.is_set() or resultado is None:
                    return
                self._login = resultado if resultado in ESTADOS_LOGIN else "indisponivel"
                self._cancelar_login = None

        try:
            self._em_fundo(rodar)
        except Exception:  # noqa: BLE001
            with self._trava:
                if geracao == self._geracao_login:
                    self._login = "parado"
            return False
        return True

    # --- Projudi ---

    def projudi_livre(self) -> bool:
        with self._trava:
            return not self._projudi_rodando

    def projudi_disponivel(self) -> bool:
        return bool(self.executor.disponivel())

    def iniciar_projudi(self, cfg: projudi.ConfigProjudi, abrir_normal: Callable[[], bool], geracao: int | None = None) -> str:
        """Começa a automação do Projudi numa thread.

        Devolve "iniciada"; "ocupada" se já houver uma rodando; "descartada" se a rotina foi
        reiniciada depois de `geracao` (pedido `demais` de uma rotina cancelada).
        """
        with self._trava:
            if geracao is not None and geracao != self._geracao_rotina:
                return DESCARTADA
            if self._projudi_rodando:
                return OCUPADA
            self._projudi_rodando = True
            self._geracao_projudi += 1
            geracao_projudi = self._geracao_projudi
            cancelamento = projudi.Cancelamento()
            self._cancelar_projudi = cancelamento
            self._projudi = "andamento"
            self._mensagem = ""

        def rodar() -> None:
            resultado = projudi.Resultado("falhou", projudi.SEM_CONEXAO, False)
            try:
                resultado = self.executor(cfg, cancelamento)
            except Exception:  # noqa: BLE001
                log.warning("Projudi: falha inesperada na automação.")
            finally:
                with self._trava:
                    self._projudi_rodando = False
            if cancelamento.cancelado():
                return
            mensagem = resultado.mensagem
            if resultado.estado != "concluida" and not resultado.conectou:
                # Não conectou ao Chrome: nada do Projudi abriu. Abre pelo chrome.exe, como antes.
                try:
                    aberto = abrir_normal() is True
                except Exception:  # noqa: BLE001
                    aberto = False
                if not aberto:
                    mensagem = SEM_ABRIR
            with self._trava:
                if geracao_projudi != self._geracao_projudi or cancelamento.cancelado():
                    return
                self._projudi = "concluida" if resultado.estado == "concluida" else "falhou"
                self._mensagem = "" if resultado.estado == "concluida" else mensagem
                self._cancelar_projudi = None

        try:
            self._em_fundo(rodar)
        except Exception:  # noqa: BLE001
            with self._trava:
                self._projudi_rodando = False
                if geracao_projudi == self._geracao_projudi:
                    self._projudi = "parado"
            return OCUPADA
        return INICIADA
