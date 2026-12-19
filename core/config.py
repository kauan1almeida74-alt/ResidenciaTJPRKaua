"""Endereços e caminhos fixos do painel local."""
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

# O painel só existe neste computador: nunca escute em 0.0.0.0.
HOST = "127.0.0.1"
PORTA = 8780
HOSTS_PERMITIDOS = frozenset({f"{HOST}:{PORTA}", f"localhost:{PORTA}"})

# Usuário, e-mail e links ficam aqui, fora do Git (ver CLAUDE.md, LGPD).
CONFIG_LOCAL = RAIZ / "config" / "acessos.local.json"

# Build do front-end (React + Vite), gerado por `npm run build`.
PASTA_FRONT = RAIZ / "frontend" / "dist"
