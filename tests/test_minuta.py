"""Minuta (voto, monocrática e despacho): leitura do .docx, partes e conferência. Só dados fictícios, montados aqui."""
import importlib.util
import html
import json
import struct
import zipfile
from dataclasses import replace

import pytest

from core.config import RAIZ
from domains import minuta as v

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
# Montado em pedaços: o bloqueio do commit recusa número no formato do CNJ, mesmo fictício.
CNJ = "0001234" + "-56.2026" + ".8.16" + ".0000"


def p(texto="", ppr="", rpr="", extra=""):
    return f'<w:p><w:pPr>{ppr}</w:pPr><w:r><w:rPr>{rpr}</w:rPr><w:t xml:space="preserve">{texto}</w:t>{extra}</w:r></w:p>'


CURTO = "1234-56.2026"
RELATORA = "Fulana F. Tal"
TOPO = [f"Autos nº. {CNJ}", f"Recurso:\t{CNJ} Ap", "1. Parte Fictícia Ltda."]  # nome que começa com "1."
DATA = "Curitiba, 28 de dezembro de 2026."
MODELO = "\n".join([*TOPO, "XXXXXXXXXX INSIRA O TEXTO AQUI XXXXXXXXXX", DATA, "Desembargadora Fulana F. Tal", "Magistrada"])
CITACAO = '<w:ind w:left="2268"/>'


def corpo_padrao(resultado="Embargos de Declaração acolhidos em parte.", fundamentacao=""):
    return [
        p(f"Embargos fictícios nº {CNJ} ED"),
        p("XXX INICIO EMENTA XXX"),
        p("EMBARGOS DE TESTE – MATÉRIA FICTÍCIA.", CITACAO),
        p(resultado, CITACAO),
        p("XXX FIM EMENTA XXX"),
        p(),
        p("Vistos, relatados e discutidos estes autos fictícios."),
        p("XXX INICIO RELATORIO XXX"),
        '<w:p><w:r><w:rPr><w:b/></w:rPr><w:t xml:space="preserve">1. </w:t></w:r><w:r><w:t>Relatório &lt;fictício&gt;.</w:t></w:r></w:p>',
        p("XXX FIM RELATORIO XXX"),
        p("XXX INICIO FUNDAMENTACAO XXX"),
        p("2. Fundamento.", '<w:ind w:firstLine="1134"/>'),
        p("Trecho citado.", CITACAO, "<w:i/>"),
        fundamentacao,
        p("3. Conclusão."),
        p("XXX FIM FUNDAMENTACAO XXX"),
    ]


def docx(tmp_path, corpo, estilos=None, numeracao=None, midia=None):
    caminho = tmp_path / "minuta.docx"
    with zipfile.ZipFile(caminho, "w") as z:
        z.writestr("word/document.xml", f'<w:document xmlns:w="{W}"><w:body>{"".join(corpo)}</w:body></w:document>')
        if midia:
            rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"
            linhas = "".join(f'<Relationship Id="{k}" Type="{rel}" Target="media/{k}.bin"/>' for k in midia)
            z.writestr("word/_rels/document.xml.rels", f"<Relationships>{linhas}</Relationships>")
            for k, dados in midia.items():
                z.writestr(f"word/media/{k}.bin", dados)
        if numeracao:
            z.writestr("word/numbering.xml", f'<w:numbering xmlns:w="{W}">{numeracao}</w:numbering>')
        if estilos:
            z.writestr("word/styles.xml", f'<w:styles xmlns:w="{W}">{estilos}</w:styles>')
    return caminho


def ler(tmp_path, corpo=None, estilos=None):
    return v.dividir(v.ler_docx(docx(tmp_path, corpo or corpo_padrao(), estilos)))


def texto_projudi(voto):
    junta = lambda parte: "\n\n".join(x.texto for x in parte)  # noqa: E731
    m = v.MARCADORES
    return "\n".join([
        f"Autos nº. {CNJ}", m[0], junta(voto.ementa), m[1], junta(voto.vistos), m[2], junta(voto.relatorio), m[3],
        m[4], junta(voto.fundamentacao), m[5], "XXX RESERVADO SISTEMA - RESULTADO XXX", "Fulana F. Tal", "Desembargadora",
    ])


def no_editor(voto, largura=600):
    """As imagens como o editor deveria mostrá-las."""
    achadas = []
    for parte in voto.partes().values():
        pedacos = "\n".join(x.texto for x in parte).split(v.IMAGEM)
        for k, f in enumerate(f for x in parte for f in x.figuras):
            achadas.append(v.ImagemNoEditor("".join(pedacos[: k + 1]), "".join(pedacos[k + 1 :]), largura, largura * (f.altura or 1) / (f.largura or 1), (f.largura or 1, f.altura or 1)))
    return achadas


