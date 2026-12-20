import { duracao, ESPERA_LOGIN_S } from "./rotina";

/** Textos de apoio das etapas conhecidas (ids de config/acessos.exemplo.json). Nada aqui é dado pessoal. */
export interface Descricao {
  detalhe: string;
  /** A etapa só termina depois que o usuário faz o login. */
  esperaLogin?: boolean;
  /** O que aparece enquanto a etapa espera o login. */
  pedidoLogin?: string;
}

const DESCRICOES: Record<string, Descricao> = {
  "tjpr-login": {
    detalhe: "", // montado em `descricao`, com o tempo de espera
    esperaLogin: true,
    pedidoLogin: "Digite o código de uso único",
  },
  "planilha-gabinete": { detalhe: "Na aba do mês mais recente" },
  "planilha-2": { detalhe: "Planilha de correções" },
  projudi: { detalhe: "Despacho Inicial, filtrado pelo seu localizador, ordenado por Recebimento" },
  trello: { detalhe: "Abre e espera o seu login", esperaLogin: true, pedidoLogin: "Faça o login no Trello" },
};

export function descricao(id: string, esperaS = ESPERA_LOGIN_S): Descricao {
  if (id === "tjpr-login") return { ...DESCRICOES[id], detalhe: `Código de uso único · espera de até ${duracao(esperaS)}` };
  const conhecida = DESCRICOES[id];
  if (conhecida) return conhecida;
  if (id.startsWith("sharepoint-")) return { detalhe: "Abre a pasta no SharePoint" };
  return { detalhe: "" };
}
