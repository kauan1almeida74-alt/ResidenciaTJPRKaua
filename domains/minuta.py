"""Minuta (voto, decisão monocrática e despacho): lê o .docx, separa as partes e confere com o Projudi.

Só leitura e texto: não abre navegador, não clica e não acessa a rede. Quem mexe no Projudi é a
skill `insercao-minutas-projudi`, com as travas dela.

Na dúvida, falha: só passa o que está na lista de permitidos. Marcador fora do lugar, alteração
controlada pendente, tabela, nota, texto riscado ou oculto, numeração automática que não seja
"1.", "2.", "3." ou qualquer elemento desconhecido param a leitura, porque o texto colado sairia
diferente da minuta aprovada.

LGPD: nada aqui grava log. As mensagens de erro não trazem conteúdo da minuta.
"""
from __future__ import annotations

import html
import json
import re
import struct
import unicodedata
import zipfile
from dataclasses import dataclass, replace
from itertools import count
from pathlib import Path
from xml.etree import ElementTree

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_WP = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
IMAGEM = "[[IMAGEM]]"
LARGURA_IMAGEM = 600  # pixels, no editor do Projudi
LIMITE_IMAGEM = 20_000_000
MARCADORES = (
    "XXX INICIO EMENTA XXX",
    "XXX FIM EMENTA XXX",
    "XXX INICIO RELATORIO XXX",
    "XXX FIM RELATORIO XXX",
    "XXX INICIO FUNDAMENTACAO XXX",
    "XXX FIM FUNDAMENTACAO XXX",
)
RECUO_CITACAO = 1000  # twips (cerca de 1,8 cm): recuo do parágrafo inteiro, não o da primeira linha
LIMITE_XML = 30_000_000
_INVISIVEIS = re.compile("[\u200b\u200c\u200d\u2060\ufeff\u00ad]")
_NUMERO_CURTO = re.compile(r"0*(\d{1,7})-(\d{2})\.(\d{4})")
_NUMERO_CNJ = re.compile(r"(?<!\d)(\d{7})-(\d{2})\.(\d{4})\.(\d\.\d{2})\.\d{4}(?!\d)")
_TJPR = "8.16"


class MinutaInvalida(Exception):
    """A minuta não pode ser inserida automaticamente. A mensagem não traz conteúdo dela."""


@dataclass(frozen=True)
class Trecho:
    texto: str
    negrito: bool = False
    italico: bool = False
    sublinhado: bool = False
    posicao: str = ""  # "sup" (sobrescrito) ou "sub" (subscrito)


@dataclass(frozen=True)
class Figura:
    """Imagem da minuta. Com `motivo`, não dá para copiar igual: o usuário insere à mão."""

    dados: bytes = b""
    extensao: str = ""
    largura: int = 0  # pixels do arquivo
    altura: int = 0
    motivo: str = ""
    solta: bool = False  # pode estar por cima de outra imagem


@dataclass(frozen=True)
class Paragrafo:
    """`IMAGEM` marca no texto o lugar de cada imagem; "\\n" é quebra de linha dentro do parágrafo."""

    trechos: tuple[Trecho, ...]
    recuo: int = 0
    realce: bool = False  # tem cor ou realce, que se perde ao colar
    comentario: bool = False
    figuras: tuple[Figura, ...] = ()  # uma para cada `IMAGEM` do texto

    @property
    def texto(self) -> str:
        return "".join(t.texto for t in self.trechos)

    @property
    def imagens(self) -> int:
        return self.texto.count(IMAGEM)

    @property
    def linhas(self) -> list[str]:
        """Linhas não vazias, sem a marca de imagem: é o que o editor do Projudi deve mostrar."""
        return [x for x in map(limpar, self.texto.replace(IMAGEM, " ").split("\n")) if x]

    @property
    def vazio(self) -> bool:
        return not limpar(self.texto)


@dataclass(frozen=True)
class Voto:
    ementa: tuple[Paragrafo, ...]
    vistos: tuple[Paragrafo, ...]
    relatorio: tuple[Paragrafo, ...]
    fundamentacao: tuple[Paragrafo, ...]
    antes: tuple[Paragrafo, ...] = ()  # fora dos marcadores: não é colado no Projudi
    depois: tuple[Paragrafo, ...] = ()

    def partes(self) -> dict[str, tuple[Paragrafo, ...]]:
        return {
            "ementa": self.ementa,
            "vistos": self.vistos,
            "relatorio": self.relatorio,
            "fundamentacao": self.fundamentacao,
        }

    @property
    def imagens(self) -> int:
        return sum(p.imagens for parte in self.partes().values() for p in parte)


@dataclass(frozen=True)
class Decisao:
    """Decisão monocrática ou despacho: um texto só, do item "1." até antes da assinatura."""

    corpo: tuple[Paragrafo, ...]
    antes: tuple[Paragrafo, ...] = ()  # título com o número do processo: não é colado
    depois: tuple[Paragrafo, ...] = ()  # data e assinatura: o Projudi já traz as dele

    def partes(self) -> dict[str, tuple[Paragrafo, ...]]:
        return {"texto": self.corpo}

    @property
    def imagens(self) -> int:
        return sum(p.imagens for p in self.corpo)

    @property
    def tem_data(self) -> bool:
        """A parte retirada do fim tem a linha da data (ou "assinado digitalmente")."""
        fim = [_sem_acento(p.texto) for p in self.depois]
        return any(_ASSINADO.fullmatch(t) or _DATA.fullmatch(t) for t in fim)


