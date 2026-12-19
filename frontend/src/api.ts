import type { DadosPainel, Item, Tela } from "./tipos";

type Buscar = (url: string) => Promise<Response>;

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
