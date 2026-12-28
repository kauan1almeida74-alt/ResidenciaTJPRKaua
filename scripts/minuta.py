"""Prepara a minuta (voto, monocrática ou despacho) e confere o que ficou no Projudi. Só lê e grava em `saidas/` (fora do Git).

    .venv\\Scripts\\python.exe scripts/minuta.py preparar saidas/minuta/minuta.docx --tipo voto --processo <número curto>
    .venv\\Scripts\\python.exe scripts/minuta.py conferir saidas/minuta/minuta.docx saidas/minuta/projudi.txt --tipo voto --processo <número curto> --imagens saidas/minuta/imagens.json --relator "<nome sem o cargo>"
    (monocrática e despacho: `preparar` também pede --relator, e `conferir` pede --modelo saidas/minuta/modelo.txt)
    .venv\\Scripts\\python.exe scripts/minuta.py numero <curto> <completo>
    .venv\\Scripts\\python.exe scripts/minuta.py limpar

`--tipo`: voto, monocratica ou despacho. Saída 0 = certo; 1 = pare e avise o usuário.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from domains import minuta as v  # noqa: E402

PASTA = RAIZ / "saidas" / "minuta"


TIPOS = ("voto", "monocratica", "despacho")


def _ler(minuta: Path, processo: str, tipo: str, relator: str) -> v.Voto | v.Decisao:
    paragrafos = v.ler_docx(minuta)
    lida = v.dividir(paragrafos) if tipo == "voto" else v.separar_decisao(paragrafos, relator)
    if not v.cita_so_o_processo(processo, lida.antes + (lida.vistos if isinstance(lida, v.Voto) else ())):
        raise v.MinutaInvalida("O número no título da minuta (ou no \"Vistos\") não é só o do processo informado.")
    return lida


def _preparar(minuta: Path, processo: str, tipo: str, relator: str, pasta: Path) -> int:
    pasta.mkdir(parents=True, exist_ok=True)
    for velho in [*pasta.glob("*.html"), *pasta.glob("imagem-*"), pasta / "imagens.json", pasta / "projudi.txt", pasta / "diferencas.txt"]:  # nunca sobra texto do processo anterior
        velho.unlink(missing_ok=True)
    voto = _ler(minuta, processo, tipo, relator)
    figuras = [f for parte in voto.partes().values() for p in parte for f in p.figuras]
    primeira = 1
    for nome, parte in voto.partes().items():
        citacoes = nome in ("relatorio", "fundamentacao", "texto")
        (pasta / f"{nome}.html").write_text(v.para_html(parte, citacoes, primeira), encoding="ascii")
        primeira += sum(p.imagens for p in parte)
        print(f"{nome}: {len(parte)} parágrafo(s), {sum(map(v.e_citacao, parte)) if citacoes else 0} citação(ões)")
    print(f"imagens: {voto.imagens}")
    if any(p.imagens for p in voto.antes + voto.depois):
        print("PERGUNTE: há imagem fora do texto que será colado.")
    vistas: dict[tuple[int, int], int] = {}
    for n, figura in enumerate(figuras, 1):
        if figura.motivo:
            print(f"PERGUNTE: a imagem {n} {figura.motivo}; o usuário precisa inserir à mão.")
            continue
        tamanho = (figura.largura, figura.altura)
        if tamanho in vistas:
            print(f"CONFIRA: as imagens {vistas[tamanho]} e {n} têm o mesmo tamanho; uma troca entre elas só aparece na prévia.")
        vistas[tamanho] = n
        arquivo = f"imagem-{n:02d}.{figura.extensao}"
        (pasta / arquivo).write_bytes(figura.dados)
        print(f"[[IMAGEM {n}]] = {arquivo}")
    todos = [p for parte in voto.partes().values() for p in parte]
    if tipo != "voto":
        print(f"fora da colagem: {len(voto.antes)} linha(s) antes do item 1 e {len(voto.depois)} de data e assinatura")
        if len(voto.antes) > 1:
            print("PERGUNTE: há mais que o título antes do item \"1.\", e isso não será colado.")
        if not voto.tem_data:
            print("PERGUNTE: não achei a linha da data no fim da minuta; confira se o texto está completo e sem data sobrando.")
    elif voto.depois:
        print(f"PERGUNTE: há {len(voto.depois)} parágrafo(s) depois de FIM FUNDAMENTACAO, que não serão colados.")
    if any(p.realce for p in todos):
        print("PERGUNTE: há texto colorido ou realçado, e a cor não vai para o Projudi.")
    if any(p.comentario for p in todos):
        print("PERGUNTE: há comentário do Word na minuta.")
    movimento = {"voto": v.sugerir_movimento, "despacho": v.sugerir_movimento_despacho}.get(tipo, lambda _: None)(voto)
    print("movimento sugerido:", f"{movimento[0]} - {movimento[1]}" if movimento else "nenhum; procure e pergunte ao usuário")
    return 0


def _em_volta(a: str, b: str, margem: int) -> tuple[str, str]:
    i = next((k for k, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    return a[max(0, i - margem) : i + margem], b[max(0, i - margem) : i + margem]


def _conferir(minuta: Path, texto: Path, processo: str, tipo: str, imagens: Path, relator: str, modelo: Path | None, pasta: Path) -> int:
    vazio = modelo.read_text(encoding="utf-8-sig") if modelo else ""
    conteudo = texto.read_text(encoding="utf-8-sig")
    figuras = imagens.read_text(encoding="utf-8-sig")
    texto.unlink()  # cada conferência exige capturas novas
    imagens.unlink()
    lida = _ler(minuta, processo, tipo, relator)
    diferencas = v.comparar(lida, conteudo, processo, v.ler_imagens(figuras), relator, vazio)
    if not diferencas and any(f.motivo for parte in lida.partes().values() for p in parte for f in p.figuras):
        print("TEXTO IGUAL, IMAGEM SEM CONFERÊNCIA: há imagem inserida à mão.")
        print("PERGUNTE: peça ao usuário para conferir cada imagem na prévia, inclusive tarja e corte.")
        return 0
    if not diferencas:
        print("IGUAL: texto, processo, assinatura e quantidade, lugar e tamanho das imagens conferem. O conteúdo das imagens, veja na prévia.")
        return 0
    detalhe = []
    for d in diferencas:
        a, b = _em_volta(d.esperado, d.achado, 8)
        print(f"DIFERENTE em {d.parte}, linha {d.linha}: Word [{a}] Projudi [{b}]")
        detalhe.append(f"{d.parte}, linha {d.linha}\nWord:    {d.esperado}\nProjudi: {d.achado}\n")
    (pasta / "diferencas.txt").write_text("\n".join(detalhe), encoding="utf-8")
    print("Linhas inteiras em saidas/minuta/diferencas.txt.")
    return 1


def _limpar(pasta: Path) -> int:
    apagados = 0
    if pasta.is_dir():
        for arquivo in pasta.iterdir():
            if arquivo.is_file():
                arquivo.unlink()
                apagados += 1
    print(f"{apagados} arquivo(s) temporário(s) apagado(s).")
    return 0


def main(argumentos: list[str] | None = None, pasta: Path = PASTA) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    leitor = argparse.ArgumentParser(description="Minuta: preparar e conferir.")
    acoes = leitor.add_subparsers(dest="acao", required=True)
    preparar = acoes.add_parser("preparar")
    preparar.add_argument("minuta", type=Path)
    conferir = acoes.add_parser("conferir")
    conferir.add_argument("minuta", type=Path)
    conferir.add_argument("texto", type=Path)
    conferir.add_argument("--imagens", type=Path, required=True, help="captura das imagens do editor (JSON)")
    conferir.add_argument("--modelo", type=Path, help="texto do editor antes de colar (monocrática e despacho)")
    for acao in (preparar, conferir):
        acao.add_argument("--processo", required=True)
        acao.add_argument("--relator", default="", help="nome da assinatura, sem o cargo")
        acao.add_argument("--tipo", choices=TIPOS, required=True)
    numero = acoes.add_parser("numero")
    numero.add_argument("curto")
    numero.add_argument("completo")
    acoes.add_parser("limpar")
    a = leitor.parse_args(argumentos)
    try:
        if a.acao == "preparar":
            return _preparar(a.minuta, a.processo, a.tipo, a.relator, pasta)
        if a.acao == "conferir":
            return _conferir(a.minuta, a.texto, a.processo, a.tipo, a.imagens, a.relator, a.modelo, pasta)
        if a.acao == "limpar":
            return _limpar(pasta)
        certo = v.mesmo_processo(a.curto, a.completo)
        print("MESMO PROCESSO" if certo else "PROCESSO DIFERENTE")
        return 0 if certo else 1
    except (v.MinutaInvalida, OSError, UnicodeDecodeError) as erro:
        print(f"PARE: {erro if isinstance(erro, v.MinutaInvalida) else 'não foi possível ler ou gravar o arquivo.'}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