def limpar(texto: str) -> str:
    """Tira caracteres invisíveis e junta espaços. Não mexe em letra, acento nem pontuação."""
    return " ".join(_INVISIVEIS.sub("", unicodedata.normalize("NFC", texto)).split())


# --- leitura do .docx ---


def _xml(pacote: zipfile.ZipFile, nome: str) -> ElementTree.Element | None:
    try:
        info = pacote.getinfo(nome)
    except KeyError:
        return None
    if info.file_size > LIMITE_XML:
        raise MinutaInvalida("O arquivo Word é grande demais.")
    dados = pacote.read(info)
    if b"<!DOCTYPE" in dados or b"<!ENTITY" in dados:
        raise MinutaInvalida("O arquivo Word tem conteúdo não aceito.")
    return ElementTree.fromstring(dados)


def _ligado(props: ElementTree.Element | None, nome: str) -> bool | None:
    no = props.find(_W + nome) if props is not None else None
    if no is None:
        return None
    return no.get(_W + "val", "true").lower() not in ("0", "false", "off", "none")


def _medida(props: ElementTree.Element | None, *nomes: str) -> int | None:
    ind = props.find(_W + "ind") if props is not None else None
    if ind is None:
        return None
    valor = next((ind.get(_W + n) for n in nomes if ind.get(_W + n) is not None), None)
    try:
        return int(float(valor)) if valor is not None else None
    except ValueError:
        return None


class _Estilos:
    def __init__(self, raiz: ElementTree.Element | None):
        self._nos: dict[str, ElementTree.Element] = {}
        self.padrao: str | None = None
        self._base_r = self._base_p = None
        if raiz is None:
            return
        self._base_r = raiz.find(f"{_W}docDefaults/{_W}rPrDefault/{_W}rPr")
        self._base_p = raiz.find(f"{_W}docDefaults/{_W}pPrDefault/{_W}pPr")
        for no in raiz.findall(_W + "style"):
            ident = no.get(_W + "styleId")
            if not ident:
                continue
            self._nos[ident] = no
            if no.get(_W + "type") == "paragraph" and no.get(_W + "default") in ("1", "true"):
                self.padrao = ident

    def cadeia(self, ident: str | None) -> list[ElementTree.Element]:
        nos: list[ElementTree.Element] = []
        vistos: set[str] = set()
        while ident and ident in self._nos and ident not in vistos:
            vistos.add(ident)
            no = self._nos[ident]
            nos.append(no)
            base = no.find(_W + "basedOn")
            ident = base.get(_W + "val") if base is not None else None
        return nos

    def ligado(self, nome: str, *idents: str | None) -> bool:
        for ident in idents:
            for no in self.cadeia(ident):
                valor = _ligado(no.find(_W + "rPr"), nome)
                if valor is not None:
                    return valor
        return bool(_ligado(self._base_r, nome))

    def valor(self, nome: str, *idents: str | None) -> str | None:
        for ident in idents:
            for no in self.cadeia(ident):
                valor = _valor(no.find(_W + "rPr"), nome)
                if valor is not None:
                    return valor
        return _valor(self._base_r, nome)

    def medida(self, props: ElementTree.Element | None, ident: str | None, *nomes: str) -> int:
        for origem in (props, *(no.find(_W + "pPr") for no in self.cadeia(ident)), self._base_p):
            valor = _medida(origem, *nomes)
            if valor is not None:
                return valor
        return 0

    def numeracao(self, ident: str | None) -> ElementTree.Element | None:
        nos = (no.find(f"{_W}pPr/{_W}numPr") for no in self.cadeia(ident))
        return next((num for num in nos if num is not None), None)


class _Numeracao:
    """Numeração automática. Só aceita uma lista simples: "1.", "2.", "3."; o resto para a leitura."""

    def __init__(self, raiz: ElementTree.Element | None):
        self._raiz = raiz
        self._lista: str | None = None
        self._proximo = 0
        self._negrito: bool | None = None

    def rotulo(self, num: ElementTree.Element) -> tuple[str, bool | None]:
        """Número deste parágrafo e se a lista o põe em negrito (None = vale o do parágrafo)."""
        lista = _valor(num, "numId")
        if lista is None or (_valor(num, "ilvl") or "0") != "0" or self._lista not in (None, lista):
            raise MinutaInvalida(_NUMERACAO)
        if self._lista is None:
            self._abrir(lista)
        numero = self._proximo
        self._proximo += 1
        return f"{numero}.", self._negrito

    def _abrir(self, lista: str) -> None:
        def achar(pai: ElementTree.Element | None, nome: str, atributo: str, valor: str | None):
            nos = pai.findall(_W + nome) if pai is not None else []
            return next((no for no in nos if no.get(_W + atributo) == valor), None)

        instancia = achar(self._raiz, "num", "numId", lista)
        if instancia is None or instancia.find(_W + "lvlOverride") is not None:
            raise MinutaInvalida(_NUMERACAO)
        nivel = achar(achar(self._raiz, "abstractNum", "abstractNumId", _valor(instancia, "abstractNumId")), "lvl", "ilvl", "0")
        inicio = _valor(nivel, "start") or ""
        if _valor(nivel, "numFmt") != "decimal" or _valor(nivel, "lvlText") != "%1." or not inicio.isdecimal():
            raise MinutaInvalida(_NUMERACAO)
        self._lista, self._proximo = lista, int(inicio)
        self._negrito = _ligado(nivel.find(_W + "rPr"), "b")


