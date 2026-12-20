"""Projudi FALSO, só para teste: servidor http em 127.0.0.1 com telas parecidas com as do Projudi.

Dados fictícios. Reproduz o que a automação precisa achar: link "Magistrados, Servidores" que passa
por um login único falso (em `localhost`, outro host) e volta; telas dentro de iframe; lista de
órgãos julgadores; quadro "Despacho Inicial" com números entre parênteses; selects SEM <label>;
botão "Filtrar"; cabeçalho "Recebimento" cujo link propõe a PRÓXIMA ordem (`'ASC'` ou `'DESC'`).

Uso: `with ProjudiFalso() as falso: falso.url_inicial` (porta livre escolhida pelo sistema).
"""
from __future__ import annotations

import html
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

ORGAOS = ["1ª CÂMARA CÍVEL", "10ª Câmara  Cível", "11ª CÂMARA CÍVEL", "2ª Câmara Criminal"]
LOCALIZADORES = ["Todos", "SERVIDOR FICTICIO A", "SERVIDOR FICTICIO B", "SERVIDOR FICTICIO AB"]
PROXIMA = {"": "ASC", "ASC": "DESC", "DESC": "ASC"}  # ordem atual -> ordem que o link propõe


class ProjudiFalso:
    """Estado do Projudi falso. Os testes mudam os atributos antes de rodar a automação."""

    def __init__(self) -> None:
        self.pede_login = False  # True: o login único falso mostra campo de senha e não volta
        self.ordem_inicial = ""  # ordem atual de "Recebimento" na primeira lista
        self.despacho = 12  # número do quadro "Despacho Inicial"
        self.despacho_vazio = False  # True: o quadro "Despacho Inicial" não tem nenhum número
        self.titulos_texto = False  # True: quadros numa tabela só, títulos em célula comum
        self.filtros: list[dict[str, str]] = []  # o que chegou em cada "Filtrar" e ordenação
        self.entrou = False
        self._servidor: ThreadingHTTPServer | None = None

    # --- servidor ---

    def __enter__(self) -> "ProjudiFalso":
        falso = self

        class Pedido(BaseHTTPRequestHandler):
            def log_message(self, *_args):  # sem log no console dos testes
                pass

            def do_GET(self):  # noqa: N802
                falso._responder(self)

        self._servidor = ThreadingHTTPServer(("127.0.0.1", 0), Pedido)
        threading.Thread(target=self._servidor.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *_args) -> None:
        if self._servidor is not None:
            self._servidor.shutdown()
            self._servidor.server_close()

    @property
    def porta(self) -> int:
        assert self._servidor is not None
        return self._servidor.server_address[1]

    @property
    def host(self) -> str:
        return f"127.0.0.1:{self.porta}"

    @property
    def host_login(self) -> str:
        return f"localhost:{self.porta}"

    @property
    def url_inicial(self) -> str:
        return f"http://{self.host}/projudi/"

    # --- páginas ---

    def _responder(self, pedido: BaseHTTPRequestHandler) -> None:
        partes = urlsplit(pedido.path)
        q = {k: v[-1] for k, v in parse_qs(partes.query, keep_blank_values=True).items()}
        caminho = partes.path
        host = pedido.headers.get("Host", "")
        if host == self.host_login:
            return self._sso(pedido, caminho)
        rotas = {
            "/projudi/": self._publica,
            "/projudi/entrar": self._entrar,
            "/projudi/mesa": self._mesa,
            "/projudi/inicio": self._inicio,
            "/projudi/orgao": self._orgao,
            "/projudi/lista": self._lista,
        }
        if caminho not in rotas:
            return self._enviar(pedido, 404, "<p>Não encontrado</p>")
        rotas[caminho](pedido, q)

    def _enviar(self, pedido, status: int, corpo: str, titulo: str = "Projudi (falso)", local: str | None = None) -> None:
        dados = f"<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'><title>{titulo}</title></head><body>{corpo}</body></html>".encode()
        pedido.send_response(status)
        if local:
            pedido.send_header("Location", local)
        pedido.send_header("Content-Type", "text/html; charset=utf-8")
        pedido.send_header("Content-Length", str(len(dados)))
        pedido.send_header("Cache-Control", "no-store")
        pedido.end_headers()
        pedido.wfile.write(dados)

    def _publica(self, pedido, _q) -> None:
        self._enviar(pedido, 200, """
            <h1>Projudi - sistema fictício</h1>
            <p>Acesso ao sistema</p>
            <ul>
              <li><a href="/projudi/entrar">Magistrados, Servidores</a></li>
              <li><a href="#adv">Advogados</a></li>
              <li><a href="#partes">Partes</a></li>
            </ul>""")

    def _entrar(self, pedido, _q) -> None:
        # Vai ao login único (outro host) com parâmetros que o MCP esconde.
        destino = f"http://{self.host_login}/sso/auth?state=FICTICIO&nonce=FICTICIO&volta=mesa"
        self._enviar(pedido, 302, "", local=destino)

    def _sso(self, pedido, caminho: str) -> None:
        if caminho != "/sso/auth":
            return self._enviar(pedido, 404, "<p>Não encontrado</p>")
        if self.pede_login:
            return self._enviar(pedido, 200, """
                <h1>Login único (fictício)</h1>
                <form onsubmit="return false"><label>Usuário <input name="u"></label>
                <label>Senha <input type="password" name="p"></label>
                <button type="button">ENTRAR</button></form>""", titulo="Login fictício")
        # Já "logado": a página do login único volta sozinha depois de um instante.
        self._enviar(pedido, 200, f"""
            <p>Redirecionando...</p>
            <script>setTimeout(function () {{ location.replace("http://{self.host}/projudi/mesa"); }}, 700);</script>""",
                     titulo="Login fictício")

    def _mesa(self, pedido, _q) -> None:
        self.entrou = True
        self._enviar(pedido, 200, """
            <div id="topo"><b>Projudi</b> <a href="#sair">Sair</a></div>
            <iframe name="userMainFrame" id="userMainFrame" src="/projudi/inicio" style="width:100%;height:900px;border:0"></iframe>""")

    def _inicio(self, pedido, _q) -> None:
        linhas = "".join(
            f"<tr><td><a href='/projudi/orgao?id={i}'>{html.escape(nome)}</a></td></tr>" for i, nome in enumerate(ORGAOS)
        )
        self._enviar(pedido, 200, f"""
            <h3>Órgãos julgadores de primeiro grau</h3>
            <table><tr><td><a href="#x">Vara Fictícia</a></td></tr></table>
            <h3>Órgãos julgadores recursais</h3>
            <table>{linhas}</table>""")

    def _orgao(self, pedido, q) -> None:
        orgao = q.get("id", "")
        despacho = "<td>-</td>" if self.despacho_vazio else (
            f"<td><a href='/projudi/lista?orgao={orgao}&quadro=despacho'>({self.despacho})</a></td>")
        urgente = "<td>-</td>" if self.despacho_vazio else (
            f"<td><a href='/projudi/lista?orgao={orgao}&quadro=urgente'>(3)</a></td>")
        if self.titulos_texto:
            # Todos os quadros numa tabela só, com títulos em célula comum (sem th nem heading).
            return self._enviar(pedido, 200, f"""
                <h2>Mesa do órgão (fictício)</h2>
                <table class="mesa">
                  <tr><td colspan="2"><b>Despacho Inicial</b></td></tr>
                  <tr><td>Normal</td>{despacho}</tr>
                  <tr><td>Urgente</td>{urgente}</tr>
                  <tr><td colspan="2"><b>Conclusos</b></td></tr>
                  <tr><td>Normal</td><td><a href="/projudi/lista?orgao={orgao}&quadro=conclusos">(7)</a></td></tr>
                  <tr><td colspan="2"><b>Decisão</b></td></tr>
                  <tr><td>Normal</td><td><a href="/projudi/lista?orgao={orgao}&quadro=decisao">(5)</a></td></tr>
                </table>""")
        self._enviar(pedido, 200, f"""
            <h2>Mesa do órgão (fictício)</h2>
            <table class="quadro"><tr><th colspan="2">Conclusos</th></tr>
              <tr><td>Normal</td><td><a href="/projudi/lista?orgao={orgao}&quadro=conclusos">(7)</a></td></tr></table>
            <br>
            <table class="quadro"><tr><th colspan="2">Despacho Inicial</th></tr>
              <tr><td>Normal</td>{despacho}</tr>
              <tr><td>Urgente</td>{urgente}</tr></table>
            <br>
            <table class="quadro"><tr><th colspan="2">Decisão</th></tr>
              <tr><td>Normal</td><td><a href="/projudi/lista?orgao={orgao}&quadro=decisao">(5)</a></td></tr></table>""")

    def _lista(self, pedido, q) -> None:
        tipo = q.get("tipo", "1")
        loc = q.get("loc", "0")
        ordem = q.get("ordem", "")
        if "filtrado" in q and not ordem:
            ordem = self.ordem_inicial  # ordem que o Projudi (falso) usa quando ninguém pediu outra
        if "filtrado" in q:
            self.filtros.append({"tipo": tipo, "loc": loc, "ordem": ordem, "quadro": q.get("quadro", "")})
        opcoes_tipo = [("0", "Selecione"), ("-1", "Selecione Para Busca"), ("1", "Despacho"), ("2", "Decisão")]
        opcoes_assunto = [("0", "Selecione"), ("-1", "Selecione Para Busca"), ("5", "Assunto fictício")]

        def select(nome: str, opcoes, atual: str) -> str:
            itens = "".join(
                f"<option value='{v}'{' selected' if v == atual else ''}>{html.escape(t)}</option>" for v, t in opcoes
            )
            return f"<select name='{nome}'>{itens}</select>"

        fixos = {k: q.get(k, "") for k in ("orgao", "quadro")}
        ocultos = "".join(f"<input type='hidden' name='{k}' value='{html.escape(v)}'>" for k, v in fixos.items())
        resultado = ""
        if "filtrado" in q:
            proxima = PROXIMA.get(ordem, "ASC")
            datas = ["01/12/2026", "05/12/2026", "10/12/2026"]
            if ordem == "DESC":
                datas.reverse()
            linhas = "".join(
                f"<tr><td><a href='#p{i}'>PROCESSO-FICTICIO-{i}</a></td><td>PARTE FICTICIA {i}</td><td>{d}</td></tr>"
                for i, d in enumerate(datas, start=1)
            )
            seta = {"ASC": " ▲", "DESC": " ▼"}.get(ordem, "")
            resultado = f"""
              <p>3 registro(s) encontrado(s)</p>
              <table id="resultado"><tr>
                <th><a href="javascript:ordenar('numero','ASC')">Processo</a></th>
                <th>Partes</th>
                <th><a href="javascript:ordenar('dataRecebimento','{proxima}')">Recebimento</a>{seta}</th>
              </tr>{linhas}</table>"""
        self._enviar(pedido, 200, f"""
            <form id="filtro" action="/projudi/lista" method="get">
              {ocultos}<input type="hidden" name="filtrado" value="1"><input type="hidden" name="ordem" value="{ordem}">
              <table>
                <tr><td>Assunto:</td><td>{select("assunto", opcoes_assunto, "0")}</td></tr>
                <tr><td>Tipo de Conclusão:</td><td>{select("tipo", opcoes_tipo, tipo)}</td></tr>
                <tr><td>Localizador:</td><td>{select("loc", [(str(i), t) for i, t in enumerate(LOCALIZADORES)], loc)}</td></tr>
              </table>
              <input type="button" value="Filtrar" onclick="document.getElementById('filtro').submit()">
              <input type="button" value="Limpar" onclick="location.href='/projudi/lista'">
            </form>
            {resultado}
            <script>
              function ordenar(campo, ordem) {{
                var f = document.getElementById('filtro');
                f.elements['ordem'].value = ordem;
                setTimeout(function () {{ f.submit(); }}, 300);
              }}
            </script>""")
