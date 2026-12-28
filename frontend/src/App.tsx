import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import { abrirRotina, avisarUsuario, buscarDados, estadoRotina, MSG_SEM_SERVIDOR, comChave, obterChave, servidorNoAr } from "./api";
import { Atalhos } from "./componentes/Atalhos";
import { Cabecalho, type Saude } from "./componentes/Cabecalho";
import { FuturasAutomacoes } from "./componentes/FuturasAutomacoes";
import { InsercaoMinutas } from "./componentes/InsercaoMinutas";
import { Rotina } from "./componentes/Rotina";
import { SeletorMonitores } from "./componentes/SeletorMonitores";
import { descricao } from "./descricoes";
import { painelInicial, reduzir } from "./rotina";
import type { DadosPainel, Item } from "./tipos";

const TITULO_PADRAO = "Gabinete · Residência TJPR";
const CHAVE_MONITORES = "painel.monitores";
const INTERVALO_SAUDE_MS = 30_000;
const INTERVALO_ESTADO_MS = 2_000;
const AVISO_TESTE = "Modo de teste: nada foi aberto no Chrome.";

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
  // Escolha do usuário (guardada no navegador); sem ela, vale o `monitores` de /api/etapas.
  const [escolhaMonitores, setEscolhaMonitores] = useState<1 | 2 | null>(() => monitoresSalvos());
  const monitores: 1 | 2 = escolhaMonitores ?? dados?.monitores ?? 1;
  const [painel, despachar] = useReducer(reduzir, undefined, () => painelInicial());
  // A chave da sessão fica só na memória.
  const chaveRef = useRef<{ chave: string | null }>({ chave: null });
  // Número da execução: respostas de uma execução antiga são descartadas.
  const execucaoRef = useRef(0);
  const monitoresRef = useRef(monitores);
  const painelRef = useRef(painel);
  const avisoTesteDado = useRef(false);
  const avisoTempoEnviado = useRef(false);
  monitoresRef.current = monitores;
  painelRef.current = painel;

  const comChaveDaSessao = useCallback(<T,>(usar: (chave: string) => Promise<T>) => comChave(chaveRef.current, usar), []);

  useEffect(() => {
    obterChave().then((c) => (chaveRef.current.chave ??= c)).catch(() => undefined);
  }, []);

  useEffect(() => {
    let ativo = true;
    buscarDados()
      .then((d) => {
        if (!ativo) return;
        setDados(d);
        despachar({
          tipo: "configurar",
          etapas: d.etapas.map((e) => {
            const { esperaLogin, pedidoLogin } = descricao(e.id);
            return { id: e.id, nome: e.nome, esperaLogin: !!esperaLogin, pedidoLogin };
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

  // Relógio da espera do login: só corre enquanto a rotina está rodando.
  useEffect(() => {
    if (painel.fase !== "rodando") return;
    const id = window.setInterval(() => despachar({ tipo: "tique", hora: horaAgora(), agora: Date.now() }), 1000);
    return () => window.clearInterval(id);
  }, [painel.fase]);

  const avisarTeste = useCallback((simulado: boolean) => {
    if (!simulado || avisoTesteDado.current) return;
    avisoTesteDado.current = true;
    despachar({ tipo: "avisar", aviso: "informacao", hora: horaAgora(), texto: AVISO_TESTE });
  }, []);

  const falhar = useCallback((e: unknown) => {
    const mensagem = e instanceof Error && e.message ? e.message : MSG_SEM_SERVIDOR;
    despachar({ tipo: "falhou", hora: horaAgora(), mensagem });
  }, []);

  const iniciarRotina = useCallback(async () => {
    if (painelRef.current.fase === "rodando") return;
    avisoTesteDado.current = false;
    avisoTempoEnviado.current = false;
    const numero = ++execucaoRef.current;
    despachar({ tipo: "iniciar", hora: horaAgora() });
    try {
      const monitoresUsados = monitoresRef.current;
      const r = await comChaveDaSessao((chave) => abrirRotina("login", monitoresUsados, chave));
      if (numero !== execucaoRef.current) return;
      const { entrar, detectaLogin, esperaS } = r;
      despachar({ tipo: "loginPedido", hora: horaAgora(), agora: Date.now(), entrar, detectaLogin, esperaS });
      avisarTeste(r.simulado);
    } catch (e) {
      if (numero === execucaoRef.current) falhar(e);
    }
  }, [avisarTeste, falhar, comChaveDaSessao]);

  const loginFeito = useCallback(async () => {
    const p = painelRef.current;
    if (p.fase !== "rodando" || p.confirmado || p.atual < 0 || p.estados[p.atual] !== "login") return;
    painelRef.current = { ...p, confirmado: true }; // trava o clique duplo antes de renderizar
    despachar({ tipo: "loginConfirmado", hora: horaAgora() });
    const numero = execucaoRef.current;
    const monitoresUsados = monitoresRef.current;
    try {
      const r = await comChaveDaSessao((chave) => abrirRotina("demais", monitoresUsados, chave));
      if (numero !== execucaoRef.current) return;
      const { abertas, projudiAutomatico, tetoProjudiS, unica, pendencias } = r;
      despachar({ tipo: "abertas", hora: horaAgora(), agora: Date.now(), abertas, monitores: monitoresUsados, projudiAutomatico, tetoProjudiS, unica, pendencias });
      avisarTeste(r.simulado);
    } catch (e) {
      if (numero === execucaoRef.current) falhar(e);
    }
  }, [avisarTeste, falhar, comChaveDaSessao]);

  // O que perguntar ao servidor agora: se o login já foi feito ou como está o Projudi.
  const esperandoLogin = painel.detectaLogin && painel.estados[painel.atual] === "login";
  const consulta = painel.fase !== "rodando" ? null : painel.limiteProjudi !== null ? "projudi" : esperandoLogin ? "login" : null;

  // Consulta a cada 2 s; a próxima só é marcada depois da resposta, para não sobrepor pedidos.
  useEffect(() => {
    if (!consulta) return;
    let ativo = true;
    let id = 0;
    const numero = execucaoRef.current;
    const consultar = async () => {
      const e = await estadoRotina().catch(() => null); // erro de rede: tenta de novo
      if (!ativo || numero !== execucaoRef.current) return;
      const hora = horaAgora();
      if (consulta === "login") {
        if (e?.login === "feito") return void loginFeito();
        if (e?.login === "tempo") return despachar({ tipo: "loginEsgotado", hora });
        if (e?.login === "indisponivel") return despachar({ tipo: "semDeteccao", hora });
      } else if (e?.projudi === "concluida" || e?.projudi === "falhou") {
        return despachar({ tipo: "projudi", hora, resultado: e.projudi, mensagem: e.projudiMensagem });
      }
      id = window.setTimeout(consultar, INTERVALO_ESTADO_MS);
    };
    id = window.setTimeout(consultar, INTERVALO_ESTADO_MS);
    return () => {
      ativo = false;
      window.clearTimeout(id);
    };
  }, [consulta, loginFeito]);

  // Tempo do login esgotado: o painel pede o aviso do Windows uma única vez.
  useEffect(() => {
    if (!painel.tempoEsgotado || avisoTempoEnviado.current) return;
    avisoTempoEnviado.current = true;
    comChaveDaSessao((chave) => avisarUsuario("login-tjpr-tempo", chave))
      .then((r) => avisarTeste(r.simulado))
      .catch(() =>
        despachar({ tipo: "avisar", aviso: "erro", hora: horaAgora(), texto: "Não foi possível mostrar o aviso do Windows." }),
      );
  }, [painel.tempoEsgotado, avisarTeste, comChaveDaSessao]);

  const mudarMonitores = useCallback((n: 1 | 2) => {
    setEscolhaMonitores(n);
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
            <div className="conteudo__principal">
              <Atalhos atalhos={dados.atalhos} monitores={monitores} aoAbrir={abrirAtalho} />
              <InsercaoMinutas />
            </div>
            <Rotina
              etapas={dados.etapas}
              painel={painel}
              monitores={monitores}
              aoIniciar={iniciarRotina}
              aoCancelar={() => despachar({ tipo: "cancelar", hora: horaAgora() })}
              aoLoginFeito={loginFeito}
            />
          </div>
        )}
        <FuturasAutomacoes />
        <p className="rodape">O painel abre as páginas, aperta ENTRAR no TJPR e filtra e ordena o Projudi. O código de uso único é sempre digitado por você.</p>
      </main>
    </div>
  );
}