_NUMERACAO = "A minuta tem numeração automática do Word que não sei copiar. Digite os números como texto."


def _valor(props: ElementTree.Element | None, nome: str) -> str | None:
    no = props.find(_W + nome) if props is not None else None
    return no.get(_W + "val") if no is not None else None


_PROIBIDOS = {
    "ins": "alteração controlada pendente",
    "del": "alteração controlada pendente",
    "moveFrom": "alteração controlada pendente",
    "moveTo": "alteração controlada pendente",
    "rPrChange": "alteração controlada pendente",
    "pPrChange": "alteração controlada pendente",
    "tbl": "tabela",
    "footnoteReference": "nota de rodapé",
    "endnoteReference": "nota de fim",
    "txbxContent": "caixa de texto",
    "fldSimple": "campo automático",
    "fldChar": "campo automático",
    "instrText": "campo automático",
    "sym": "símbolo especial do Word",
    "object": "objeto incorporado",
    "altChunk": "conteúdo incorporado",
}
# Sem texto próprio: não mudam o que aparece na página.
_NEUTROS = frozenset(_W + n for n in (
    "pPr", "rPr", "sectPr", "sdtPr", "sdtEndPr", "smartTagPr", "proofErr", "bookmarkStart", "bookmarkEnd",
    "commentRangeStart", "commentRangeEnd", "commentReference", "annotationRef", "permStart", "permEnd",
    "lastRenderedPageBreak", "softHyphen",
))
_ENVELOPES = frozenset(_W + n for n in ("hyperlink", "sdt", "sdtContent", "smartTag"))


def _recusar_o_que_mudaria_o_texto(raiz: ElementTree.Element) -> None:
    for no in raiz.iter():
        nome = no.tag[len(_W):] if isinstance(no.tag, str) and no.tag.startswith(_W) else ""
        if nome in _PROIBIDOS:
            raise MinutaInvalida(f"A minuta tem {_PROIBIDOS[nome]}. Resolva no Word ou insira à mão.")


def _filhos(no: ElementTree.Element, alvo: str):
    """Filhos `alvo`, entrando só nos envelopes conhecidos. Elemento desconhecido = falha."""
    for filho in no:
        if filho.tag == _W + alvo:
            yield filho
        elif filho.tag in _ENVELOPES:
            yield from _filhos(filho, alvo)
        elif filho.tag not in _NEUTROS:
            raise MinutaInvalida("A minuta tem um elemento do Word que não sei copiar sem risco. Insira à mão.")


_DESENHO_SIMPLES = frozenset((
    "inline", "extent", "effectExtent", "docPr", "cNvGraphicFramePr", "graphicFrameLocks", "graphic", "graphicData",
    "pic", "nvPicPr", "cNvPr", "cNvPicPr", "picLocks", "blipFill", "blip", "srcRect", "stretch", "fillRect",
    "spPr", "xfrm", "off", "ext", "prstGeom", "avLst", "noFill", "hlinkClick",
))


def _segmentos_jpg(dados: bytes):
    """(tipo, início, fim) de cada segmento antes dos pontos da imagem."""
    i = 2
    while i + 4 <= len(dados) and dados[i] == 0xFF and dados[i + 1] != 0xDA:
        fim = i + 2 + int.from_bytes(dados[i + 2 : i + 4], "big")
        if fim < i + 4 or fim > len(dados):
            return
        yield dados[i + 1], i, fim
        i = fim


def _sem_exif(dados: bytes) -> bytes:
    """Tira comentário e dados da câmera (local, aparelho, miniatura). Os pontos da imagem não mudam."""
    fora = {0xFE, *range(0xE0, 0xF0)} - {0xE0, 0xE2, 0xEE}  # ficam: JFIF, perfil de cor e Adobe
    for _, inicio, fim in reversed([s for s in _segmentos_jpg(dados) if s[0] in fora]):
        dados = dados[:inicio] + dados[fim:]
    return dados


def _girada_pela_camera(dados: bytes) -> bool:
    """Foto que só aparece em pé por causa da marca de orientação, perdida em `_sem_exif`."""
    for tipo, inicio, fim in _segmentos_jpg(dados):
        exif = dados[inicio + 4 : fim]
        if tipo != 0xE1 or exif[:6] != b"Exif\0\0":
            continue
        tiff = exif[6:]
        ordem = {b"II": "<", b"MM": ">"}.get(tiff[:2])
        try:
            if ordem is None:
                return True
            lugar = struct.unpack_from(ordem + "I", tiff, 4)[0]
            for k in range(struct.unpack_from(ordem + "H", tiff, lugar)[0]):
                marca, _, _, valor = struct.unpack_from(ordem + "HHIH", tiff, lugar + 2 + 12 * k)
                if marca == 0x0112:
                    return valor != 1
        except struct.error:
            return True
    return False


def _formato(dados: bytes) -> tuple[str, int, int]:
    """Extensão, largura e altura pelo conteúdo do arquivo. ("", 0, 0) = formato não aceito."""
    if dados[:8] == b"\x89PNG\r\n\x1a\n" and len(dados) >= 24:
        return ("png", *struct.unpack(">II", dados[16:24]))
    if dados[:6] in (b"GIF87a", b"GIF89a") and len(dados) >= 10:
        return ("gif", *struct.unpack("<HH", dados[6:10]))
    if dados[:2] == b"\xff\xd8":
        for tipo, inicio, fim in _segmentos_jpg(dados):
            if 0xC0 <= tipo <= 0xCF and tipo not in (0xC4, 0xC8, 0xCC) and fim - inicio >= 9:
                altura, largura = struct.unpack(">HH", dados[inicio + 5 : inicio + 9])
                return "jpg", largura, altura
    return "", 0, 0


