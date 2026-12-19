import { useCallback, useEffect, useReducer, useState } from "react";
import { buscarDados, servidorNoAr } from "./api";
import { Atalhos } from "./componentes/Atalhos";
import { Cabecalho, type Saude } from "./componentes/Cabecalho";
import { FuturasAutomacoes } from "./componentes/FuturasAutomacoes";
import { Rotina } from "./componentes/Rotina";
import { SeletorMonitores } from "./componentes/SeletorMonitores";
import { descricao } from "./descricoes";
import { painelInicial, reduzir } from "./rotina";
import type { DadosPainel, Item } from "./tipos";

const TITULO_PADRAO = "Gabinete · Residência TJPR";
const CHAVE_MONITORES = "painel.monitores";
const INTERVALO_SAUDE_MS = 30_000;

function horaAgora(): string {
  return new Date().toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
}

function monitoresSalvos(): 1 | 2 | null {
  try {
    const valor = window.localStorage.getItem(CHAVE_MONITORES);
    return valor === "1" ? 1 : valor === "2" ? 2 : null;
  } catch {
    return null;
  }
}

export function App() {
  const [dados, setDados] = useState<DadosPainel | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [saude, setSaude] = useState<Saude>("verificando");
  const [monitores, setMonitores] = useState<1 | 2>(() => monitoresSalvos() ?? 2);
  const [painel, despachar] = useReducer(reduzir, undefined, () => painelInicial());

  useEffect(() => {
    let ativo = true;
    buscarDados()
      .then((d) => {
        if (!ativo) return;
        setDados(d);
        if (monitoresSalvos() === null) setMonitores(d.monitores);
        despachar({
          tipo: "configurar",
          etapas: d.etapas.map((e) => {
            const { esperaLogin, pedidoLogin } = descricao(e.id);
            return { nome: e.nome, esperaLogin: !!esperaLogin, pedidoLogin };
          }),
        });
      })
      .catch((e: unknown) => ativo && setErro(e instanceof Error ? e.message : "Erro ao ler as etapas."));
    return () => {
      ativo = false;
    };
  }, []);

  useEffect(() => {
    let ativo = true;
    const verificar = () => servidorNoAr().then((ok) => ativo && setSaude(ok ? "ok" : "fora"));
    verificar();
    const id = window.setInterval(verificar, INTERVALO_SAUDE_MS);
    return () => {
      ativo = false;
      window.clearInterval(id);
    };
  }, []);

  // Relógio da simulação: só corre enquanto a rotina está rodando.
  useEffect(() => {
    if (painel.fase !== "rodando") return;
    const id = window.setInterval(() => despachar({ tipo: "tique", hora: horaAgora() }), 1000);
    return () => window.clearInterval(id);
  }, [painel.fase]);

  const mudarMonitores = useCallback((n: 1 | 2) => {
    setMonitores(n);
    try {
      window.localStorage.setItem(CHAVE_MONITORES, String(n));
    } catch {
      /* sem armazenamento local: vale só nesta aba */
    }
  }, []);

  const abrirAtalho = useCallback((atalho: Item) => {
    despachar({
      tipo: "avisar",
      aviso: "informacao",
      hora: horaAgora(),
      texto: `${atalho.nome}: a abertura pelo painel ainda não foi feita. Nesta versão nenhum site é aberto.`,
    });
  }, []);

  return (
    <div className="pagina">
      <Cabecalho titulo={dados?.titulo ?? TITULO_PADRAO} saude={saude} />
      <SeletorMonitores monitores={monitores} aoMudar={mudarMonitores} />
      <main className="largura conteudo">
        {erro && <p className="aviso aviso--erro" role="alert">Não foi possível ler as etapas: {erro}</p>}
        {dados?.aviso && <p className="aviso aviso--atencao" role="alert">{dados.aviso}. Copie config/acessos.exemplo.json para esse nome e preencha.</p>}
        {!dados && !erro && <p className="vazio">Carregando…</p>}
        {dados && (
          <div className="conteudo__colunas">
            <Atalhos atalhos={dados.atalhos} monitores={monitores} aoAbrir={abrirAtalho} />
            <Rotina
              etapas={dados.etapas}
              painel={painel}
              monitores={monitores}
              aoIniciar={() => despachar({ tipo: "iniciar", hora: horaAgora() })}
              aoCancelar={() => despachar({ tipo: "cancelar", hora: horaAgora() })}
              aoLoginFeito={() => despachar({ tipo: "loginFeito", hora: horaAgora() })}
            />
          </div>
        )}
        <FuturasAutomacoes />
        <p className="rodape">Rotina simulada: nesta versão o painel não abre nenhum site nem faz login.</p>
      </main>
    </div>
  );
}
