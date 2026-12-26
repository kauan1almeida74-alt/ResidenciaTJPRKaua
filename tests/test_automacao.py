"""Estado e threads das automações (login do TJPR e Projudi), com peças FALSAS e threads de verdade."""
import threading
import time

import pytest

from domains import projudi
from domains.automacao import DESCARTADA, INICIADA, OCUPADA, SEM_ABRIR, Automacao
from tests.conftest import ExecutorFalso

CFG = projudi.ConfigProjudi("https://projudi.tjpr.jus.br/projudi/", "10ª CÂMARA CÍVEL", "SERVIDOR FICTICIO A")


def _ate(condicao, limite_s: float = 3.0) -> None:
    fim = time.monotonic() + limite_s
    while not condicao():
        assert time.monotonic() < fim, "tempo esgotado no teste"
        time.sleep(0.01)


class ObservadorPreso:
    """Observação falsa que só responde quando o teste solta."""

    def __init__(self):
        self.soltar = threading.Event()
        self.resposta = "feito"
        self.chamadas: list[tuple[int, int, threading.Event]] = []

    def __call__(self, janela, espera_s, cancelar):
        self.chamadas.append((janela, espera_s, cancelar))
        while not self.soltar.wait(0.01):
            if cancelar.is_set():
                return None
        return self.resposta


class ExecutorPreso(ExecutorFalso):
    """Executor falso que fica rodando até o teste soltar; registra um "processo" a matar ao cancelar."""

    def __init__(self, resultado=None):
        super().__init__(resultado=resultado)
        self.soltar = threading.Event()
        self.cancelou = threading.Event()
        self.processo_morto = threading.Event()
        self.registrou = threading.Event()

    def __call__(self, cfg, cancelamento):
        self.execucoes.append(cfg)
        cancelamento.ao_cancelar(self.processo_morto.set)
        self.registrou.set()
        while not self.soltar.wait(0.01):
            if cancelamento.cancelado():
                self.cancelou.set()
                return projudi.Resultado("parado", "", True)
        return self.resultado


def test_estado_inicial():
    assert Automacao(executor=ExecutorFalso()).estado() == {"login": "parado", "projudi": "parado", "projudi_mensagem": "", "abertura": "parada"}


def test_login_esperando_e_depois_feito():
    obs = ObservadorPreso()
    auto = Automacao(observar=obs, observar_disponivel=lambda: True, executor=ExecutorFalso())
    assert auto.observar_login(4242, 300) is True
    assert auto.estado()["login"] == "esperando"
    _ate(lambda: obs.chamadas)
    assert obs.chamadas[0][:2] == (4242, 300)
    obs.soltar.set()
    _ate(lambda: auto.estado()["login"] == "feito")


@pytest.mark.parametrize("resposta, esperado", [("tempo", "tempo"), ("indisponivel", "indisponivel"), ("estranho", "indisponivel")])
def test_login_outros_resultados(resposta, esperado):
    obs = ObservadorPreso()
    obs.resposta = resposta
    obs.soltar.set()
    auto = Automacao(observar=obs, observar_disponivel=lambda: True, executor=ExecutorFalso())
    auto.observar_login(4242, 300)
    _ate(lambda: auto.estado()["login"] == esperado)


def test_login_com_erro_vira_indisponivel():
    def falhar(*_a):
        raise OSError("falha fictícia")

    auto = Automacao(observar=falhar, observar_disponivel=lambda: True, executor=ExecutorFalso())
    auto.observar_login(4242, 300)
    _ate(lambda: auto.estado()["login"] == "indisponivel")


@pytest.mark.parametrize("janela", [0, -1, None, "4242", True])
def test_login_sem_janela_valida_nao_observa(janela):
    obs = ObservadorPreso()
    auto = Automacao(observar=obs, observar_disponivel=lambda: True, executor=ExecutorFalso())
    assert auto.observar_login(janela, 300) is False
    assert auto.estado()["login"] == "parado" and obs.chamadas == []


def test_login_sem_windows_nao_observa():
    obs = ObservadorPreso()
    auto = Automacao(observar=obs, observar_disponivel=lambda: False, executor=ExecutorFalso())
    assert auto.observar_login(4242, 300) is False
    assert obs.chamadas == []


def test_rotina_nova_descarta_a_observacao_anterior():
    obs = ObservadorPreso()
    auto = Automacao(observar=obs, observar_disponivel=lambda: True, executor=ExecutorFalso())
    auto.observar_login(1, 300)
    _ate(lambda: len(obs.chamadas) == 1)
    auto.reiniciar()
    assert obs.chamadas[0][2].is_set()  # a observação antiga recebe o cancelamento (encerra o processo)
    assert auto.estado()["login"] == "parado"
    auto.observar_login(2, 300)
    _ate(lambda: len(obs.chamadas) == 2)
    assert auto.estado()["login"] == "esperando"
    obs.soltar.set()
    _ate(lambda: auto.estado()["login"] == "feito")


def test_segunda_observacao_cancela_a_primeira():
    obs = ObservadorPreso()
    auto = Automacao(observar=obs, observar_disponivel=lambda: True, executor=ExecutorFalso())
    auto.observar_login(1, 300)
    auto.observar_login(2, 300)
    _ate(lambda: len(obs.chamadas) == 2)
    primeira = next(c for c in obs.chamadas if c[0] == 1)
    assert primeira[2].is_set()