class _Midia:
    """Imagens guardadas dentro do .docx, pelo identificador que o texto usa."""

    def __init__(self, pacote: zipfile.ZipFile):
        self._dados: dict[str, bytes] = {}
        relacoes = _xml(pacote, "word/_rels/document.xml.rels")
        for rel in relacoes if relacoes is not None else ():
            if not rel.get("Type", "").endswith("/image") or rel.get("TargetMode") == "External":
                continue
            alvo = rel.get("Target", "")
            nome = alvo.lstrip("/") if alvo.startswith("/") else f"word/{alvo}"
            try:
                if pacote.getinfo(nome).file_size <= LIMITE_IMAGEM:
                    self._dados[rel.get("Id", "")] = pacote.read(nome)
            except KeyError:
                continue

    def figura(self, no: ElementTree.Element) -> Figura:
        """Só aceita imagem simples, na linha do texto. O que não conheço fica para o usuário."""
        if no.tag != _W + "drawing" or len(no) != 1 or no[0].tag != _WP + "inline":
            # Forma ou imagem solta pode estar por cima de outra (tarja): nenhuma vai sozinha.
            return Figura(motivo="é forma ou imagem solta na página", solta=True)
        nos = list(_sem_extensoes(no[0]))
        nomes = [x.tag.rsplit("}", 1)[-1] for x in nos]
        if nomes.count("pic") != 1 or nomes.count("blip") != 1 or not _DESENHO_SIMPLES.issuperset(nomes):
            return Figura(motivo="tem forma, efeito, borda ou grupo do Word")
        no_de = dict(zip(nomes, nos))
        if no_de.get("docPr") is not None and no_de["docPr"].get("hidden", "0") not in ("0", "false"):
            return Figura(motivo="está oculta no Word")
        if any(x != "0" for nome in ("srcRect", "fillRect") if nome in no_de for x in no_de[nome].attrib.values()):
            return Figura(motivo="foi recortada no Word, e o arquivo traz a parte cortada")
        if "prstGeom" in no_de and no_de["prstGeom"].get("prst") != "rect":
            return Figura(motivo="foi recortada em uma forma no Word")
        if "xfrm" in no_de and any(no_de["xfrm"].get(x, "0") not in ("0", "false") for x in ("rot", "flipH", "flipV")):
            return Figura(motivo="foi girada ou espelhada no Word")
        dados = self._dados.get(no_de["blip"].get(_R + "embed", ""))
        if dados is None:
            return Figura(motivo="não está guardada no arquivo ou é grande demais")
        extensao, largura, altura = _formato(dados)
        if not largura or not altura:
            return Figura(motivo="está em formato que o Projudi pode não aceitar")
        if extensao == "jpg" and _girada_pela_camera(dados):
            return Figura(motivo="é foto girada pela câmera")
        try:
            na_pagina = int(no_de["extent"].get("cx", "")) / int(no_de["extent"].get("cy", ""))
        except (KeyError, ValueError, ZeroDivisionError):
            return Figura(motivo="está sem tamanho definido no Word")
        if abs(na_pagina * altura / largura - 1) > 0.03:
            return Figura(motivo="foi esticada no Word")
        return Figura(_sem_exif(dados) if extensao == "jpg" else dados, extensao, largura, altura)


def _sem_extensoes(no: ElementTree.Element):
    """O desenho, sem o que não aparece: extensões, borda "sem linha" e lista de efeitos vazia."""
    yield no
    for filho in no:
        sem_borda = filho.tag == _A + "ln" and filho.find(_A + "noFill") is not None
        sem_efeito = filho.tag == _A + "effectLst" and len(filho) == 0
        if filho.tag != _A + "extLst" and not sem_borda and not sem_efeito:
            yield from _sem_extensoes(filho)


def _texto_do_trecho(no: ElementTree.Element, midia: _Midia, figuras: list[Figura]) -> str:
    partes = []
    for filho in no:
        if filho.tag == _W + "t":
            partes.append((filho.text or "").replace("\n", " "))
        elif filho.tag in (_W + "tab", _W + "ptab"):
            partes.append(" ")
        elif filho.tag in (_W + "br", _W + "cr"):
            partes.append(" " if filho.get(_W + "type") in ("page", "column") else "\n")
        elif filho.tag == _W + "noBreakHyphen":
            partes.append("-")
        elif filho.tag in (_W + "drawing", _W + "pict"):
            partes.append(IMAGEM)
            figuras.append(midia.figura(filho))
        elif filho.tag == _MC + "AlternateContent":
            escolha = filho.find(_MC + "Choice")
            dentro = list(escolha) if escolha is not None else []
            if len(dentro) != 1 or dentro[0].tag != _W + "drawing":
                raise MinutaInvalida("A minuta tem símbolo ou forma especial do Word. Insira à mão.")
            partes.append(IMAGEM)
            figuras.append(midia.figura(dentro[0]))
        elif filho.tag not in _NEUTROS:
            raise MinutaInvalida("A minuta tem um elemento do Word que não sei copiar sem risco. Insira à mão.")
    return "".join(partes)