def comparar(voto, texto, imagens=None):
    return v.comparar(voto, texto, CURTO, no_editor(voto) if imagens is None else imagens, RELATORA, MODELO)


def test_separa_partes_e_citacao(tmp_path):
    voto = ler(tmp_path)
    assert [len(x) for x in voto.partes().values()] == [2, 1, 1, 3]
    assert [v.e_citacao(x) for x in voto.fundamentacao] == [False, True, False]


def test_html_mantem_negrito_italico_e_escapa(tmp_path):
    voto = ler(tmp_path)
    assert v.para_html(voto.relatorio) == '<p data-papel="texto"><strong>1.</strong> Relat&#243;rio &lt;fict&#237;cio&gt;.</p>'
    assert '<p data-papel="citacao"><em>Trecho citado.</em></p>' in v.para_html(voto.fundamentacao)


def test_recuo_e_italico_herdados_do_estilo(tmp_path):
    estilos = (
        '<w:style w:type="paragraph" w:styleId="Base"><w:pPr><w:ind w:left="2268"/></w:pPr><w:rPr><w:i/></w:rPr></w:style>'
        '<w:style w:type="paragraph" w:styleId="Cita"><w:basedOn w:val="Base"/></w:style>'
    )
    voto = ler(tmp_path, corpo_padrao(fundamentacao=p("Herdado.", '<w:pStyle w:val="Cita"/>')), estilos)
    assert v.e_citacao(voto.fundamentacao[2]) and voto.fundamentacao[2].trechos[0].italico


def test_igual_ignora_so_espacos_e_invisiveis(tmp_path):
    voto = ler(tmp_path)
    texto = texto_projudi(voto).replace("Fundamento.", "Fundamento.\u200b\u00a0 ")
    assert comparar(voto, texto) == []


@pytest.mark.parametrize(("de", "para", "parte"), [
    ("EMBARGOS DE TESTE", "MBARGOS DE TESTE", "ementa"),  # erro real: primeira letra perdida ao copiar
    ("3. Conclusão.", "3. Conclusão", "fundamentacao"),
    ("autos fictícios", "autos ficticios", "vistos"),
    ("Trecho citado.", "", "fundamentacao"),
])
def test_aponta_qualquer_diferenca(tmp_path, de, para, parte):
    voto = ler(tmp_path)
    assert [d.parte for d in comparar(voto, texto_projudi(voto).replace(de, para))] == [parte]


def test_imagem_nao_inserida_e_diferenca(tmp_path):
    voto = ler(tmp_path, corpo_padrao(fundamentacao=p(extra="<w:drawing/>")))
    assert voto.imagens == 1 and "[[IMAGEM 1]]" in v.para_html(voto.fundamentacao)
    com_marca = texto_projudi(voto)
    assert [d.parte for d in comparar(voto, com_marca)] == ["fundamentacao"]
    assert comparar(voto, com_marca.replace("[[IMAGEM]]", "")) == []
    assert [d.parte for d in comparar(voto, com_marca.replace("[[IMAGEM]]", ""), [])] == ["imagens (quantidade)"]


def test_imagem_fica_no_lugar(tmp_path):
    r = "<w:p><w:r><w:t>antes </w:t></w:r><w:r><w:drawing/></w:r><w:r><w:t> depois</w:t></w:r></w:p>"
    assert "antes [[IMAGEM 1]] depois" in v.para_html(ler(tmp_path, corpo_padrao(fundamentacao=r)).fundamentacao)


def test_caixa_alta_sobrescrito_e_quebra(tmp_path):
    extra = p("silva", rpr="<w:caps/>") + p("2", rpr='<w:vertAlign w:val="superscript"/>') + p("art. 1", extra="<w:br/><w:t>art. 2</w:t>")
    voto = ler(tmp_path, corpo_padrao(fundamentacao=extra))
    saida = v.para_html(voto.fundamentacao)
    assert "SILVA" in saida and "<sup>2</sup>" in saida and "art. 1<br>art. 2" in saida
    certo = texto_projudi(voto)
    assert comparar(voto, certo) == []
    assert [d.parte for d in comparar(voto, certo.replace("art. 1\nart. 2", "art. 1 art. 2"))] == ["fundamentacao"]
    assert [d.parte for d in comparar(voto, certo.replace("SILVA", "silva"))] == ["fundamentacao"]


def test_ementa_nunca_e_citacao_e_item_com_recuo_deslocado_tambem_nao(tmp_path):
    voto = ler(tmp_path, corpo_padrao(fundamentacao=p("a) item", '<w:ind w:left="1080" w:hanging="360"/>')))
    assert "citacao" not in v.para_html(voto.ementa, citacoes=False)
    assert not v.e_citacao(voto.fundamentacao[2])