def test_projudi_andamento_e_concluida():
    executor = ExecutorPreso()
    auto = Automacao(executor=executor)
    abertos = []
    assert auto.iniciar_projudi(CFG, lambda: abertos.append(1) or True) == INICIADA
    assert auto.estado()["projudi"] == "andamento"
    executor.soltar.set()
    _ate(lambda: auto.estado()["projudi"] == "concluida")
    assert auto.estado()["projudi_mensagem"] == "" and abertos == []
    assert executor.execucoes == [CFG]


def test_uma_automacao_do_projudi_por_vez():
    executor = ExecutorPreso()
    auto = Automacao(executor=executor)
    assert auto.iniciar_projudi(CFG, lambda: True) == INICIADA
    assert auto.projudi_livre() is False
    assert auto.iniciar_projudi(CFG, lambda: True) == OCUPADA
    executor.soltar.set()
    _ate(auto.projudi_livre)
    assert len(executor.execucoes) == 1


def test_falha_antes_de_conectar_abre_o_projudi_pelo_chrome():
    executor = ExecutorFalso(resultado=projudi.Resultado("falhou", projudi.SEM_CONEXAO, False))
    auto = Automacao(executor=executor)
    abertos = []
    auto.iniciar_projudi(CFG, lambda: abertos.append(1) or True)
    _ate(lambda: auto.estado()["projudi"] == "falhou")
    assert abertos == [1]
    assert auto.estado()["projudi_mensagem"] == projudi.SEM_CONEXAO


def test_falha_antes_de_conectar_e_chrome_que_nao_abre():
    executor = ExecutorFalso(resultado=projudi.Resultado("falhou", projudi.SEM_CONEXAO, False))
    auto = Automacao(executor=executor)
    auto.iniciar_projudi(CFG, lambda: False)
    _ate(lambda: auto.estado()["projudi"] == "falhou")
    assert auto.estado()["projudi_mensagem"] == SEM_ABRIR


@pytest.mark.parametrize("mensagem", [projudi.PEDIU_LOGIN, projudi.ABA_INCERTA, projudi.TETO])
def test_falha_depois_de_conectar_nao_abre_outra(mensagem):
    executor = ExecutorFalso(resultado=projudi.Resultado("falhou", mensagem, True))
    auto = Automacao(executor=executor)
    abertos = []
    auto.iniciar_projudi(CFG, lambda: abertos.append(1) or True)
    _ate(lambda: auto.estado()["projudi"] == "falhou")
    assert abertos == [] and auto.estado()["projudi_mensagem"] == mensagem


def test_executor_com_erro_inesperado():
    class Quebrado(ExecutorFalso):
        def __call__(self, cfg, cancelada):
            raise RuntimeError("https://exemplo.test PROCESSO-FICTICIO-1")

    auto = Automacao(executor=Quebrado())
    abertos = []
    auto.iniciar_projudi(CFG, lambda: abertos.append(1) or True)
    _ate(lambda: auto.estado()["projudi"] == "falhou")
    assert abertos == [1]
    assert "FICTICIO" not in auto.estado()["projudi_mensagem"]
    assert auto.projudi_livre()


def test_rotina_nova_cancela_o_projudi_e_zera_o_estado():
    executor = ExecutorPreso()
    auto = Automacao(executor=executor)
    abertos = []
    auto.iniciar_projudi(CFG, lambda: abertos.append(1) or True)
    _ate(executor.registrou.is_set)
    auto.reiniciar()
    assert executor.processo_morto.is_set()  # o processo do MCP é morto já, dentro do reiniciar
    assert auto.estado()["projudi"] == "parado"
    _ate(executor.cancelou.is_set)
    _ate(auto.projudi_livre)
    assert auto.estado() == {"login": "parado", "projudi": "parado", "projudi_mensagem": "", "abertura": "parada"}
    assert abertos == []  # cancelada: nada é aberto pelo Chrome


def test_estado_e_so_leitura():
    auto = Automacao(executor=ExecutorFalso())
    antes = auto.estado()
    for _ in range(3):
        assert auto.estado() == antes


def test_demais_de_rotina_reiniciada_e_descartado():
    executor = ExecutorFalso()
    auto = Automacao(executor=executor)
    geracao = auto.geracao_rotina()
    auto.reiniciar()  # rotina nova enquanto o pedido "demais" ainda abria as janelas
    abertos = []
    assert auto.iniciar_projudi(CFG, lambda: abertos.append(1) or True, geracao) == DESCARTADA
    assert executor.execucoes == [] and abertos == [] and auto.estado()["projudi"] == "parado"
    assert auto.iniciar_projudi(CFG, lambda: True, auto.geracao_rotina()) == INICIADA


def test_cancelamento_age_na_hora_e_uma_vez():
    feitos = []
    cancelamento = projudi.Cancelamento()
    cancelamento.ao_cancelar(lambda: feitos.append("a"))
    cancelamento.ao_cancelar(lambda: (_ for _ in ()).throw(OSError("falha fictícia")))  # erro não impede as outras
    cancelamento.ao_cancelar(lambda: feitos.append("b"))
    assert not cancelamento.cancelado()
    cancelamento.cancelar()
    cancelamento.cancelar()
    assert feitos == ["a", "b"] and cancelamento.cancelado()
    cancelamento.ao_cancelar(lambda: feitos.append("c"))  # registrada depois: roda já
    assert feitos == ["a", "b", "c"]
