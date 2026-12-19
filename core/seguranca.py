"""Proteção do painel local: host permitido, método e cabeçalhos de segurança."""
from collections.abc import Iterable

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


def host_permitido(host: str | None, permitidos: Iterable[str]) -> bool:
    """Aceita só pedidos endereçados ao próprio computador (evita DNS rebinding)."""
    return host is not None and host in set(permitidos)


class ProtecaoLocal:
    """Middleware ASGI: recusa host estranho e método diferente de GET e põe os cabeçalhos de segurança."""

    def __init__(self, app, hosts_permitidos: Iterable[str]):
        self.app = app
        self.hosts_permitidos = frozenset(hosts_permitidos)

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            await self.app(scope, receive, send)
            return
        if scope["type"] != "http":
            # O painel não usa WebSocket.
            await send({"type": "websocket.close", "code": 1008})
            return

        host = None
        for nome, valor in scope.get("headers", []):
            if nome == b"host":
                host = valor.decode("latin-1")
                break

        if not host_permitido(host, self.hosts_permitidos):
            await _texto(send, 403, "Acesso só pelo próprio computador.")
            return
        if scope.get("method") not in METODOS_PERMITIDOS:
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
    corpo = texto.encode("utf-8")
    await send({
        "type": "http.response.start",
        "status": status,
        "headers": [
            (b"content-type", b"text/plain; charset=utf-8"),
            (b"content-length", str(len(corpo)).encode()),
            *CABECALHOS_SEGURANCA,
        ],
    })
    await send({"type": "http.response.body", "body": corpo})
