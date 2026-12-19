from fastapi import APIRouter

rotas = APIRouter(prefix="/api")


@rotas.get("/saude")
def saude() -> dict[str, bool]:
    return {"ok": True}
