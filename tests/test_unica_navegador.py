"""Rotina de sessão única com o Playwright MCP de verdade, em Chrome headless e isolado, contra
páginas FALSAS locais. Pulado por padrão; ligue como em `test_projudi_navegador.py`.
"""
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from domains import mcp, projudi, unica
from tests.fixtures.projudi_falso import ProjudiFalso
from tests.test_projudi_navegador import LIMITES as LIMITES_PROJUDI

pytestmark = pytest.mark.skipif(
    os.environ.get("PAINEL_TESTE_NAVEGADOR") != "1", reason="teste com navegador: ligue com PAINEL_TESTE_NAVEGADOR=1"
)
LOCALIZAR_NODE = mcp.localizar_node  # a função real (o conftest troca a do módulo durante os testes)

PLANILHA = """<div id="abas"></div><script>
var ativa = "OUTUBRO 26";
function desenhar() {
  document.getElementById("abas").innerHTML = ["OUTUBRO 26", "NOVEMBRO 26", "DEZEMBRO 26", "MODELO"].map(function (n) {
    return '<div role="button" style="' + (n === ativa ? "" : "cursor:pointer") + '" onclick="abrir(\\'' + n + '\\')">' + n + "</div>";
  }).join("");
}
function abrir(n) { ativa = n; fetch("/clicou?" + encodeURIComponent(n)); desenhar(); }
setTimeout(desenhar, 1500);
</script>"""


class SitesFalsos:
    def __enter__(self):
        falso = self
        self.pedidos: list[str] = []

        class Pedido(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def do_GET(self):  # noqa: N802
                falso.pedidos.append(self.path)
                corpo = PLANILHA if self.path == "/planilha" else "<p>Fictício</p>"
                if self.path == "/login":  # volta logado depois de um tempo
                    corpo = '<input type="password" value="x"><script>setTimeout(function(){location.replace("/group/guest")},2500)</script>'
                dados = f"<!doctype html><meta charset=utf-8><title>Falso (teste)</title>{corpo}".encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(dados)))
                self.end_headers()
                self.wfile.write(dados)

        self._servidor = ThreadingHTTPServer(("127.0.0.1", 0), Pedido)
        self.host = f"127.0.0.1:{self._servidor.server_address[1]}"
        threading.Thread(target=self._servidor.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *_args):
        self._servidor.shutdown()
        self._servidor.server_close()


def montar_sessao(sites, falso, publicar, **opcoes):
    base = f"http://{sites.host}"
    cfg = unica.Config(
        (("tjpr-login", f"{base}/login"), ("trello", f"{base}/trello"), ("sharepoint-general", f"{base}/general"),
         ("planilha-gabinete", f"{base}/planilha"), ("sharepoint-kauan", f"{base}/k"), ("planilha-2", f"{base}/p2"),
         ("projudi", falso.url_inicial)),
        opcoes.pop("perfil", "Default"), chave_extensao=opcoes.pop("chave", None),
        projudi=projudi.ConfigProjudi(falso.url_inicial, "10ª CÂMARA CÍVEL", "SERVIDOR FICTICIO A"), espera_login_s=30,
    )
    return unica.SessaoUnica(
        cfg, publicar, localizar=LOCALIZAR_NODE, hosts=unica.Hosts(intranet=sites.host, planilha=sites.host, logins=frozenset(), login_microsoft=frozenset()),
        alvo=projudi.Alvo("http", falso.host, falso.host_login), limites_projudi=LIMITES_PROJUDI, **opcoes,
    )


def rodar(sites, falso, **opcoes):
    """Roda a rotina inteira e devolve (sessão, publicados, abas no fim)."""
    publicados, finais = [], []

    def publicar(campo, valor):
        publicados.append((campo, valor))
        if (campo, valor) == ("login", "feito"):
            sessao._pedido.set()
        if campo == "abertura" and valor == "parada" and sessao._cliente is not None:
            finais.append(sessao._cliente.ferramenta("browser_tabs", {"action": "list"}, 30))

    sessao = montar_sessao(sites, falso, publicar, **opcoes)
    sessao.rodar()
    return sessao, publicados, finais[0] if finais else ""


def conferir(sites, falso, sessao, publicados, finais):
    assert publicados == [("abertura", "aberta"), ("login", "feito"), ("projudi", projudi.Resultado("concluida", "", True)), ("abertura", "parada")]
    assert sessao.pendencias == {}
    abas = unica.ler_abas(finais)
    base = f"http://{sites.host}"
    assert [u for _, u in abas][:6] == [f"{base}/{c}" for c in ("group/guest", "trello", "general", "planilha", "k", "p2")]
    assert len(abas) == 7 and abas[6][1].startswith(f"http://{falso.host}/")
    assert finais.count("(current)") == 1 and "- 0: (current)" in finais
    assert [p for p in sites.pedidos if p.startswith("/clicou")] == ["/clicou?DEZEMBRO%2026"]
    assert falso.filtros[-1]["ordem"] == "DESC" and falso.filtros[-1]["loc"] == "1"


def test_rotina_inteira_com_o_mcp_de_verdade():
    with SitesFalsos() as sites, ProjudiFalso() as falso:
        conferir(sites, falso, *rodar(sites, falso, navegador_de_teste=True))