def test_oculto_por_estilo_para(tmp_path):
    estilos = '<w:style w:type="character" w:styleId="Some"><w:rPr><w:vanish/></w:rPr></w:style>'
    with pytest.raises(v.MinutaInvalida):
        ler(tmp_path, corpo_padrao(fundamentacao=p("x", rpr='<w:rStyle w:val="Some"/>')), estilos)


def test_hiperlink_e_controle_de_conteudo_sao_lidos(tmp_path):
    r = "<w:r><w:t>{}</w:t></w:r>"
    extra = f"<w:p><w:hyperlink>{r.format('um ')}</w:hyperlink><w:sdt><w:sdtContent>{r.format('dois')}</w:sdtContent></w:sdt></w:p>"
    assert ler(tmp_path, corpo_padrao(fundamentacao=extra)).fundamentacao[2].texto == "um dois"


def test_projudi_com_outro_processo_ou_texto_a_mais(tmp_path):
    voto = ler(tmp_path)
    certo = texto_projudi(voto)
    assert [d.parte[:9] for d in comparar(voto, certo.replace("0001234", "0009999"))] == ["cabeçalho"]
    assert [d.parte[:3] for d in comparar(voto, certo + "\nSobra do voto antigo.")] == ["fim"]
    assert [d.parte[:3] for d in comparar(voto, certo.replace("Fulana F. Tal\n", ""))] == ["fim"]
    assert [d.parte[:3] for d in comparar(voto, certo.replace("Fulana F. Tal", "Nego provimento ao recurso."))] == ["fim"]


@pytest.mark.parametrize("ruim", [
    '<w:p><w:ins><w:r><w:t>novo</w:t></w:r></w:ins></w:p>',
    '<w:p><w:del><w:r><w:delText>velho</w:delText></w:r></w:del></w:p>',
    "<w:tbl><w:tr><w:tc><w:p/></w:tc></w:tr></w:tbl>",
    p("nota", extra='<w:footnoteReference w:id="2"/>'),
    p("item", '<w:numPr><w:numId w:val="3"/></w:numPr>'),
    p("oculto", rpr="<w:vanish/>"),
    p("riscado", rpr="<w:strike/>"),
    p("versalete", rpr="<w:smallCaps/>"),
    p("x", extra="<w:object/>"),
    p("x", extra="<w:pgNum/>"),
    "<w:altChunk/>",
    '<w:p xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"><w:r><mc:AlternateContent><mc:Choice/><mc:Fallback><w:t>x</w:t></mc:Fallback></mc:AlternateContent></w:r></w:p>',
])
def test_para_quando_o_texto_colado_sairia_diferente(tmp_path, ruim):
    with pytest.raises(v.MinutaInvalida):
        ler(tmp_path, corpo_padrao(fundamentacao=ruim))


@pytest.mark.parametrize("mudar", [
    lambda c: c[:4] + c[5:],  # sem FIM EMENTA
    lambda c: c + [p("XXX INICIO EMENTA XXX")],  # repetido
    lambda c: c[:10] + [p("Texto solto")] + c[10:],  # entre relatório e fundamentação
    lambda c: [x for x in c if "Vistos" not in x],
])
def test_para_com_marcadores_errados(tmp_path, mudar):
    with pytest.raises(v.MinutaInvalida):
        ler(tmp_path, mudar(corpo_padrao()))


def test_arquivo_que_nao_e_word(tmp_path):
    ruim = tmp_path / "x.docx"
    ruim.write_text("nada", encoding="utf-8")
    with pytest.raises(v.MinutaInvalida):
        v.ler_docx(ruim)


def test_numero_exato_nunca_pedaco():
    assert v.mesmo_processo("1234-56.2026", f"{CNJ} ED")
    assert not v.mesmo_processo("234-56.2026", f"{CNJ} ED")
    assert not v.mesmo_processo("1234-56.2025", f"{CNJ} ED")
    assert not v.mesmo_processo("1234-56.2026 e 9-10.2026", f"{CNJ} ED")
    assert not v.mesmo_processo("1234-56.2026", f"{CNJ} e {CNJ}")
    assert not v.mesmo_processo("1234-56.2026", CNJ.replace(".8.16", ".8.26"))


