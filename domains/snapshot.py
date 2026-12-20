"""Leitura da resposta de `browser_snapshot` do Playwright MCP (@playwright/mcp 0.0.88).

Formato conferido de verdade (MCP headless contra o Projudi falso de `tests/fixtures/`):

    ### Page
    - Page URL: http://127.0.0.1:5000/projudi/mesa
    - Page Title: ...
    ### Snapshot r4
    ```yaml
    - generic [ref=f2e1]:
      - iframe [active] [ref=f2e4]:
        - /baseURI: http://127.0.0.1:5000/projudi/lista?x=1
        - generic [ref=f3e2]:
          - cell "Tipo de Conclusão:" [ref=f3e10]
          - cell "Despacho" [ref=f3e11]:
            - combobox [ref=f3e12]:
              - option "Selecione"
              - option "Despacho" [selected]
          - link "Recebimento" [ref=f3e27] [cursor=pointer]:
            - /url: javascript:ordenar('dataRecebimento','ASC')
          - paragraph [ref=f3e19]: 3 registro(s) encontrado(s)
    ```

- Cada linha `- papel "nome" [marca] [ref=...]` vira um `No`; a indentação dá a árvore.
- O conteúdo dos iframes vem dentro do nó `iframe`, com refs próprias (`f3e12`) e a linha `/baseURI`.
- As refs se repetem depois que o quadro recarrega (a mesma `f3e3` vira outro elemento): nunca
  use ref de uma leitura antiga.

LGPD: o texto lido fica só na memória, durante a conferência. Nada daqui vai para log, resposta,
mensagem de erro ou disco.
"""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from urllib.parse import urlsplit

_ITEM = re.compile(r"^(?P<recuo> *)- (?P<resto>.*)$")
_CABECA = re.compile(
    r'^(?P<papel>/?[A-Za-z][\w-]*)'
    r'(?:\s+"(?P<nome>(?:[^"\\]|\\.)*)")?'
    r'(?P<marcas>(?:\s+\[[^\]]*\])*)'
    r'(?P<fim>:(?:\s+(?P<valor>.*))?)?$'
)
_MARCA = re.compile(r"\[([^\]]*)\]")
_URL_PAGINA = re.compile(r"^- Page URL: (?P<url>\S+)\s*$", re.M)
_BLOCO = re.compile(r"```yaml\n(?P<yaml>.*?)\n```", re.S)


def normalizar(texto: str) -> str:
    """Sem diferença de caixa, acento e espaços (ex.: '10ª  Câmara Cível' == '10ª CÂMARA CÍVEL')."""
    sem_acento = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    return " ".join(sem_acento.casefold().split())


def _escalar(valor: str) -> str:
    """Valor YAML simples: entre aspas duplas (escapes de JSON), simples ('' vira ') ou cru."""
    valor = valor.strip()
    if len(valor) >= 2 and valor[0] == valor[-1] == '"':
        try:
            texto = json.loads(valor)
        except ValueError:
            return valor[1:-1]
        return texto if isinstance(texto, str) else valor[1:-1]
    if len(valor) >= 2 and valor[0] == valor[-1] == "'":
        return valor[1:-1].replace("''", "'")
    return valor


def _nome(bruto: str | None) -> str:
    if bruto is None:
        return ""
    try:
        return json.loads(f'"{bruto}"')
    except ValueError:
        return bruto


@dataclass
class No:
    indice: int
    nivel: int
    papel: str
    nome: str = ""
    valor: str = ""  # texto depois de ": " na mesma linha (ex.: `paragraph: texto`, `/url: ...`)
    ref: str | None = None
    marcas: frozenset[str] = frozenset()
    pai: int | None = None
    filhos: list[int] = field(default_factory=list)
    url: str = ""  # valor do filho `/url` (links)
    base: str = ""  # endereço do documento (quadro) em que o nó está

    @property
    def texto(self) -> str:
        return self.nome or self.valor

    @property
    def selecionado(self) -> bool:
        return "selected" in self.marcas