def _paragrafo(no: ElementTree.Element, estilos: _Estilos, numeracao: _Numeracao, midia: _Midia) -> Paragrafo:
    props = no.find(_W + "pPr")
    estilo = _valor(props, "pStyle") or estilos.padrao
    trechos: list[Trecho] = []
    figuras: list[Figura] = []
    realce = False
    for trecho in _filhos(no, "r"):
        texto = _INVISIVEIS.sub("", _texto_do_trecho(trecho, midia, figuras))
        if not texto:
            continue
        rpr = trecho.find(_W + "rPr")
        proprio = _valor(rpr, "rStyle")

        def tem(nome: str) -> bool:
            direto = _ligado(rpr, nome)
            return estilos.ligado(nome, proprio, estilo) if direto is None else direto

        if texto.strip():
            if tem("vanish") or tem("specVanish"):
                raise MinutaInvalida("A minuta tem texto oculto. Confira no Word.")
            if tem("strike") or tem("dstrike"):
                raise MinutaInvalida("A minuta tem texto riscado. Confira no Word se ele deve sair.")
            if tem("smallCaps"):
                raise MinutaInvalida("A minuta tem versalete (maiúsculas pequenas). Troque no Word ou insira à mão.")
            cor = (_valor(rpr, "color") or estilos.valor("color", proprio, estilo) or "auto").lower()
            fundo = (_valor(rpr, "highlight") or "none").lower()
            realce = realce or cor not in ("auto", "000000") or fundo != "none"
        if tem("caps"):
            texto = IMAGEM.join(p.upper() for p in texto.split(IMAGEM))
        vertical = _valor(rpr, "vertAlign") or estilos.valor("vertAlign", proprio, estilo)
        novo = Trecho(
            texto,
            negrito=tem("b"),
            italico=tem("i"),
            sublinhado=(_valor(rpr, "u") or estilos.valor("u", proprio, estilo) or "none") != "none",
            posicao={"superscript": "sup", "subscript": "sub"}.get(vertical or "", ""),
        )
        if trechos and replace(trechos[-1], texto="") == replace(novo, texto=""):
            trechos[-1] = replace(novo, texto=trechos[-1].texto + texto)
        else:
            trechos.append(novo)
    num = props.find(_W + "numPr") if props is not None else None
    num = num if num is not None else estilos.numeracao(estilo)
    numerado = num is not None and _valor(num, "numId") != "0"
    if numerado:
        if not any(t.texto.strip() for t in trechos):
            raise MinutaInvalida("A minuta tem uma linha vazia com número automático. Apague essa linha no Word.")
        rotulo, negrito = numeracao.rotulo(num)
        if negrito is None:
            negrito = _ligado(props.find(_W + "rPr") if props is not None else None, "b")
        trechos[:0] = [Trecho(rotulo, negrito=estilos.ligado("b", estilo) if negrito is None else negrito), Trecho(" ")]
    recuo = 0 if numerado else estilos.medida(props, estilo, "left", "start") - estilos.medida(props, estilo, "hanging")
    comentario = next(no.iter(_W + "commentReference"), None) is not None
    return Paragrafo(tuple(trechos), recuo, realce, comentario, tuple(figuras))


def ler_docx(caminho: Path) -> list[Paragrafo]:
    try:
        with zipfile.ZipFile(caminho) as pacote:
            documento = _xml(pacote, "word/document.xml")
            estilos = _Estilos(_xml(pacote, "word/styles.xml"))
            numeracao = _Numeracao(_xml(pacote, "word/numbering.xml"))
            midia = _Midia(pacote)
    except (OSError, zipfile.BadZipFile, ElementTree.ParseError) as erro:
        raise MinutaInvalida("Não foi possível ler o arquivo Word.") from erro
    if documento is None:
        raise MinutaInvalida("O arquivo não é um documento do Word.")
    corpo = documento.find(_W + "body")
    if corpo is None:
        raise MinutaInvalida("O arquivo não é um documento do Word.")
    _recusar_o_que_mudaria_o_texto(corpo)
    paragrafos = [_paragrafo(no, estilos, numeracao, midia) for no in _filhos(corpo, "p")]
    if not any(f.solta for p in paragrafos for f in p.figuras):
        return paragrafos
    coberta = Figura(motivo="pode ter forma ou tarja por cima", solta=True)
    return [replace(p, figuras=tuple(f if f.motivo else coberta for f in p.figuras)) for p in paragrafos]


# --- partes do voto ---


def _sem_acento(texto: str) -> str:
    base = unicodedata.normalize("NFD", limpar(texto).upper())
    return "".join(c for c in base if not unicodedata.combining(c))


def dividir(paragrafos: list[Paragrafo]) -> Voto:
    """Separa ementa, "Vistos", relatório e fundamentação pelos marcadores XXX."""
    textos = [_sem_acento(p.texto) for p in paragrafos]
    posicoes = []
    for marcador in MARCADORES:
        achados = [i for i, t in enumerate(textos) if t == marcador]
        if len(achados) != 1 or sum(marcador in t for t in textos) != 1:
            raise MinutaInvalida(f"O marcador \"{marcador}\" deveria aparecer uma vez, sozinho na linha.")
        posicoes.append(achados[0])
    if posicoes != sorted(posicoes):
        raise MinutaInvalida("Os marcadores XXX estão fora de ordem.")
    ini_e, fim_e, ini_r, fim_r, ini_f, fim_f = posicoes

    def entre(a: int, b: int) -> tuple[Paragrafo, ...]:
        return tuple(p for p in paragrafos[a + 1 : b] if not p.vazio)

    if entre(fim_r, ini_f):
        raise MinutaInvalida("Há texto entre o fim do relatório e o início da fundamentação.")
    voto = Voto(entre(ini_e, fim_e), entre(fim_e, ini_r), entre(ini_r, fim_r), entre(ini_f, fim_f), entre(-1, ini_e), entre(fim_f, len(paragrafos)))
    for nome, parte in voto.partes().items():
        if not parte:
            raise MinutaInvalida(f"A parte \"{nome}\" está vazia.")
    if not _sem_acento(voto.vistos[0].texto).startswith("VISTOS"):
        raise MinutaInvalida("O parágrafo depois da ementa não começa com \"Vistos\".")
    return voto


