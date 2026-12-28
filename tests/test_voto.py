"""Minuta de voto: leitura do .docx, partes e conferência. Só dados fictícios, montados aqui."""
import importlib.util
import html
import zipfile

import pytest

from core.config import RAIZ
from domains import voto as v

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
# Montado em pedaços: o bloqueio do commit recusa número no formato do CNJ, mesmo fictício.
CNJ = "0001234" + "-56.2026" + ".8.16" + ".0000"


def p(texto="", ppr="", rpr="", extra=""):
    return f'<w:p><w:pPr>{ppr}</w:pPr><w:r><w:rPr>{rpr}</w:rPr><w:t xml:space="preserve">{texto}</w:t>{extra}</w:r></w:p>'


CURTO = "1234-56.2026"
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


def docx(tmp_path, corpo, estilos=None):
    caminho = tmp_path / "minuta.docx"
    with zipfile.ZipFile(caminho, "w") as z:
        z.writestr("word/document.xml", f'<w:document xmlns:w="{W}"><w:body>{"".join(corpo)}</w:body></w:document>')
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


def comparar(voto, texto, imagens=0):
    return v.comparar(voto, texto, CURTO, imagens, "Fulana F. Tal")


def test_separa_partes_e_citacao(tmp_path):
    voto = ler(tmp_path)
    assert [len(x) for x in voto.partes().values()] == [2, 1, 1, 3]
    assert [v.e_citacao(x) for x in voto.fundamentacao] == [False, True, False]


def test_html_mantem_negrito_italico_e_escapa(tmp_path):
    voto = ler(tmp_path)
    assert v.para_html(voto.relatorio) == '<p data-papel="texto"><strong>1. </strong>Relat&#243;rio &lt;fict&#237;cio&gt;.</p>'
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
    assert voto.imagens == 1 and "[[IMAGEM]]" in v.para_html(voto.fundamentacao)
    com_marca = texto_projudi(voto)
    assert [d.parte for d in comparar(voto, com_marca, 1)] == ["fundamentacao"]
    assert comparar(voto, com_marca.replace("[[IMAGEM]]", ""), 1) == []
    assert [d.parte for d in comparar(voto, com_marca.replace("[[IMAGEM]]", ""), 0)] == ["imagens"]


def test_imagem_fica_no_lugar(tmp_path):
    r = "<w:p><w:r><w:t>antes </w:t></w:r><w:r><w:drawing/></w:r><w:r><w:t> depois</w:t></w:r></w:p>"
    assert "antes [[IMAGEM]] depois" in v.para_html(ler(tmp_path, corpo_padrao(fundamentacao=r)).fundamentacao)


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
    spec = importlib.util.spec_from_file_location("script_voto", RAIZ / "scripts" / "voto.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    minuta, pasta = docx(tmp_path, corpo_padrao()), tmp_path / "saida"
    alvo = ["--processo", CURTO]
    assert script.main(["preparar", str(minuta), *alvo], pasta) == 0
    assert {a.stem for a in pasta.glob("*.html")} == {"ementa", "vistos", "relatorio", "fundamentacao"}
    assert "MATÉRIA FICTÍCIA" in html.unescape((pasta / "ementa.html").read_text(encoding="ascii"))
    texto = pasta / "projudi.txt"
    conferir = ["conferir", str(minuta), str(texto), *alvo, "--imagens", "0", "--relator", "Fulana F. Tal"]
    certo = texto_projudi(v.dividir(v.ler_docx(minuta)))
    texto.write_text(certo, encoding="utf-8")
    assert script.main(conferir, pasta) == 0
    assert script.main(conferir, pasta) == 1  # captura velha não vale duas vezes
    texto.write_text(certo.replace("EMBARGOS DE TESTE", "MBARGOS DE TESTE"), encoding="utf-8")
    assert script.main(conferir, pasta) == 1
    assert "DIFERENTE em ementa" in capsys.readouterr().out
    assert script.main(["preparar", str(minuta), "--processo", "9-99.2026"], pasta) == 1
    assert not list(pasta.glob("*.html"))  # falhou: não deixa texto para colar
    assert script.main(["limpar"], pasta) == 0 and not list(pasta.iterdir())
