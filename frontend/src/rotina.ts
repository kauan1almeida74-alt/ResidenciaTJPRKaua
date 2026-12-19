/**
 * Simulação da rotina de abertura. Nenhum site é aberto: só os estados mudam.
 * Quando a automação real (Playwright) chegar, ela substitui os eventos `tique` e `loginFeito`.
 */
import type { Aviso, EstadoEtapa, TipoAviso } from "./tipos";

export const ESPERA_LOGIN_S = 5 * 60;
export const DURACAO_ETAPA_S = 2;
export const MAX_AVISOS = 6;

export interface EtapaSimulada {
  nome: string;
  esperaLogin: boolean;
  pedidoLogin?: string;
}

export interface Painel {
  fase: "parada" | "rodando" | "terminada";
  etapas: EtapaSimulada[];
  estados: EstadoEtapa[];
  notas: string[];
  atual: number;
  segundos: number;
  inicio: string | null;
  avisos: Aviso[];
  proximoAviso: number;
}

export type Evento =
  | { tipo: "configurar"; etapas: EtapaSimulada[] }
  | { tipo: "iniciar"; hora: string }
  | { tipo: "tique"; hora: string }
  | { tipo: "loginFeito"; hora: string }
  | { tipo: "cancelar"; hora: string }
  | { tipo: "avisar"; aviso: TipoAviso; hora: string; texto: string };

export function painelInicial(etapas: EtapaSimulada[] = []): Painel {
  return {
    fase: "parada",
    etapas,
    estados: etapas.map(() => "aguardando"),
    notas: etapas.map(() => ""),
    atual: -1,
    segundos: 0,
    inicio: null,
    avisos: [],
    proximoAviso: 1,
  };
}

export function formatarTempo(segundos: number): string {
  const s = Math.max(0, segundos);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

function avisar(p: Painel, tipo: TipoAviso, hora: string, texto: string): Painel {
  const aviso = { id: p.proximoAviso, tipo, hora, texto };
  return { ...p, avisos: [aviso, ...p.avisos].slice(0, MAX_AVISOS), proximoAviso: p.proximoAviso + 1 };
}

function notaLogin(etapa: EtapaSimulada, restante: number): string {
  return `${etapa.pedidoLogin ?? "Esperando seu login"} · ${formatarTempo(restante)} restantes`;
}

/** Põe a etapa `i` em andamento ou esperando login; se não houver mais etapas, termina. */
function entrarNaEtapa(p: Painel, i: number, hora: string): Painel {
  if (i >= p.etapas.length) {
    return avisar({ ...p, fase: "terminada", atual: -1 }, "informacao", hora, "Rotina concluída (simulação). Todas as etapas terminaram.");
  }
  const etapa = p.etapas[i];
  const estados = [...p.estados];
  const notas = [...p.notas];
  if (etapa.esperaLogin) {
    estados[i] = "login";
    notas[i] = notaLogin(etapa, ESPERA_LOGIN_S);
    const proximo = { ...p, estados, notas, atual: i, segundos: ESPERA_LOGIN_S };
    return avisar(proximo, "atencao", hora, `${etapa.nome}: esperando o seu login. Se ele não for feito em 5 min, a rotina para com o aviso "Login não feito em 5 min".`);
  }
  estados[i] = "andamento";
  notas[i] = "";
  return { ...p, estados, notas, atual: i, segundos: DURACAO_ETAPA_S };
}

function concluirAtual(p: Painel, hora: string): Painel {
  const estados = [...p.estados];
  const notas = [...p.notas];
  estados[p.atual] = "concluida";
  notas[p.atual] = "";
  return entrarNaEtapa({ ...p, estados, notas }, p.atual + 1, hora);
}

function falharAtual(p: Painel, hora: string, nota: string, tipo: TipoAviso, texto: string): Painel {
  const estados = [...p.estados];
  const notas = [...p.notas];
  estados[p.atual] = "falhou";
  notas[p.atual] = nota;
  return avisar({ ...p, estados, notas, fase: "terminada", atual: -1, segundos: 0 }, tipo, hora, texto);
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
      const iniciado = avisar(limpo, "informacao", evento.hora, "Rotina iniciada (simulação: nenhum site é aberto).");
      return entrarNaEtapa(iniciado, 0, evento.hora);
    }
    case "tique": {
      if (p.fase !== "rodando" || p.atual < 0) return p;
      const segundos = p.segundos - 1;
      const etapa = p.etapas[p.atual];
      if (p.estados[p.atual] === "login") {
        if (segundos <= 0) {
          return falharAtual(p, evento.hora, "Login não feito em 5 min", "erro", `${etapa.nome}: login não feito em 5 min. A rotina parou.`);
        }
        const notas = [...p.notas];
        notas[p.atual] = notaLogin(etapa, segundos);
        return { ...p, segundos, notas };
      }
      return segundos <= 0 ? concluirAtual(p, evento.hora) : { ...p, segundos };
    }
    case "loginFeito":
      if (p.fase !== "rodando" || p.estados[p.atual] !== "login") return p;
      return concluirAtual(avisar(p, "informacao", evento.hora, `${p.etapas[p.atual].nome}: login confirmado.`), evento.hora);
    case "cancelar":
      if (p.fase !== "rodando" || p.atual < 0) return p;
      return falharAtual(p, evento.hora, "Cancelada por você", "atencao", "Rotina cancelada por você. As etapas seguintes não foram feitas.");
  }
}

export function concluidas(p: Painel): number {
  return p.estados.filter((e) => e === "concluida").length;
}
