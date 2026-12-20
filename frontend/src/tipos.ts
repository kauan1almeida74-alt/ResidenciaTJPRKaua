export type Tela = "principal" | "secundaria";

/** Etapa ou atalho como a API devolve: só id, nome e tela. */
export interface Item {
  id: string;
  nome: string;
  tela: Tela;
}

export interface DadosPainel {
  monitores: 1 | 2;
  etapas: Item[];
  atalhos: Item[];
  titulo?: string;
  aviso?: string;
}

export type EstadoEtapa = "aguardando" | "andamento" | "login" | "concluida" | "falhou";

export type TipoAviso = "erro" | "atencao" | "informacao";

export interface Aviso {
  id: number;
  tipo: TipoAviso;
  hora: string;
  texto: string;
}