@pytest.mark.parametrize(("linha", "codigo"), [
    ("Embargos de Declaração acolhidos em parte.", 871),
    ("Embargos de Declaração rejeitados.", None),
    ("Apelação Cível desprovida.", 239),
    ("Agravo Interno não provido.", 239),
    ("Agravo de Instrumento parcialmente provido.", 238),
    ("Recurso provido.", 237),
    ("Apelação Cível conhecida em parte e parcialmente provida.", None),
    ("Apelação 1 provida e Apelação 2 desprovida.", None),
    ("Texto sem resultado.", None),
    ("Recurso não foi provido.", None),
    ("Recurso não-provido.", None),
    ("Recurso cujo pedido não merece ser provido.", None),
    ("Recurso da parte autora provido e recurso da ré parcialmente provido.", None),
    ("Apelação provida. Sentença parcialmente reformada.", None),
    ("Embargos de Declaração do autor parcialmente acolhidos e do réu acolhidos.", None),
])
def test_sugestao_de_movimento(tmp_path, linha, codigo):
    sugestao = v.sugerir_movimento(ler(tmp_path, corpo_padrao(resultado=linha)))
    assert (sugestao[0] if sugestao else None) == codigo


@pytest.mark.parametrize("anterior", [
    "Apelação desprovida.", "Nega-se provimento ao recurso do réu.", "Recurso do réu improvido.", "Dá-se parcial provimento.",
])
def test_dois_resultados_em_linhas_diferentes(tmp_path, anterior):
    corpo = corpo_padrao(resultado=anterior)
    corpo.insert(4, p("Recurso provido.", CITACAO))
    assert v.sugerir_movimento(ler(tmp_path, corpo)) is None


