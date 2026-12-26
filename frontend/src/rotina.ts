/**
 * Estado da rotina de abertura. O redutor é puro: ele não abre nada nem fala com o servidor.
 * Quem chama a API (`api.ts`, a partir de `App.tsx`) traduz as respostas nestes eventos:
 * `iniciar`, `loginPedido` (Intranet aberta, espera o login; `entrar` diz se o painel apertou ENTRAR),
 * `tique` (1 s), `loginConfirmado` (botão ou login percebido), `loginEsgotado` e `semDeteccao`
 * (respostas de /api/rotina/estado), `abertas` (resposta do grupo "demais"), `projudi` (fim da
 * automação do Projudi), `falhou` (erro de rede ou do servidor), `cancelar` e `avisar`.
 */
import type { Aviso, EstadoEtapa, Item, Tela, TipoAviso } from "./tipos";
import { telaEfetiva } from "./telas";

/** Espera do login quando o servidor não informa `espera_s`. */
export const ESPERA_LOGIN_S = 5 * 60;
/** Teto para a resposta final do Projudi quando o servidor não informa `projudi_teto_s`. */
export const TETO_PROJUDI_S = 8 * 60;
/** Folga somada ao `projudi_teto_s` do servidor. */
export const FOLGA_PROJUDI_S = 30;
export const MAX_AVISOS = 6;
export const NOTA_NAO_ABERTA = "Não foi aberta";
export const ID_ETAPA_LOGIN = "tjpr-login";
export const ID_ETAPA_PROJUDI = "projudi";
export const NOTA_PROJUDI_ANDAMENTO = "Filtrando e ordenando no Projudi. Se o Chrome abrir a aba do Playwright, clique em Allow.";
export const NOTA_PROJUDI_CONCLUIDO = "Filtrado pelo localizador e ordenado por Recebimento.";
export const MSG_PROJUDI_FALHOU = "Não foi possível filtrar e ordenar no Projudi.";
/** Nota do login do TJPR quando o painel não conseguiu apertar ENTRAR. */
export const PEDIDO_LOGIN_SEM_ENTRAR = "Faça o login e o código de uso único";

export interface EtapaRotina {
  id: string;
  nome: string;
  esperaLogin: boolean;
  pedidoLogin?: string;
}

export interface Painel {
  fase: "parada" | "rodando" | "terminada";
  etapas: EtapaRotina[];
  estados: EstadoEtapa[];
  notas: string[];
  /** Etapa em foco: a do login enquanto espera; depois, a primeira das demais. */
  atual: number;
  segundos: number;
  /** Horário-limite do login (ms, `Date.now()`); a contagem sai dele, não de tiques. */
  limite: number | null;
  inicio: string | null;
  avisos: Aviso[];
  proximoAviso: number;
  /** O login já foi confirmado (o segundo clique não faz nada). */
  confirmado: boolean;
  /** O tempo do login acabou: o painel deve chamar `avisar` uma vez. */
  tempoEsgotado: boolean;
  /** O painel apertou ENTRAR no login do TJPR: falta só o código de uso único. */
  entrar: boolean;
  /** O servidor percebe o login sozinho: o botão é só reserva. */
  detectaLogin: boolean;
  /** Segundos de espera do login nesta execução. */
  esperaS: number;
  /** Teto da automação do Projudi nesta execução, em segundos. */
  tetoProjudiS: number;
  /** Horário-limite da automação do Projudi; diferente de null enquanto ela não responde. */
  limiteProjudi: number | null;
}

export type Evento =
  | { tipo: "configurar"; etapas: EtapaRotina[] }
  | { tipo: "iniciar"; hora: string }
  | { tipo: "loginPedido"; hora: string; agora: number; entrar?: boolean; detectaLogin?: boolean; esperaS?: number }
  | { tipo: "tique"; hora: string; agora: number }
  | { tipo: "loginConfirmado"; hora: string }
  | { tipo: "loginEsgotado"; hora: string }
  | { tipo: "semDeteccao"; hora: string }
  | { tipo: "abertas"; hora: string; abertas: Item[]; monitores: 1 | 2; agora?: number; projudiAutomatico?: boolean; tetoProjudiS?: number; unica?: boolean; pendencias?: Record<string, string> }
  | { tipo: "projudi"; hora: string; resultado: "concluida" | "falhou"; mensagem?: string }
  | { tipo: "falhou"; hora: string; mensagem: string }
  | { tipo: "cancelar"; hora: string }
  | { tipo: "avisar"; aviso: TipoAviso; hora: string; texto: string };