_INICIO = re.compile(r"1\.(?!\d)")
_DATA = re.compile(r"CURITIBA, \d{1,2}[ºO°]? DE [A-Z]+ DE \d{4}\.?")
_CARGO = re.compile(r"DESEMBARGADORA?")
_ASSINADO = re.compile(r"\(?(?:DOCUMENTO )?DATADO E ASSINADO (?:DIGITAL|ELETRONICA)MENTE\.?\)?\.?")
_CARA_DE_ASSINATURA = re.compile(r"CURITIBA\b|\(?(?:DOCUMENTO )?(?:DATADO|ASSINADO)\b|(?:DESEMBARGADOR|RELATOR|JUIZ|MAGISTRAD)A?\b")
_A_PREENCHER = "INSIRA O TEXTO AQUI"


def separar_decisao(paragrafos: list[Paragrafo], relator: str) -> Decisao:
    """Decisão monocrática ou despacho: do item "1." até antes da data e da assinatura.

    O nome antes do cargo tem de ser o de `relator`; sobra de assinatura no texto para a leitura.
    """
    nome = _sem_acento(relator)
    if not nome:
        raise MinutaInvalida("Faltou o nome da assinatura.")
    cheios = [p for p in paragrafos if not p.vazio]
    textos = [_sem_acento(p.texto) for p in cheios]
    if any("XXX" in t for t in textos):
        raise MinutaInvalida("A minuta tem marcadores XXX: parece voto, não decisão monocrática nem despacho.")
    inicio = next((i for i, t in enumerate(textos) if _INICIO.match(t)), None)
    if inicio is None:
        raise MinutaInvalida("Não achei o item \"1.\" da minuta.")
    fim = len(textos)
    if _ASSINADO.fullmatch(textos[fim - 1]):
        fim -= 1
    if _CARGO.fullmatch(textos[fim - 1]):
        if textos[fim - 2] != nome:
            raise MinutaInvalida("O nome na assinatura da minuta não é o informado.")
        fim -= 2
    while fim > inicio and (_ASSINADO.fullmatch(textos[fim - 1]) or _DATA.fullmatch(textos[fim - 1])):
        fim -= 1
    corpo = tuple(cheios[inicio:fim])
    linhas = [_sem_acento(x) for p in corpo for x in p.linhas]
    no_meio = any(r.fullmatch(x) for x in linhas for r in (_CARGO, _ASSINADO))
    no_fim = any(_CARA_DE_ASSINATURA.match(x) or (nome in x and len(x) < len(nome) + 30) for x in linhas[-4:])
    if not corpo or no_meio or no_fim:
        raise MinutaInvalida("Sobrou data ou assinatura no texto da minuta. Confira o fim do arquivo.")
    return Decisao(corpo, tuple(cheios[:inicio]), tuple(cheios[fim:]))


def e_citacao(paragrafo: Paragrafo) -> bool:
    return paragrafo.recuo >= RECUO_CITACAO


def para_html(paragrafos: tuple[Paragrafo, ...], citacoes: bool = True, primeira_imagem: int = 1) -> str:
    """HTML simples. `data-papel` diz onde aplicar o estilo "Citação" (nunca na ementa: `citacoes=False`).

    O lugar de cada imagem vira "[[IMAGEM 1]]", "[[IMAGEM 2]]", na ordem da minuta.
    """
    linhas = []
    numero = count(primeira_imagem)
    for p in paragrafos:
        corpo = ""
        for t in p.trechos:
            miolo = t.texto.strip()
            pedaco = html.escape(miolo, quote=False).replace("\n", "<br>")
            for ligado, tag in ((t.posicao, t.posicao), (t.sublinhado, "u"), (t.italico, "em"), (t.negrito, "strong")):
                if ligado and miolo:
                    pedaco = f"<{tag}>{pedaco}</{tag}>"
            # Espaço das pontas fica fora do negrito: dentro dele, a prévia do Projudi mostrou "1.Texto".
            antes, depois = (t.texto.split(miolo, 1)) if miolo else (t.texto, "")
            corpo += antes.replace("\n", "<br>") + pedaco + depois.replace("\n", "<br>")
        corpo = re.sub(re.escape(IMAGEM), lambda _: f"[[IMAGEM {next(numero)}]]", corpo)
        papel = "citacao" if citacoes and e_citacao(p) else "texto"
        linhas.append(f'<p data-papel="{papel}">{corpo.strip()}</p>')
    # Só ASCII (acento vira entidade): o Set-Clipboard -AsHtml do PowerShell 5.1 estraga acento em UTF-8.
    # Sem quebra entre os parágrafos: ao colar, ela virava um parágrafo vazio no meio do texto.
    return "".join(linhas).encode("ascii", "xmlcharrefreplace").decode("ascii")


# --- conferência ---


@dataclass(frozen=True)
class Diferenca:
    parte: str
    linha: int  # linha com texto, contada a partir de 1 dentro da parte
    esperado: str
    achado: str