def test_linha_de_comando(tmp_path, capsys):
    spec = importlib.util.spec_from_file_location("script_minuta", RAIZ / "scripts" / "minuta.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    minuta, pasta = docx(tmp_path, corpo_padrao()), tmp_path / "saida"
    alvo = ["--tipo", "voto", "--processo", CURTO]
    assert script.main(["preparar", str(minuta), *alvo], pasta) == 0
    assert {a.stem for a in pasta.glob("*.html")} == {"ementa", "vistos", "relatorio", "fundamentacao"}
    assert "MATÉRIA FICTÍCIA" in html.unescape((pasta / "ementa.html").read_text(encoding="ascii"))
    texto = pasta / "projudi.txt"
    conferir = ["conferir", str(minuta), str(texto), *alvo, "--imagens", str(pasta / "imagens.json"), "--relator", "Fulana F. Tal"]
    certo = texto_projudi(v.dividir(v.ler_docx(minuta)))
    texto.write_text(certo, encoding="utf-8")
    (pasta / "imagens.json").write_text("[]", encoding="utf-8")
    assert script.main(conferir, pasta) == 0
    assert script.main(conferir, pasta) == 1  # captura velha não vale duas vezes
    texto.write_text(certo.replace("EMBARGOS DE TESTE", "MBARGOS DE TESTE"), encoding="utf-8")
    (pasta / "imagens.json").write_text("[]", encoding="utf-8")
    assert script.main(conferir, pasta) == 1
    assert "DIFERENTE em ementa" in capsys.readouterr().out
    assert script.main(["preparar", str(minuta), "--tipo", "voto", "--processo", "9-99.2026"], pasta) == 1
    assert not list(pasta.glob("*.html"))  # falhou: não deixa texto para colar
    assert script.main(["limpar"], pasta) == 0 and not list(pasta.iterdir())


# --- decisão monocrática e despacho ---

NUM = '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="7"/></w:numPr>'


def lista(formato="decimal", texto="%1.", extra=""):
    return (
        f'<w:abstractNum w:abstractNumId="4"><w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="{formato}"/>'
        f'<w:lvlText w:val="{texto}"/><w:rPr><w:b/></w:rPr></w:lvl></w:abstractNum>'
        f'<w:num w:numId="7"><w:abstractNumId w:val="4"/>{extra}</w:num>'
    )


ASSINATURA = [p(), p("(Documento datado e assinado digitalmente)"), p(), p("Fulana F. Tal"), p("Desembargadora")]


def corpo_despacho(*itens):
    return [p(f"Apelação fictícia nº {CNJ} Ap"), p(), *itens, *ASSINATURA]


def despacho(tmp_path, *itens, numeracao=None):
    itens = itens or (p("1. Retifique-se a autuação fictícia."), p(), p("2. Intimem-se."))
    return v.separar_decisao(v.ler_docx(docx(tmp_path, corpo_despacho(*itens), numeracao=numeracao)), RELATORA)


def editor(decisao, fim=(DATA, RELATORA, "Desembargadora")):
    return "\n".join([*TOPO, "", *(x.texto for x in decisao.corpo), "", *fim])


def test_decisao_vai_do_item_1_ate_antes_da_assinatura(tmp_path):
    d = despacho(tmp_path)
    assert [x.texto for x in d.corpo] == ["1. Retifique-se a autuação fictícia.", "2. Intimem-se."]
    assert (len(d.antes), len(d.depois)) == (1, 3)
    assert comparar(d, editor(d)) == []


def test_decisao_sem_assinatura_ou_com_data(tmp_path):
    titulo, item = p(f"Agravo fictício nº {CNJ} AI"), p("1. Não conheço do recurso fictício.")
    for fim in ([], [p("Curitiba, 1º de março de 2026."), p("Fulana F. Tal"), p("Desembargadora")]):
        d = v.separar_decisao(v.ler_docx(docx(tmp_path, [titulo, item, *fim])), RELATORA)
        assert [x.texto for x in d.corpo] == ["1. Não conheço do recurso fictício."]


def test_numeracao_automatica_simples_vira_texto(tmp_path):
    d = despacho(tmp_path, p("Primeiro item.", NUM), p(), p("Segundo item.", NUM), numeracao=lista())
    assert [x.texto for x in d.corpo] == ["1. Primeiro item.", "2. Segundo item."]
    assert '<p data-papel="texto"><strong>1.</strong> Primeiro item.</p>' in v.para_html(d.corpo)
    assert "\n" not in v.para_html(d.corpo)  # a quebra virava parágrafo vazio ao colar


@pytest.mark.parametrize(("itens", "numeracao"), [
    ([p("a", NUM)], lista("lowerLetter")),
    ([p("a", NUM)], lista(texto="%1)")),
    ([p("a", NUM)], lista(extra='<w:lvlOverride w:ilvl="0"/>')),
    ([p("a", NUM), p("", NUM)], lista()),  # o Word mostra um número nessa linha vazia
    ([p("a", NUM), p("b", NUM.replace('ilvl w:val="0"', 'ilvl w:val="1"'))], lista()),
    ([p("a", NUM), p("b", NUM.replace('"7"', '"8"'))], lista()),
    ([p("a", NUM)], None),
    ([p("Sem item numerado.")], None),
    ([p("1. Texto."), p("XXX INICIO EMENTA XXX")], None),
    ([p("1. Um."), *ASSINATURA, p("1. Outro.")], None),
])
def test_decisao_para_na_duvida(tmp_path, itens, numeracao):
    with pytest.raises(v.MinutaInvalida):
        despacho(tmp_path, *itens, numeracao=numeracao)


def test_decisao_aponta_diferencas(tmp_path):
    d = despacho(tmp_path)
    certo = editor(d)

    def partes(texto, imagens=None):
        return [x.parte.split()[0] for x in comparar(d, texto, imagens)]

    assert partes(certo.replace("Retifique", "etifique")) == ["texto"]
    assert partes(certo.replace("2. Intimem-se.", "2. Intimem-se.\nSobra antiga.")) == ["texto"]
    assert partes(certo.replace("0001234", "0009999")) == ["cabeçalho"]
    assert partes(certo.replace("Fulana F. Tal", "Desembargadora Fulana F. Tal")) == ["fim"]  # modelo sem ajuste
    assert partes(certo.replace("\nDesembargadora", "\nMagistrada")) == ["fim"]
    assert partes(certo + "\nSobra.") == ["fim"]
    assert partes(certo, [v.ImagemNoEditor("", "", 600, 600, (1, 1))]) == ["imagens"]
    assert partes(certo.replace("1. Retifique", "Texto velho.\n1. Retifique")) == ["texto"]
    assert partes(certo.replace("Autos", "Texto velho.\nAutos"))[0] == "cabeçalho"
    assert partes(certo.replace(DATA, f"{DATA}\n{RELATORA}\nDesembargadora\n{DATA}")) == ["texto"]
    for ruim in (certo.replace("1. Retifique", "XXXXXXXXXX\n1. Retifique"), certo.replace("Curitiba", "Londrina")):
        with pytest.raises(v.MinutaInvalida):
            comparar(d, ruim)


@pytest.mark.parametrize(("texto", "codigo"), [
    ("1. Intime-se para recolher o preparo em dobro.", 11010),
    ("1. Voltem para a análise do pedido de efeito suspensivo.", 11010),
    ("1. Converto o julgamento em diligência.", None),
    ("1. Determino o sobrestamento do recurso.", None),
    ("1. Suspendo o processo.", None),
    ("1. Determino a suspensão dos autos até o julgamento do Tema 1.", None),
    ("1. Aguarde-se o julgamento do Tema 1.", None),
    ("1. Declaro minha suspeição.", None),
    ("1. Remetam-se os autos ao Juízo competente.", None),
    ("1. Defiro o pedido de efeito suspensivo.", None),
    ("1. Não conheço do recurso.", None),
    ("1. Nego provimento ao recurso.", None),
    ("1. Concedo a liminar.", None),
    ("1. Intimem-se. Diligências necessárias.", 11010),
])
def test_movimento_do_despacho(tmp_path, texto, codigo):
    sugestao = v.sugerir_movimento_despacho(despacho(tmp_path, p(texto)))
    assert (sugestao[0] if sugestao else None) == codigo


def test_linha_de_comando_da_decisao(tmp_path, capsys):
    spec = importlib.util.spec_from_file_location("script_minuta", RAIZ / "scripts" / "minuta.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    minuta, pasta = docx(tmp_path, corpo_despacho(p("1. Intimem-se."))), tmp_path / "saida"
    alvo = ["--processo", CURTO, "--relator", RELATORA, "--tipo"]
    assert script.main(["preparar", str(minuta), *alvo, "despacho"], pasta) == 0
    assert "11010" in capsys.readouterr().out and [a.name for a in pasta.iterdir()] == ["texto.html"]
    assert script.main(["preparar", str(minuta), *alvo, "monocratica"], pasta) == 0
    assert "movimento sugerido: nenhum" in capsys.readouterr().out
    assert script.main(["preparar", str(minuta), *alvo, "voto"], pasta) == 1
    texto = pasta / "projudi.txt"
    texto.write_text(editor(v.separar_decisao(v.ler_docx(minuta), RELATORA)), encoding="utf-8")
    (pasta / "imagens.json").write_text("[]", encoding="utf-8")
    modelo = pasta / "modelo.txt"
    modelo.write_text(MODELO, encoding="utf-8")
    conferir = ["conferir", str(minuta), str(texto), *alvo, "despacho", "--imagens", str(pasta / "imagens.json")]
    assert script.main([*conferir, "--modelo", str(modelo)], pasta) == 0
    texto.write_text(editor(v.separar_decisao(v.ler_docx(minuta), RELATORA)), encoding="utf-8")
    (pasta / "imagens.json").write_text("[]", encoding="utf-8")
    assert script.main(conferir, pasta) == 1  # sem o modelo não dá para conferir o cabeçalho
    assert script.main(["preparar", str(minuta), "--processo", CURTO, "--tipo", "despacho"], pasta) == 1  # sem o nome


@pytest.mark.parametrize("fim", [
    ["Fulana F. Tal", "Desembargadora Relatora"],
    ["Fulana F. Tal", "Relatora"],
    ["Fulana F. Tal", "Juíza Substituta em Segundo Grau"],
    [DATA, "Fulana F. Tal"],
    ["Curitiba, data da assinatura digital.", "Fulana F. Tal", "Desembargadora"],
    ["Curitiba/PR, 28 de dezembro de 2026.", "Fulana F. Tal", "Desembargadora"],
    ["Curitiba, 28/12/2026.", "Fulana F. Tal", "Desembargadora"],
    ["Assinado digitalmente por certificado", "Fulana F. Tal", "Desembargadora"],
    ["Oficie ao banco e intimem as partes.", "Desembargadora"],  # sem o nome: não some com a ordem
    ["Beltrana de Tal", "Desembargadora"],
])
def test_assinatura_fora_do_padrao_para(tmp_path, fim):
    corpo = [p(f"Apelação fictícia nº {CNJ} Ap"), p("1. Retifique-se."), *map(p, fim)]
    with pytest.raises(v.MinutaInvalida):
        v.separar_decisao(v.ler_docx(docx(tmp_path, corpo)), RELATORA)


def test_nome_e_cargo_no_mesmo_paragrafo_para(tmp_path):
    corpo = [p(f"Apelação nº {CNJ}"), p("1. Retifique-se."), p(RELATORA, extra="<w:br/><w:t>Desembargadora</w:t>")]
    with pytest.raises(v.MinutaInvalida):
        v.separar_decisao(v.ler_docx(docx(tmp_path, corpo)), RELATORA)


def test_data_fora_do_padrao_e_apontada(tmp_path):
    fim = [p(RELATORA), p("Desembargadora")]
    corpo = [p(f"Apelação nº {CNJ}"), p("1. Cumpra-se."), p("Data da assinatura digital."), *fim]
    assert not v.separar_decisao(v.ler_docx(docx(tmp_path, corpo)), RELATORA).tem_data
    assert despacho(tmp_path).tem_data


# --- imagens ---

A = "http://schemas.openxmlformats.org/drawingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def png(largura, altura):
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", largura, altura) + b"resto"


def jpg(largura, altura):
    return b"\xff\xd8\xff\xe0\x00\x04ab\xff\xc0\x00\x11\x08" + struct.pack(">HH", altura, largura) + bytes(10) + b"\xff\xdapontos"


WP = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"


def desenho(ident, tamanho=(800, 400), blip="", corte="<a:srcRect/>", preencher="<a:fillRect/>", xfrm="", forma="rect", docpr="", extra="", tipo="inline"):
    cx, cy = (x * 9525 for x in tamanho)
    return (
        f'<w:drawing xmlns:a="{A}" xmlns:r="{R}" xmlns:wp="{WP}"><wp:{tipo}><wp:extent cx="{cx}" cy="{cy}"/><wp:docPr {docpr}/>'
        f'<a:graphic><a:graphicData><pic><blipFill><a:blip r:embed="{ident}">{blip}</a:blip>{corte}<a:stretch>{preencher}</a:stretch></blipFill>'
        f'<spPr><a:xfrm {xfrm}><a:off/><a:ext/></a:xfrm><a:prstGeom prst="{forma}"><a:avLst/></a:prstGeom></spPr></pic>{extra}'
        f"</a:graphicData></a:graphic></wp:{tipo}></w:drawing>"
    )


def com_imagens(tmp_path, *itens, midia):
    return v.separar_decisao(v.ler_docx(docx(tmp_path, corpo_despacho(*itens), midia=midia)), RELATORA)


def duas(tmp_path):
    itens = (p("1. Veja o primeiro documento:"), p(extra=desenho("r1")), p("Agora o segundo:"), p(extra=desenho("r2", (300, 600))), p("2. Intimem-se."))
    return com_imagens(tmp_path, *itens, midia={"r1": png(800, 400), "r2": jpg(300, 600)})


def test_extrai_as_imagens_na_ordem(tmp_path):
    figuras = [f for x in duas(tmp_path).corpo for f in x.figuras]
    assert [(f.extensao, f.largura, f.altura, f.motivo) for f in figuras] == [("png", 800, 400, ""), ("jpg", 300, 600, "")]
    assert figuras[0].dados == png(800, 400)
    saida = v.para_html(duas(tmp_path).corpo, primeira_imagem=3)
    assert saida.index("[[IMAGEM 3]]") < saida.index("segundo") < saida.index("[[IMAGEM 4]]")


P = {"r1": png(800, 400)}


@pytest.mark.parametrize(("extra", "midia"), [
    (desenho("r1", corte='<a:srcRect l="1000"/>'), P),
    (desenho("r1", preencher='<a:fillRect l="-9000"/>'), P),
    (desenho("r1", xfrm='rot="5400000"'), P),
    (desenho("r1", xfrm='flipH="1"'), P),
    (desenho("r1", forma="ellipse"), P),
    (desenho("r1", blip='<a:lum bright="-100000"/>'), P),
    (desenho("r1", blip='<a:alphaModFix amt="0"/>'), P),
    (desenho("r1", docpr='hidden="1"'), P),
    (desenho("r1", extra="<wsp/>"), P),  # tarja agrupada com a imagem
    (desenho("r1", tamanho=(400, 800)), P),  # esticada
    (desenho("r1", tipo="anchor"), P),
    (desenho("r9"), P),
    (desenho("r1"), {"r1": b"\xd7\xcd\xc6\x9a formato antigo"}),
    ("<w:drawing/>", None),
    ("<w:pict/>", None),
])
def test_imagem_que_nao_sairia_igual_fica_para_o_usuario(tmp_path, extra, midia):
    d = com_imagens(tmp_path, p("1. Veja:"), p(extra=extra), midia=midia)
    assert d.imagens == 1 and d.corpo[1].figuras[0].motivo and not d.corpo[1].figuras[0].dados


def test_imagem_simples_do_word_e_aceita(tmp_path):
    extra = desenho("r1", corte='<a:srcRect l="0"/>', xfrm='rot="0"', blip="<a:extLst><a:ext><qualquer/></a:ext></a:extLst>")
    d = com_imagens(tmp_path, p("1. Veja:"), p(extra=extra), midia=P)
    assert not d.corpo[1].figuras[0].motivo


@pytest.mark.parametrize(("borda", "aceita"), [
    ('<a:ln w="9525"><a:noFill/><a:miter/><a:headEnd/><a:tailEnd/></a:ln><a:effectLst/>', True),  # colada
    ("<a:ln><a:solidFill/></a:ln>", False),
    ("<a:effectLst><a:glow/></a:effectLst>", False),
])
def test_borda_e_efeito(tmp_path, borda, aceita):
    extra = desenho("r1").replace("</spPr>", f"{borda}</spPr>").replace("<wp:docPr />", '<wp:docPr><a:hlinkClick r:id="r5"/></wp:docPr>')
    d = com_imagens(tmp_path, p("1. Veja:"), p(extra=extra), midia=P)
    assert (not d.corpo[1].figuras[0].motivo) == aceita


@pytest.mark.parametrize(("orientacao", "aceita"), [(1, True), (3, False), (6, False)])
def test_foto_girada_pela_camera(tmp_path, orientacao, aceita):
    tiff = b"II*\0" + struct.pack("<IH", 8, 1) + struct.pack("<HHIHH", 0x0112, 3, 1, orientacao, 0)
    exif = b"Exif\0\0" + tiff
    foto = b"\xff\xd8\xff\xe1" + struct.pack(">H", len(exif) + 2) + exif + jpg(800, 400)[2:]
    figura = com_imagens(tmp_path, p("1. Veja:"), p(extra=desenho("r1")), midia={"r1": foto}).corpo[1].figuras[0]
    assert (figura.dados == jpg(800, 400)) == aceita and bool(figura.motivo) != aceita


def test_com_tarja_o_texto_e_conferido_e_as_imagens_ficam_com_o_usuario(tmp_path):
    d = com_imagens(tmp_path, p("1. Veja:"), p(extra=desenho("r1")), p(extra="<w:pict/>"), p("2. Fim."), midia=P)
    certo = editor(d).replace(v.IMAGEM, "")
    uma_so = [v.ImagemNoEditor("", "", 600, 310, (1240, 640))]
    assert comparar(d, certo, uma_so) == []
    assert [x.parte for x in comparar(d, certo.replace("Fim", "im"), uma_so)] == ["texto"]
    assert all(f.motivo and not f.dados for x in d.corpo for f in x.figuras)


def test_tira_os_dados_da_camera(tmp_path):
    exif = b"\xff\xe1\x00\x0aExif-GPS"
    com = jpg(800, 400)[:2] + exif + jpg(800, 400)[2:]
    d = com_imagens(tmp_path, p("1. Veja:"), p(extra=desenho("r1")), midia={"r1": com})
    assert d.corpo[1].figuras[0].dados == jpg(800, 400)


def test_confere_lugar_ordem_e_largura(tmp_path):
    d = duas(tmp_path)
    certo = editor(d).replace(v.IMAGEM, "")
    a, b = no_editor(d)
    trocadas = [replace(a, original=b.original, altura=b.altura), replace(b, original=a.original, altura=a.altura)]
    juntas = [a, replace(b, antes=a.antes, depois=a.depois)]
    brasao = replace(a, cabecalho=True)

    def partes(imagens):
        return [x.parte for x in comparar(d, certo, imagens)]

    assert partes([a, b]) == partes([brasao, a, b]) == []
    assert partes([brasao, brasao, a, b]) == ["imagens (há mais que o brasão no cabeçalho)"]
    assert partes([replace(a, altura=100), b]) == ["imagem 1 (esticada ou não carregada)"]
    assert partes([a]) == ["imagens (quantidade)"]
    assert partes(juntas) == ["imagem 2 (fora do lugar)"]
    assert all("parece ser outra" in x for x in partes(trocadas)) and len(partes(trocadas)) == 2
    assert partes(no_editor(d, largura=800)) == ["imagem 1 (largura)", "imagem 2 (largura)"]


def test_captura_das_imagens():
    um = [{"antes": "x", "depois": "y", "largura": 600, "altura": 300, "original": [800, 400], "cabecalho": False}]
    esperado = [v.ImagemNoEditor("x", "y", 600, 300, (800, 400))]
    assert v.ler_imagens(json.dumps(um)) == v.ler_imagens(json.dumps(json.dumps(um))) == esperado
    for ruim in ("", "{}x", '[{"antes": "x"}]', "[1]"):
        with pytest.raises(v.MinutaInvalida):
            v.ler_imagens(ruim)


def test_preparar_grava_as_imagens(tmp_path, capsys):
    spec = importlib.util.spec_from_file_location("script_minuta", RAIZ / "scripts" / "minuta.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    corpo = corpo_despacho(p("1. Veja:"), p(extra=desenho("r1")), p(extra=desenho("r9")), p(extra=desenho("r1")))
    minuta, pasta = docx(tmp_path, corpo, midia=P), tmp_path / "saida"
    pasta.mkdir()
    (pasta / "imagem-07.png").write_bytes(b"de outro processo")
    alvo = ["--processo", CURTO, "--relator", RELATORA, "--tipo", "despacho"]
    assert script.main(["preparar", str(minuta), *alvo], pasta) == 0
    saida = capsys.readouterr().out
    assert "[[IMAGEM 1]] = imagem-01.png" in saida and "PERGUNTE: a imagem 2" in saida
    assert "CONFIRA: as imagens 1 e 3" in saida
    assert sorted(a.name for a in pasta.glob("imagem-*")) == ["imagem-01.png", "imagem-03.png"]
    assert (pasta / "imagem-01.png").read_bytes() == png(800, 400)
    # Forma solta pode ser tarja por cima da imagem: nenhuma sai do Word.
    com_tarja = docx(tmp_path, corpo_despacho(p("1. Veja:"), p(extra=desenho("r1")), p(extra="<w:pict/>")), midia=P)
    assert script.main(["preparar", str(com_tarja), *alvo], pasta) == 0
    assert "a imagem 1 pode ter forma ou tarja por cima" in capsys.readouterr().out
    assert not list(pasta.glob("imagem-*"))