export function painelInicial(etapas: EtapaRotina[] = []): Painel {
  return {
    fase: "parada",
    etapas,
    estados: etapas.map(() => "aguardando"),
    notas: etapas.map(() => ""),
    atual: -1,
    segundos: 0,
    limite: null,
    inicio: null,
    avisos: [],
    proximoAviso: 1,
    confirmado: false,
    tempoEsgotado: false,
    entrar: false,
    detectaLogin: false,
    esperaS: ESPERA_LOGIN_S,
    tetoProjudiS: TETO_PROJUDI_S,
    limiteProjudi: null,
  };
}

export function formatarTempo(segundos: number): string {
  const s = Math.max(0, segundos);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

/** Duração curta: "5 min", "45 s", "1 min 30 s". */
export function duracao(segundos: number): string {
  const min = Math.floor(segundos / 60);
  const s = segundos % 60;
  if (!min) return `${s} s`;
  return s ? `${min} min ${s} s` : `${min} min`;
}

export function msgProjudiSemResposta(tetoS: number): string {
  return `Sem resposta do Projudi em ${duracao(tetoS)}. Confira no Chrome.`;
}

/** Notas extras de cada etapa aberta. */
export function notaExtra(id: string): string {
  if (id === ID_ETAPA_PROJUDI) return "Filtro não automático desta vez: confira o Projudi.";
  if (id === "planilha-gabinete") return "Escolha a aba do mês mais recente.";
  if (id === "trello" || id === "sharepoint" || id.startsWith("sharepoint-")) return "Faça o login se pedir.";
  return "";
}

function notaAberta(id: string, tela: Tela, monitores: 1 | 2): string {
  const base = telaEfetiva(tela, monitores) === "principal" ? "Aberta na tela principal" : "Aberta na tela secundária";
  const extra = notaExtra(id);
  return extra ? `${base} · ${extra}` : base;
}

/** Nota da etapa aberta na janela única da rotina (grupo "Gabinete"). */
function notaUnica(id: string, pendencia?: string): string {
  const base = 'Aberta no grupo "Gabinete"';
  if (pendencia === "login") return `${base} · Faça o login nessa aba.`;
  if (pendencia === "mes") return `${base} · Escolha a aba do mês mais recente.`;
  if (id === ID_ETAPA_PROJUDI) return `${base} · ${notaExtra(id)}`;
  return id === "planilha-gabinete" ? `${base}, na aba do mês mais recente` : base;
}

function indiceLogin(p: Painel): number {
  const i = p.etapas.findIndex((e) => e.id === ID_ETAPA_LOGIN);
  return i >= 0 ? i : 0;
}

function avisar(p: Painel, tipo: TipoAviso, hora: string, texto: string): Painel {
  const aviso = { id: p.proximoAviso, tipo, hora, texto };
  return { ...p, avisos: [aviso, ...p.avisos].slice(0, MAX_AVISOS), proximoAviso: p.proximoAviso + 1 };
}

function notaLogin(etapa: EtapaRotina, restante: number, entrar: boolean): string {
  const pedido = etapa.id === ID_ETAPA_LOGIN && !entrar ? PEDIDO_LOGIN_SEM_ENTRAR : (etapa.pedidoLogin ?? "Esperando seu login");
  return `${pedido} · ${formatarTempo(restante)} restantes`;
}

/** Texto do pedido de login na tela e no aviso. `detecta`: o painel percebe o login sozinho. */
export function textoPedidoLogin(entrar: boolean, detecta = false): string {
  if (detecta) {
    const pedido = entrar
      ? "A Intranet abriu no Chrome e o painel apertou ENTRAR com a senha salva. Só digite o código de uso único"
      : "A Intranet abriu no Chrome. Faça o login e digite o código de uso único";
    return `${pedido}: o painel percebe o login e segue sozinho. Clique em "Já fiz o login" só se ele não perceber.`;
  }
  return entrar
    ? 'A Intranet abriu no Chrome e o painel apertou ENTRAR com a senha salva. Digite o código de uso único, depois clique em "Já fiz o login".'
    : 'A Intranet abriu no Chrome. Faça o login e o código de uso único, depois clique em "Já fiz o login".';
}

/** Encerra a rotina: toda etapa que estava esperando ou abrindo vira "falhou" com `nota`. */
function encerrar(p: Painel, nota: string): Painel {
  const estados = [...p.estados];
  const notas = [...p.notas];
  estados.forEach((e, i) => {
    if (e === "login" || e === "andamento") {
      estados[i] = "falhou";
      notas[i] = nota;
    }
  });
  return { ...p, estados, notas, fase: "terminada", atual: -1, segundos: 0, limite: null, limiteProjudi: null };
}

/** O tempo do login acabou (relógio do painel ou resposta do servidor). */
function esgotarLogin(p: Painel, hora: string): Painel {
  const etapa = p.etapas[p.atual];
  const prazo = duracao(p.esperaS);
  const parado = encerrar(p, `Login não feito em ${prazo}`);
  const texto = `${etapa.nome}: login não feito em ${prazo}. A rotina parou e as outras etapas não foram abertas.`;
  return avisar({ ...parado, tempoEsgotado: true }, "erro", hora, texto);
}

/** Termina a rotina com o aviso final, conforme as etapas que não foram abertas. */
function concluir(p: Painel, hora: string, falhas: number): Painel {
  const fim = { ...p, fase: "terminada" as const, atual: -1, segundos: 0, limite: null, limiteProjudi: null };
  return falhas
    ? avisar(fim, "atencao", hora, `Rotina terminou, mas ${falhas} etapa(s) não foram abertas.`)
    : avisar(fim, "informacao", hora, "Rotina concluída. Todas as etapas foram abertas.");
}

/** Fecha a etapa do Projudi e, com ela, a rotina. */
function fimProjudi(p: Painel, hora: string, ok: boolean, mensagem: string): Painel {
  const i = p.etapas.findIndex((e) => e.id === ID_ETAPA_PROJUDI);
  if (p.fase !== "rodando" || p.limiteProjudi === null || i < 0) return p;
  const falhas = p.estados.filter((e, k) => k !== i && e === "falhou").length;
  const estados = [...p.estados];
  const notas = [...p.notas];
  estados[i] = ok ? "concluida" : "falhou";
  notas[i] = ok ? NOTA_PROJUDI_CONCLUIDO : mensagem || MSG_PROJUDI_FALHOU;
  const feito = { ...p, estados, notas };
  if (ok) return concluir(feito, hora, falhas);
  const comErro = avisar(feito, "erro", hora, `${p.etapas[i].nome}: ${notas[i]}`);
  if (falhas) return concluir(comErro, hora, falhas);
  return { ...comErro, fase: "terminada", atual: -1, limiteProjudi: null };
}

export function reduzir(p: Painel, evento: Evento): Painel {
  switch (evento.tipo) {
    case "configurar":
      return p.fase === "rodando" ? p : { ...painelInicial(evento.etapas), avisos: p.avisos, proximoAviso: p.proximoAviso };
    case "avisar":
      return avisar(p, evento.aviso, evento.hora, evento.texto);
    case "iniciar": {
      if (p.fase === "rodando" || p.etapas.length === 0) return p;
      const limpo = { ...painelInicial(p.etapas), avisos: p.avisos, proximoAviso: p.proximoAviso, fase: "rodando" as const, inicio: evento.hora };
      const i = indiceLogin(limpo);
      const estados = [...limpo.estados];
      estados[i] = "andamento";
      return avisar({ ...limpo, estados, atual: i }, "informacao", evento.hora, "Rotina iniciada. Abrindo a Intranet no Chrome.");
    }
    case "loginPedido": {
      if (p.fase !== "rodando" || p.confirmado || p.atual < 0 || p.estados[p.atual] !== "andamento") return p;
      const etapa = p.etapas[p.atual];
      const entrar = evento.entrar === true;
      const detectaLogin = evento.detectaLogin === true;
      const pedida = evento.esperaS ?? 0;
      const esperaS = Number.isInteger(pedida) && pedida > 0 ? pedida : ESPERA_LOGIN_S;
      const estados = [...p.estados];
      const notas = [...p.notas];
      estados[p.atual] = "login";
      notas[p.atual] = notaLogin(etapa, esperaS, entrar);
      const texto = textoPedidoLogin(entrar, detectaLogin).replace(/^A Intranet/, "a Intranet");
      const condicao = detectaLogin ? "o login não for feito" : "não clicar";
      return avisar(
        { ...p, estados, notas, entrar, detectaLogin, esperaS, segundos: esperaS, limite: evento.agora + esperaS * 1000 },
        "atencao",
        evento.hora,
        `${etapa.nome}: ${texto} Se ${condicao} em ${duracao(esperaS)}, a rotina para.`,
      );
    }
    case "tique": {
      if (p.limiteProjudi !== null && evento.agora >= p.limiteProjudi) return fimProjudi(p, evento.hora, false, msgProjudiSemResposta(p.tetoProjudiS));
      if (p.fase !== "rodando" || p.atual < 0 || p.estados[p.atual] !== "login") return p;
      const segundos = Math.ceil(((p.limite ?? evento.agora) - evento.agora) / 1000);
      const etapa = p.etapas[p.atual];
      if (segundos <= 0) return esgotarLogin(p, evento.hora);
      const notas = [...p.notas];
      notas[p.atual] = notaLogin(etapa, segundos, p.entrar);
      return { ...p, segundos, notas };
    }
    case "loginConfirmado": {
      if (p.fase !== "rodando" || p.confirmado || p.atual < 0 || p.estados[p.atual] !== "login") return p;
      const i = p.atual;
      const estados = p.estados.map((_e, k): EstadoEtapa => (k === i ? "concluida" : "andamento"));
      const notas = p.notas.map((n, k) => (k === i ? "" : n));
      const proxima = estados.findIndex((e) => e === "andamento");
      const seguinte = { ...p, estados, notas, confirmado: true, segundos: 0, limite: null, atual: proxima };
      if (proxima < 0) return avisar({ ...seguinte, fase: "terminada" }, "informacao", evento.hora, "Rotina concluída. Todas as etapas foram abertas.");
      return avisar(seguinte, "informacao", evento.hora, `${p.etapas[i].nome}: login confirmado. Abrindo as demais etapas.`);
    }
    case "loginEsgotado": {
      if (p.fase !== "rodando" || p.confirmado || p.atual < 0 || p.estados[p.atual] !== "login") return p;
      return esgotarLogin(p, evento.hora);
    }
    case "semDeteccao": {
      if (p.fase !== "rodando" || !p.detectaLogin || p.confirmado || p.atual < 0 || p.estados[p.atual] !== "login") return p;
      const texto = `${p.etapas[p.atual].nome}: o painel não consegue perceber o login. Depois de entrar, clique em "Já fiz o login".`;
      return avisar({ ...p, detectaLogin: false }, "atencao", evento.hora, texto);
    }
    case "projudi":
      return fimProjudi(p, evento.hora, evento.resultado === "concluida", evento.mensagem ?? "");
    case "abertas": {
      if (p.fase !== "rodando" || !p.confirmado || p.limiteProjudi !== null) return p;
      const estados = [...p.estados];
      const notas = [...p.notas];
      let falhas = 0;
      let projudi = -1;
      p.etapas.forEach((etapa, i) => {
        if (estados[i] !== "andamento") return;
        if (evento.projudiAutomatico && etapa.id === ID_ETAPA_PROJUDI) {
          projudi = i;
          notas[i] = NOTA_PROJUDI_ANDAMENTO;
          return;
        }
        const achada = evento.abertas.find((a) => a.id === etapa.id);
        if (achada) {
          estados[i] = "concluida";
          notas[i] = evento.unica ? notaUnica(etapa.id, evento.pendencias?.[etapa.id]) : notaAberta(etapa.id, achada.tela, evento.monitores);
        } else {
          estados[i] = "falhou";
          notas[i] = NOTA_NAO_ABERTA;
          falhas++;
        }
      });
      const feito = { ...p, estados, notas };
      if (projudi < 0) return concluir(feito, evento.hora, falhas);
      const tetoProjudiS = evento.tetoProjudiS && evento.tetoProjudiS > 0 ? evento.tetoProjudiS : TETO_PROJUDI_S;
      const limiteProjudi = (evento.agora ?? Date.now()) + tetoProjudiS * 1000;
      const esperando = { ...feito, atual: projudi, tetoProjudiS, limiteProjudi };
      const resto = falhas ? `${falhas} etapa(s) não foram abertas. ` : "";
      return avisar(esperando, falhas ? "atencao" : "informacao", evento.hora, `${resto}${NOTA_PROJUDI_ANDAMENTO}`);
    }
    case "falhou": {
      if (p.fase !== "rodando") return p;
      return avisar(encerrar(p, NOTA_NAO_ABERTA), "erro", evento.hora, evento.mensagem);
    }
    case "cancelar": {
      if (p.fase !== "rodando") return p;
      let texto = "Rotina cancelada por você. As etapas seguintes não foram abertas; as janelas já pedidas ao Chrome podem abrir mesmo assim.";
      if (p.limiteProjudi !== null) texto = "Rotina cancelada por você. O painel parou de acompanhar o Projudi; a automação já iniciada no Chrome pode continuar.";
      else if (p.confirmado) texto += " A automação já iniciada no Chrome pode continuar.";
      return avisar(encerrar(p, "Cancelada por você"), "atencao", evento.hora, texto);
    }
  }
}

export function concluidas(p: Painel): number {
  return p.estados.filter((e) => e === "concluida").length;
}
