import json

import pytest

from scripts import guardar_chave as g

COPIADO = g.VARIAVEL_EXTENSAO + "=ChaveFicticia123\r\n"


@pytest.mark.parametrize("texto, esperado", [(COPIADO, "ChaveFicticia123"), ("ChaveFicticia123", None), ("OUTRA=ChaveFicticia123", None), ("", None)])
def test_so_aceita_o_texto_do_botao(texto, esperado):
    assert g.chave_copiada(texto) == esperado


@pytest.mark.parametrize("inicial", ['{\r\n  "chave_extensao": "",\r\n  "chave_extensao_edge": "Edge12345",\r\n  "etapas": []\r\n}', '{\n  "etapas": []\n}'])
def test_grava_so_o_campo_e_limpa_a_area(tmp_path, capsys, inicial):
    caminho = tmp_path / "acessos.local.json"
    caminho.write_bytes(inicial.encode())
    pedidos = []

    def area(comando):
        pedidos.append(comando)
        return COPIADO

    assert g.main(["chrome"], area, caminho) == 0
    assert json.loads(caminho.read_text(encoding="utf-8")) == {**json.loads(inicial), "chave_extensao": "ChaveFicticia123"}
    assert len(pedidos) == 2 and [p.name for p in tmp_path.iterdir()] == ["acessos.local.json"]
    assert "ChaveFicticia123" not in capsys.readouterr().out


def test_sem_chave_copiada_nao_mexe_no_arquivo(tmp_path):
    caminho = tmp_path / "acessos.local.json"
    caminho.write_text("{}", encoding="utf-8")
    assert g.main(["chrome"], lambda _c: "outra coisa", caminho) == 1 and caminho.read_text(encoding="utf-8") == "{}"
