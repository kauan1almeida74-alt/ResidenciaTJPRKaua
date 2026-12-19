import type { Tela } from "./tipos";

/** Com um monitor só, tudo abre na tela principal. */
export function telaEfetiva(tela: Tela, monitores: 1 | 2): Tela {
  return monitores === 1 ? "principal" : tela;
}

export function nomeTela(tela: Tela, monitores: 1 | 2): string {
  return telaEfetiva(tela, monitores) === "principal" ? "Tela principal" : "Tela secundária";
}
