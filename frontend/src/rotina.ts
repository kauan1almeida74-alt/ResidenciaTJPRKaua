/**
 * Estado da rotina de abertura. O redutor é puro: ele não abre nada nem fala com o servidor.
 * Quem chama a API (`api.ts`, a partir de `App.tsx`) traduz as respostas nestes eventos:
 * `iniciar`, `loginPedido` (Intranet aberta, espera o login; `entrar` diz se o painel apertou ENTRAR),
 * `tique` (1 s), `loginConfirmado`,
 * `abertas` (resposta do grupo "demais"), `falhou` (erro de rede ou do servidor), `cancelar` e `avisar`.
 */
import type { Aviso, EstadoEtapa, Item, Tela, TipoAviso } from "./tipos";
import { telaEfetiva } from "./telas";

export const ESPERA_LOGIN_S = 5 * 60;
export const MAX_AVISOS = 6;
export const NOTA_SEM_LOGIN = "Login não feito em 5 min";
export const NOTA_NAO_ABERTA = "Não foi aberta";
export const ID_ETAPA_LOGIN = "tjpr-login";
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
}

export type Evento =
  | { tipo: "configurar"; etapas: EtapaRotina[] }
  | { tipo: "iniciar"; hora: string }
  | { tipo: "loginPedido"; hora: string; agora: number; entrar?: boolean }
  | { tipo: "tique"; hora: string; agora: number }
  | { tipo: "loginConfirmado"; hora: string }
  | { tipo: "abertas"; hora: string; abertas: Item[]; monitores: 1 | 2 }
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
  };
}

export function formatarTempo(segundos: number): string {
  const s = Math.max(0, segundos);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

/** Notas extras de cada etapa aberta. */
export function notaExtra(id: string): string {
  if (id === "projudi") return "Filtro do localizador e ordem por Recebimento: peça a rotina completa ao Claude.";
  if (id === "planilha-gabinete") return "Escolha a aba do mês mais recente.";
  if (id === "trello" || id === "sharepoint" || id.startsWith("sharepoint-")) return "Faça o login se pedir.";
  return "";
}

function notaAberta(id: string, tela: Tela, monitores: 1 | 2): string {
  const base = telaEfetiva(tela, monitores) === "principal" ? "Aberta na tela principal" : "Aberta na tela secundária";
  const extra = notaExtra(id);
  return extra ? `${base} · ${extra}` : base;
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

/** Texto do pedido de login na tela e no aviso. */
export function textoPedidoLogin(entrar: boolean): string {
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
  return { ...p, estados, notas, fase: "terminada", atual: -1, segundos: 0, limite: null };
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
      const estados = [...p.estados];
      const notas = [...p.notas];
      estados[p.atual] = "login";
      notas[p.atual] = notaLogin(etapa, ESPERA_LOGIN_S, entrar);
      const texto = textoPedidoLogin(entrar).replace(/^A Intranet/, "a Intranet");
      return avisar(
        { ...p, estados, notas, entrar, segundos: ESPERA_LOGIN_S, limite: evento.agora + ESPERA_LOGIN_S * 1000 },
        "atencao",
        evento.hora,
        `${etapa.nome}: ${texto} Se não clicar em 5 min, a rotina para.`,
      );
    }
    case "tique": {
      if (p.fase !== "rodando" || p.atual < 0 || p.estados[p.atual] !== "login") return p;
      const segundos = Math.ceil(((p.limite ?? evento.agora) - evento.agora) / 1000);
      const etapa = p.etapas[p.atual];
      if (segundos <= 0) {
        const parado = encerrar(p, NOTA_SEM_LOGIN);
        return avisar({ ...parado, tempoEsgotado: true }, "erro", evento.hora, `${etapa.nome}: login não feito em 5 min. A rotina parou e as outras etapas não foram abertas.`);
      }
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
    case "abertas": {
      if (p.fase !== "rodando" || !p.confirmado) return p;
      const estados = [...p.estados];
      const notas = [...p.notas];
      let falhas = 0;
      p.etapas.forEach((etapa, i) => {
        if (estados[i] !== "andamento") return;
        const achada = evento.abertas.find((a) => a.id === etapa.id);
        if (achada) {
          estados[i] = "concluida";
          notas[i] = notaAberta(etapa.id, achada.tela, evento.monitores);
        } else {
          estados[i] = "falhou";
          notas[i] = NOTA_NAO_ABERTA;
          falhas++;
        }
      });
      const fim = { ...p, estados, notas, fase: "terminada" as const, atual: -1, segundos: 0, limite: null };
      return falhas
        ? avisar(fim, "atencao", evento.hora, `Rotina terminou, mas ${falhas} etapa(s) não foram abertas.`)
        : avisar(fim, "informacao", evento.hora, "Rotina concluída. Todas as etapas foram abertas.");
    }
    case "falhou": {
      if (p.fase !== "rodando") return p;
      return avisar(encerrar(p, NOTA_NAO_ABERTA), "erro", evento.hora, evento.mensagem);
    }
    case "cancelar": {
      if (p.fase !== "rodando") return p;
      return avisar(encerrar(p, "Cancelada por você"), "atencao", evento.hora, "Rotina cancelada por você. As etapas seguintes não foram abertas; as janelas já pedidas ao Chrome podem abrir mesmo assim.");
    }
  }
}

export function concluidas(p: Painel): number {
  return p.estados.filter((e) => e === "concluida").length;
}