@dataclass(frozen=True)
class ImagemNoEditor:
    antes: str  # texto do editor antes e depois da imagem
    depois: str
    largura: float  # como aparece no editor
    altura: float
    original: tuple[int, int]  # largura e altura do arquivo que está no Projudi
    cabecalho: bool = False


def ler_imagens(texto: str) -> list[ImagemNoEditor]:
    """Lê a captura das imagens do editor (JSON), com o brasão do cabeçalho marcado."""
    try:
        dados = json.loads(texto)
        dados = json.loads(dados) if isinstance(dados, str) else dados
        return [
            ImagemNoEditor(
                str(d["antes"]), str(d["depois"]), float(d["largura"]), float(d["altura"]),
                (int(d["original"][0]), int(d["original"][1])), d["cabecalho"] is True,
            )
            for d in dados
        ]
    except (ValueError, TypeError, KeyError, IndexError) as erro:
        raise MinutaInvalida("A captura das imagens do editor não está como o esperado.") from erro


def _junto(texto: str) -> str:
    return "".join(limpar(texto).split())


def _conferir_imagens(voto: Voto | Decisao, achadas: list[ImagemNoEditor]) -> list[Diferenca]:
    """Quantidade, lugar (texto vizinho) e tamanho de cada imagem, na ordem. O conteúdo não é comparado."""
    if sum(x.cabecalho for x in achadas) > 1:
        return [Diferenca("imagens (há mais que o brasão no cabeçalho)", 1, "", "")]
    achadas = [x for x in achadas if not x.cabecalho]
    if achadas and any(f.solta for parte in voto.partes().values() for p in parte for f in p.figuras):
        return []  # o usuário pode ter juntado imagem e tarja numa só: quem confere é ele, na prévia
    if len(achadas) != voto.imagens:
        return [Diferenca("imagens (quantidade)", 1, str(voto.imagens), str(len(achadas)))]
    diferencas, i = [], 0
    for parte in voto.partes().values():
        figuras = [f for p in parte for f in p.figuras]
        pedacos = [_junto(x) for x in "\n".join(p.texto for p in parte).split(IMAGEM)]
        for k, figura in enumerate(figuras):
            antes, depois = "".join(pedacos[: k + 1])[-40:], "".join(pedacos[k + 1 :])[:40]
            achada = achadas[i]
            i += 1
            if not (_junto(achada.antes).endswith(antes) and _junto(achada.depois).startswith(depois)):
                diferencas.append(Diferenca(f"imagem {i} (fora do lugar)", 1, "", ""))
            if figura.largura and achada.original != (figura.largura, figura.altura):
                diferencas.append(Diferenca(f"imagem {i} (parece ser outra: o arquivo tem outro tamanho)", 1, "", ""))
            if round(achada.largura) != LARGURA_IMAGEM:
                diferencas.append(Diferenca(f"imagem {i} (largura)", 1, str(LARGURA_IMAGEM), str(round(achada.largura))))
            largura, altura = achada.original
            if not largura or abs(achada.altura - achada.largura * altura / largura) > 2:
                diferencas.append(Diferenca(f"imagem {i} (esticada ou não carregada)", 1, "", ""))
    return diferencas


_RESERVADO = re.compile(r"XXX RESERVADO SISTEMA - [A-Z ]+ XXX")


def _sobra_no_fim(depois: tuple[Paragrafo, ...], relator: str) -> bool:
    """Depois do último marcador só cabem as linhas do sistema e a assinatura (nome e cargo)."""
    livres = [t for t in (_sem_acento(p.texto) for p in depois) if not _RESERVADO.fullmatch(t)]
    nome = _sem_acento(relator)
    return not nome or livres not in ([nome, "DESEMBARGADORA"], [nome, "DESEMBARGADOR"])


def _linhas(texto: str) -> list[str]:
    return [x for x in map(limpar, texto.splitlines()) if x]


def _decisao_no_projudi(texto: str, modelo: str, relator: str) -> tuple[Decisao, bool, bool]:
    """Texto do editor, separado com a ajuda do modelo vazio, capturado antes de colar.

    Devolve também se o cabeçalho é o do modelo e se o fim é só data, nome e cargo.
    """
    linhas, base = _linhas(texto), _linhas(modelo)
    lugar = [i for i, x in enumerate(base) if _A_PREENCHER in _sem_acento(x)]
    if len(lugar) != 1 or len(base) < lugar[0] + 2 or not _DATA.fullmatch(_sem_acento(base[lugar[0] + 1])):
        raise MinutaInvalida("A captura do modelo vazio não está como o esperado.")
    if any("XXX" in _sem_acento(x) for x in linhas):
        raise MinutaInvalida("Ainda há resto de \"XXX INSIRA O TEXTO AQUI XXX\" no editor.")
    topo, data = lugar[0], base[lugar[0] + 1]
    fim = next((i for i in range(len(linhas) - 1, topo - 1, -1) if linhas[i] == data), None)
    if fim is None:
        raise MinutaInvalida("Não achei no editor a data do modelo.")
    partes = [tuple(Paragrafo((Trecho(x),)) for x in p) for p in (linhas[topo:fim], linhas[:topo], linhas[fim:])]
    assinatura = [_sem_acento(x) for x in linhas[fim + 1 :]]
    nome = _sem_acento(relator)
    fim_certo = bool(nome) and assinatura in ([nome, "DESEMBARGADORA"], [nome, "DESEMBARGADOR"])
    return Decisao(*partes), linhas[:topo] == base[:topo], fim_certo


