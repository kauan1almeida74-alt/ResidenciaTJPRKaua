"""Proteção do painel local: host permitido, método, pedidos POST e cabeçalhos de segurança."""
import json
import os
import secrets
from collections.abc import Iterable, Mapping

CABECALHOS_SEGURANCA: tuple[tuple[bytes, bytes], ...] = (
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"no-referrer"),
    (
        b"content-security-policy",
        b"default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
        b"font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; "
        b"form-action 'none'; frame-ancestors 'none'",
    ),
    (b"x-frame-options", b"DENY"),
    (b"cross-origin-opener-policy", b"same-origin"),
    (b"cross-origin-resource-policy", b"same-origin"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=(), payment=()"),
    (b"cache-control", b"no-store"),
)

METODOS_PERMITIDOS = frozenset({"GET"})

# Únicas rotas que aceitam POST. Cada uma exige a chave de sessão, JSON e origem do próprio painel.
ROTAS_POST = frozenset({"/api/rotina/abrir", "/api/avisar"})
ORIGENS_PERMITIDAS = frozenset({"http://127.0.0.1:8780", "http://localhost:8780"})
ORIGEM_VITE = "http://127.0.0.1:5173"  # só com PAINEL_DEV=1 (npm run dev)
CABECALHO_SESSAO = b"x-painel-chave"  # valor de GET /api/sessao


def modo_dev(ambiente: Mapping[str, str] | None = None) -> bool:
    ambiente = os.environ if ambiente is None else ambiente
    return ambiente.get("PAINEL_DEV") == "1"


def origens_permitidas(ambiente: Mapping[str, str] | None = None) -> frozenset[str]:
    """Origens aceitas nos POST: as da porta 8780 e, só com PAINEL_DEV=1, a do Vite."""
    return ORIGENS_PERMITIDAS | {ORIGEM_VITE} if modo_dev(ambiente) else ORIGENS_PERMITIDAS


def host_permitido(host: str | None, permitidos: Iterable[str]) -> bool:
    """Aceita só pedidos endereçados ao próprio computador (evita DNS rebinding)."""
    return host is not None and host in set(permitidos)


def recusa_post(cabecalhos: dict[bytes, str], chave_sessao: str, origens: Iterable[str]) -> tuple[int, str] | None:
    """Confere um POST. Devolve (status, mensagem) se for recusado, ou None se puder seguir.

    Sem `Origin` (programa local, não navegador), o POST passa só com a chave de sessão certa.
    """
    origem = cabecalhos.get(b"origin")
    if origem is not None and origem not in set(origens):
        return 403, "Origem não permitida."
    site = cabecalhos.get(b"sec-fetch-site")
    if site is not None and site != "same-origin":
        return 403, "Origem não permitida."
    recebido = cabecalhos.get(CABECALHO_SESSAO, "")
    if not chave_sessao or not secrets.compare_digest(recebido.encode("utf-8", "replace"), chave_sessao.encode("utf-8")):
        return 403, "Sessão do painel inválida. Recarregue a página."
    tipo = cabecalhos.get(b"content-type", "").split(";", 1)[0].strip().lower()
    if tipo != "application/json":
        return 415, "O pedido tem de ser JSON."
    return None


class ProtecaoLocal:
    """Middleware ASGI: recusa host estranho, método diferente de GET (salvo POST conferido em ROTAS_POST)
    e põe os cabeçalhos de segurança."""

    def __init__(self, app, hosts_permitidos: Iterable[str], chave_sessao: str = "", origens_permitidas: Iterable[str] = ORIGENS_PERMITIDAS):
        self.app = app
        self.hosts_permitidos = frozenset(hosts_permitidos)
        self.chave_sessao = chave_sessao
        self.origens = frozenset(origens_permitidas)

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            await self.app(scope, receive, send)
            return
        if scope["type"] != "http":
            # O painel não usa WebSocket.
            await send({"type": "websocket.close", "code": 1008})
            return

        cabecalhos: dict[bytes, str] = {}
        for nome, valor in scope.get("headers", []):
            # Cabeçalho repetido conta como valor estranho: ninguém legítimo manda dois.
            texto = valor.decode("latin-1")
            cabecalhos[nome] = texto if nome not in cabecalhos else "\x00repetido"

        if not host_permitido(cabecalhos.get(b"host"), self.hosts_permitidos):
            await _texto(send, 403, "Acesso só pelo próprio computador.")
            return
        metodo = scope.get("method")
        if metodo == "POST" and scope.get("path") in ROTAS_POST:
            recusa = recusa_post(cabecalhos, self.chave_sessao, self.origens)
            if recusa is not None:
                await _json_erro(send, *recusa)
                return
        elif metodo not in METODOS_PERMITIDOS:
            await _texto(send, 405, "Método não permitido.")
            return

        async def enviar_com_cabecalhos(mensagem):
            if mensagem["type"] == "http.response.start":
                nomes = {nome for nome, _ in CABECALHOS_SEGURANCA}
                antigos = [(n, v) for n, v in mensagem.get("headers", []) if n.lower() not in nomes]
                mensagem = {**mensagem, "headers": antigos + list(CABECALHOS_SEGURANCA)}
            await send(mensagem)

        await self.app(scope, receive, enviar_com_cabecalhos)


async def _texto(send, status: int, texto: str) -> None:
    await _responder(send, status, texto.encode("utf-8"), b"text/plain; charset=utf-8")


async def _json_erro(send, status: int, mensagem: str) -> None:
    corpo = json.dumps({"erro": mensagem}, ensure_ascii=False).encode("utf-8")
    await _responder(send, status, corpo, b"application/json")


async def _responder(send, status: int, corpo: bytes, tipo: bytes) -> None:
    await send({
        "type": "http.response.start",
        "status": status,
        "headers": [
            (b"content-type", tipo),
            (b"content-length", str(len(corpo)).encode()),
            *CABECALHOS_SEGURANCA,
        ],
    })
    await send({"type": "http.response.body", "body": corpo})
