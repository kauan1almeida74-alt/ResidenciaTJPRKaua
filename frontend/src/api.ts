import { ESPERA_LOGIN_S, FOLGA_PROJUDI_S, TETO_PROJUDI_S } from "./rotina";
import type { DadosPainel, Item, Tela } from "./tipos";

type Buscar = (url: string, init?: RequestInit) => Promise<Response>;

function item(bruto: unknown): Item | null {
  if (!bruto || typeof bruto !== "object") return null;
  const { id, nome, tela } = bruto as Record<string, unknown>;
  if (typeof id !== "string" || typeof nome !== "string") return null;
  return { id, nome, tela: (tela === "secundaria" ? "secundaria" : "principal") as Tela };
}

function lista(bruta: unknown): Item[] {
  return Array.isArray(bruta) ? bruta.map(item).filter((i): i is Item => i !== null) : [];
}

/** Lê /api/etapas e confere o formato antes de usar. */
export async function buscarDados(buscar: Buscar = fetch): Promise<DadosPainel> {
  const resposta = await buscar("/api/etapas");
  if (!resposta.ok) throw new Error(`O servidor respondeu ${resposta.status}.`);
  const bruto = (await resposta.json()) as Record<string, unknown>;
  const dados: DadosPainel = {
    monitores: bruto.monitores === 2 ? 2 : 1,
    etapas: lista(bruto.etapas),
    atalhos: lista(bruto.atalhos),
  };
  if (typeof bruto.titulo === "string" && bruto.titulo) dados.titulo = bruto.titulo;
  if (typeof bruto.aviso === "string" && bruto.aviso) dados.aviso = bruto.aviso;
  return dados;
}

export async function servidorNoAr(buscar: Buscar = fetch): Promise<boolean> {
  try {
    const resposta = await buscar("/api/saude");
    return resposta.ok && (await resposta.json()).ok === true;
  } catch {
    return false;
  }
}

export const MSG_SEM_SERVIDOR = "Não foi possível falar com o servidor do painel";

/** Erro com texto seguro para mostrar ao usuário (nunca traz endereço). */
export class ErroPainel extends Error {
  constructor(mensagem: string, readonly status?: number) {
    super(mensagem);
  }
}

export interface RespostaAbrir {
  abertas: Item[];
  simulado: boolean;
  /** O painel apertou ENTRAR no login do TJPR (só no grupo "login"). */
  entrar: boolean;
  /** O servidor percebe o login sozinho (só no grupo "login"). */
  detectaLogin: boolean;
  /** Segundos de espera do login. */
  esperaS: number;
  /** O servidor filtra e ordena o Projudi (só no grupo "demais"). */
  projudiAutomatico: boolean;
  /** Quanto o painel espera pelo Projudi: `projudi_teto_s` mais a folga. */
  tetoProjudiS: number;
  /** Tudo aberto numa janela só, no grupo "Gabinete" (só no grupo "demais"). */
  unica: boolean;
  /** O que falta fazer à mão em cada etapa aberta: "login" ou "mes". */
  pendencias: Record<string, string>;
}

const LOGINS = ["parado", "esperando", "feito", "tempo", "indisponivel"] as const;
const PROJUDIS = ["parado", "andamento", "concluida", "falhou"] as const;

export interface EstadoRotina {
  login: (typeof LOGINS)[number];
  projudi: (typeof PROJUDIS)[number];
  projudiMensagem: string;
}

/** Lê /api/rotina/estado; valor desconhecido vale "parado". */
export async function estadoRotina(buscar: Buscar = fetch): Promise<EstadoRotina> {
  const resposta = await buscar("/api/rotina/estado", { cache: "no-store" });
  if (!resposta.ok) throw new ErroPainel(MSG_SEM_SERVIDOR, resposta.status);
  const bruto = (await resposta.json()) as Record<string, unknown>;
  return {
    login: LOGINS.find((v) => v === bruto.login) ?? "parado",
    projudi: PROJUDIS.find((v) => v === bruto.projudi) ?? "parado",
    projudiMensagem: typeof bruto.projudi_mensagem === "string" ? bruto.projudi_mensagem : "",
  };
}

/** Busca a chave da sessão. Guarde-a só na memória. */
export async function obterChave(buscar: Buscar = fetch): Promise<string> {
  let resposta: Response;
  try {
    resposta = await buscar("/api/sessao");
  } catch {
    throw new ErroPainel(MSG_SEM_SERVIDOR);
  }
  const corpo = resposta.ok ? ((await resposta.json().catch(() => null)) as Record<string, unknown> | null) : null;
  if (!corpo || typeof corpo.chave !== "string" || !corpo.chave) throw new ErroPainel(MSG_SEM_SERVIDOR);
  return corpo.chave;
}

async function enviar(rota: string, corpo: unknown, chave: string, buscar: Buscar): Promise<Record<string, unknown>> {
  let resposta: Response;
  try {
    resposta = await buscar(rota, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Painel-Chave": chave },
      body: JSON.stringify(corpo),
    });
  } catch {
    throw new ErroPainel(MSG_SEM_SERVIDOR);
  }
  const bruto = (await resposta.json().catch(() => null)) as Record<string, unknown> | null;
  if (!resposta.ok) {
    const erro = bruto && typeof bruto.erro === "string" && bruto.erro ? bruto.erro : MSG_SEM_SERVIDOR;
    throw new ErroPainel(erro, resposta.status);
  }
  if (!bruto) throw new ErroPainel(MSG_SEM_SERVIDOR);
  return bruto;
}

export async function abrirRotina(
  grupo: "login" | "demais",
  monitores: 1 | 2,
  chave: string,
  buscar: Buscar = fetch,
): Promise<RespostaAbrir> {
  const bruto = await enviar("/api/rotina/abrir", { grupo, monitores }, chave, buscar);
  const espera = bruto.espera_s;
  const teto = bruto.projudi_teto_s;
  return {
    abertas: lista(bruto.abertas),
    simulado: bruto.simulado === true,
    entrar: bruto.entrar === true,
    detectaLogin: bruto.detecta_login === true,
    esperaS: typeof espera === "number" && Number.isInteger(espera) && espera > 0 ? espera : ESPERA_LOGIN_S,
    projudiAutomatico: bruto.projudi_automatico === true,
    unica: bruto.unica === true,
    pendencias: bruto.pendencias && typeof bruto.pendencias === "object" ? (bruto.pendencias as Record<string, string>) : {},
    tetoProjudiS: typeof teto === "number" && Number.isFinite(teto) && teto > 0 ? Math.ceil(teto) + FOLGA_PROJUDI_S : TETO_PROJUDI_S,
  };
}

export async function avisarUsuario(motivo: "login-tjpr-tempo", chave: string, buscar: Buscar = fetch): Promise<{ simulado: boolean }> {
  const bruto = await enviar("/api/avisar", { motivo }, chave, buscar);
  return { simulado: bruto.simulado === true };
}

/**
 * Usa a chave guardada em `estado` (busca uma se faltar). Se o servidor recusar com 403
 * (chave velha, por exemplo depois de reiniciar o servidor), busca outra e tenta uma única vez.
 */
export async function comChave<T>(
  estado: { chave: string | null },
  usar: (chave: string) => Promise<T>,
  buscar: Buscar = fetch,
): Promise<T> {
  estado.chave ??= await obterChave(buscar);
  try {
    return await usar(estado.chave);
  } catch (e) {
    if (!(e instanceof ErroPainel) || e.status !== 403) throw e;
    estado.chave = null;
    estado.chave = await obterChave(buscar);
    return usar(estado.chave);
  }
}
