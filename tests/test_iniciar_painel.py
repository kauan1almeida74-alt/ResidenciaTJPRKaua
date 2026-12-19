import importlib.util
import os
import socket
import time
from pathlib import Path

import pytest

_ARQUIVO = Path(__file__).resolve().parent.parent / "scripts" / "iniciar_painel.py"
_spec = importlib.util.spec_from_file_location("iniciar_painel", _ARQUIVO)
iniciar = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(iniciar)


def _porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_porta_em_uso_com_alguem_escutando():
    # Porta aleatória, nunca a 8780 do painel que pode estar aberto.
    with socket.socket() as servidor:
        servidor.bind(("127.0.0.1", 0))
        servidor.listen(1)
        assert iniciar.porta_em_uso("127.0.0.1", servidor.getsockname()[1])


def test_porta_livre():
    assert not iniciar.porta_em_uso("127.0.0.1", _porta_livre())


def _front(tmp_path: Path) -> Path:
    front = tmp_path / "frontend"
    (front / "src").mkdir(parents=True)
    (front / "src" / "App.tsx").write_text("// fictício", encoding="utf-8")
    (front / "index.html").write_text("<!doctype html>", encoding="utf-8")
    (front / "package.json").write_text("{}", encoding="utf-8")
    return front


def _envelhecer(caminho: Path, segundos: float) -> None:
    antes = time.time() - segundos
    os.utime(caminho, (antes, antes))


def test_precisa_compilar_sem_dist(tmp_path):
    assert iniciar.precisa_compilar(_front(tmp_path))


def test_nao_precisa_compilar_com_dist_mais_novo(tmp_path):
    front = _front(tmp_path)
    for p in front.rglob("*"):
        if p.is_file():
            _envelhecer(p, 100)
    (front / "dist").mkdir()
    (front / "dist" / "index.html").write_text("<!doctype html>", encoding="utf-8")
    assert not iniciar.precisa_compilar(front)


@pytest.mark.parametrize("mudado", ["src/App.tsx", "src/componentes/Novo.tsx", "index.html", "package.json"])
def test_precisa_compilar_quando_um_fonte_e_mais_novo(tmp_path, mudado):
    front = _front(tmp_path)
    (front / "dist").mkdir()
    construido = front / "dist" / "index.html"
    construido.write_text("<!doctype html>", encoding="utf-8")
    for p in front.rglob("*"):
        if p.is_file():
            _envelhecer(p, 100)
    _envelhecer(construido, 50)
    alvo = front / mudado
    alvo.parent.mkdir(parents=True, exist_ok=True)
    alvo.write_text("// mudou", encoding="utf-8")
    assert iniciar.precisa_compilar(front)


def test_so_abre_o_navegador_depois_que_o_painel_responde():
    respostas = iter([False, False, True])
    abertos: list[str] = []
    assert iniciar.esperar_e_abrir(abertos.append, lambda: next(respostas), limite_s=5, intervalo_s=0)
    assert abertos == ["http://127.0.0.1:8780"]


def test_nao_abre_o_navegador_se_o_painel_nao_responder():
    abertos: list[str] = []
    assert not iniciar.esperar_e_abrir(abertos.append, lambda: False, limite_s=0.05, intervalo_s=0.01)
    assert abertos == []


def test_painel_respondeu_falso_sem_servidor():
    assert not iniciar.painel_respondeu(f"http://127.0.0.1:{_porta_livre()}/api/saude", timeout=0.5)


def test_comando_porta_com_porta_ocupada(monkeypatch, capsys):
    monkeypatch.setattr(iniciar, "porta_em_uso", lambda: True)
    assert iniciar.main(["porta"]) == 1
    assert capsys.readouterr().out.strip() == "O painel já está aberto. Feche a janela do painel antigo e rode de novo."


def test_comando_porta_livre(monkeypatch):
    monkeypatch.setattr(iniciar, "porta_em_uso", lambda: False)
    assert iniciar.main(["porta"]) == 0


def test_comando_abrir_quando_pronto_sem_resposta_sai_com_erro(monkeypatch, capsys):
    monkeypatch.setattr(iniciar, "esperar_e_abrir", lambda _abrir: False)
    assert iniciar.main(["abrir-quando-pronto"]) == 1
    assert "não respondeu" in capsys.readouterr().out