@dataclass
class Pagina:
    url: str  # endereço da aba (documento principal)
    nos: list[No]

    @property
    def host(self) -> str:
        return host_de(self.url)

    @property
    def esquema(self) -> str:
        try:
            return urlsplit(self.url).scheme
        except ValueError:
            return ""

    # --- consultas na árvore ---

    def ancestrais(self, no: No):
        atual = no.pai
        while atual is not None:
            yield self.nos[atual]
            atual = self.nos[atual].pai

    def descendentes(self, no: No) -> list[No]:
        """Descendentes em ordem de documento."""
        achados: list[No] = []
        pilha = list(reversed(no.filhos))
        while pilha:
            atual = self.nos[pilha.pop()]
            achados.append(atual)
            pilha.extend(reversed(atual.filhos))
        return achados

    def dentro_de_combobox(self, no: No) -> bool:
        return any(a.papel in ("combobox", "listbox") for a in self.ancestrais(no))

    def com_papel(self, *papeis: str) -> list[No]:
        return [n for n in self.nos if n.papel in papeis]

    def opcoes(self, caixa: No) -> list[No]:
        return [n for n in self.descendentes(caixa) if n.papel == "option"]

    def quadro(self, no: No) -> No | None:
        """O iframe mais próximo acima do nó (None se o nó está no documento principal)."""
        return next((a for a in self.ancestrais(no) if a.papel == "iframe"), None)

    def assinatura(self, ref_quadro: str | None = None) -> str:
        """Resumo sem refs nem marcas de foco: muda quando o conteúdo recarrega com outra coisa.

        Com `ref_quadro`, só o conteúdo desse iframe (um relógio no topo da página não conta como
        recarga). Se o iframe sumiu, devolve "" (conta como mudança).
        """
        if ref_quadro is None:
            partes, nos = [self.url], self.nos
        else:
            quadro = next((n for n in self.nos if n.papel == "iframe" and n.ref == ref_quadro), None)
            if quadro is None:
                return ""
            nos = self.descendentes(quadro)
            partes = [nos[0].base if nos else ""]
        for n in nos:
            marcas = sorted(m for m in n.marcas if m != "active" and not m.startswith(("ref=", "cursor=")))
            partes.append(f"{n.nivel}|{n.papel}|{n.nome}|{n.valor}|{n.url}|{','.join(marcas)}")
        return "\n".join(partes)


def host_de(url: str) -> str:
    """host[:porta] em minúsculas, ou "" se não der para ler (ou se tiver usuário na URL)."""
    try:
        partes = urlsplit(url)
        if partes.username is not None or partes.password is not None or not partes.hostname:
            return ""
        porta = partes.port
    except ValueError:
        return ""
    return partes.hostname.lower() + (f":{porta}" if porta is not None else "")


def ler(resposta: str) -> Pagina:
    """Monta a página a partir do texto da resposta. Sem bloco yaml, a página vem sem nós."""
    achou_url = _URL_PAGINA.search(resposta)
    url = achou_url.group("url") if achou_url else ""
    bloco = _BLOCO.search(resposta.replace("\r\n", "\n"))
    nos: list[No] = []
    if bloco:
        nos = _arvore(bloco.group("yaml").split("\n"), url)
    return Pagina(url, nos)


def _arvore(linhas: list[str], url_pagina: str) -> list[No]:
    nos: list[No] = []
    pilha: list[No] = []  # ancestrais abertos
    base_dos_filhos: dict[int, str] = {}  # iframe -> /baseURI
    for linha in linhas:
        item = _ITEM.match(linha)
        if not item:
            continue  # continuação de texto longo: ignorada
        nivel = len(item.group("recuo")) // 2
        cabeca = _CABECA.match(item.group("resto"))
        if not cabeca:
            papel, nome, marcas, valor = "text", "", frozenset(), _escalar(item.group("resto"))
        else:
            papel = cabeca.group("papel")
            nome = _nome(cabeca.group("nome"))
            marcas = frozenset(m.strip() for m in _MARCA.findall(cabeca.group("marcas") or ""))
            valor = _escalar(cabeca.group("valor") or "")
        while pilha and pilha[-1].nivel >= nivel:
            pilha.pop()
        pai = pilha[-1] if pilha else None
        if pai is not None and papel == "/url":
            pai.url = valor
            continue
        if pai is not None and papel == "/baseURI":
            base_dos_filhos[pai.indice] = valor
            continue
        if papel.startswith("/"):
            continue  # outras propriedades (/placeholder etc.) não interessam
        ref = next((m[4:] for m in marcas if m.startswith("ref=")), None)
        base = url_pagina
        for ancestral in reversed(pilha):
            if ancestral.indice in base_dos_filhos:
                base = base_dos_filhos[ancestral.indice]
                break
        no = No(len(nos), nivel, papel, nome, valor, ref, marcas, pai.indice if pai else None, base=base)
        if pai is not None:
            pai.filhos.append(no.indice)
        nos.append(no)
        pilha.append(no)
    return nos