def comparar(
    voto: Voto | Decisao, texto_do_projudi: str, processo: str, imagens: list[ImagemNoEditor], relator: str, modelo: str = ""
) -> list[Diferenca]:
    """Compara linha a linha. Só ignora linhas vazias, espaços repetidos e caracteres invisíveis.

    Confere também o número do processo no cabeçalho, a assinatura no fim e as imagens
    inseridas no texto (quantidade, lugar e tamanho). Na monocrática e no despacho, `modelo` é o texto do editor antes de colar.
    """
    topo_certo = True
    if isinstance(voto, Decisao):
        projudi, topo_certo, fim_certo = _decisao_no_projudi(texto_do_projudi, modelo, relator)
    else:
        projudi = dividir([Paragrafo((Trecho(x),)) for x in _linhas(texto_do_projudi)])
        fim_certo = not _sobra_no_fim(projudi.depois, relator)
    diferencas = []
    if not cita_so_o_processo(processo, projudi.antes):
        diferencas.append(Diferenca("cabeçalho (número do processo)", 1, "", ""))
    elif not topo_certo:
        diferencas.append(Diferenca("cabeçalho (texto a mais ou alterado antes do item 1)", 1, "", ""))
    for nome, parte in voto.partes().items():
        esperado = [x for p in parte for x in p.linhas]
        achado = [p.texto for p in projudi.partes()[nome]]  # sobra de "[[IMAGEM]]" também é diferença
        for i in range(max(len(esperado), len(achado))):
            a = esperado[i] if i < len(esperado) else ""
            b = achado[i] if i < len(achado) else ""
            if a != b:
                diferencas.append(Diferenca(nome, i + 1, a, b))
                break
    if not fim_certo:
        diferencas.append(Diferenca("fim (assinatura ou texto a mais)", 1, "", ""))
    return diferencas + _conferir_imagens(voto, imagens)


def _igual(curto: str, achado: tuple[str, str, str, str]) -> bool:
    a = _NUMERO_CURTO.fullmatch(limpar(curto))
    numero, digito, ano, tribunal = achado
    return bool(a) and tribunal == _TJPR and (int(a[1]), a[2], a[3]) == (int(numero), digito, ano)


def mesmo_processo(curto: str, completo: str) -> bool:
    """O número curto da planilha é exatamente o do CNJ (sem os zeros), nunca só um pedaço dele."""
    achados = _NUMERO_CNJ.findall(completo)
    return len(achados) == 1 and _igual(curto, achados[0])


def cita_so_o_processo(curto: str, paragrafos: tuple[Paragrafo, ...]) -> bool:
    """Há número de processo nesses parágrafos e todos são o do `curto`."""
    achados = [n for p in paragrafos for n in _NUMERO_CNJ.findall(p.texto)]
    return bool(achados) and all(_igual(curto, n) for n in achados)


# --- resultado (sugestão; o usuário confirma sempre) ---

_RECURSO = r"(?:apelacao(?: civel)?|agravo de instrumento|agravo interno|recurso(?: de apelacao)?)(?: conhecid[oa] e)?"
_ED = r"embargos de declaracao(?: conhecidos e)?"
# Frase inteira, de lista fechada: qualquer outra redação fica sem sugestão.
_RESULTADOS = (
    (re.compile(rf"{_RECURSO} (?:desprovid[oa]|nao provid[oa])"), (239, "Não provimento")),
    (re.compile(rf"{_RECURSO} (?:parcialmente provid[oa]|provid[oa] em parte)"), (238, "Provimento em parte")),
    (re.compile(rf"{_RECURSO} provid[oa]"), (237, "Provimento")),
    (re.compile(rf"{_ED} (?:parcialmente acolhidos|acolhidos em parte)"), (871, "Acolhimento em parte de Embargos de Declaração")),
)
_FALA_DE_RESULTADO = re.compile(r"\b(?:des)?(?:provid[oa]s?|acolhid[oa]s?|conhecid[oa]s?)\b|\b(?:rejeitad|prejudicad|improvid)[oa]s?\b|\b(?:des|im)?provimento\b")


def sugerir_movimento(voto: Voto) -> tuple[int, str] | None:
    """Sugere o "Tipo Movimento" pela última linha da ementa. None = procurar no Projudi e perguntar.

    Só cobre os códigos que o usuário informou em 2026-12-27.
    """
    linhas = [_sem_acento(x).lower().rstrip(". ") for p in voto.ementa for x in p.linhas]
    if not linhas or any(_FALA_DE_RESULTADO.search(x) for x in linhas[:-1]):
        return None  # mais de um resultado na ementa
    return next((r for padrao, r in _RESULTADOS if padrao.fullmatch(linhas[-1])), None)


_DESPACHO_ESPECIAL = re.compile(
    r"\bdiligencia(?!s necessarias)|\bsobrest|\bredistribu|\bhomolog|\bsuspen(?:d|s(?!iv))|\bsuspei|\bimpedi(?:d|m)"
    r"|\baguarde|\bremet|\bdeclin|\bconheco|\b(?:in)?defir|\bprovimento|\bprejudicad|\bconced"
)


def sugerir_movimento_despacho(despacho: Decisao) -> tuple[int, str] | None:
    """Mero expediente é o caso normal (usuário, 2026-12-28). None = o texto pede outro código: perguntar."""
    if any(_DESPACHO_ESPECIAL.search(_sem_acento(p.texto).lower()) for p in despacho.corpo):
        return None
    return 11010, "Despacho - Mero expediente"
