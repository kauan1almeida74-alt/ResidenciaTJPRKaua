// Inserção minutas Projudi: textos do painel. O procedimento completo está na skill `insercao-minutas-projudi`.
export type TipoMinuta = "voto" | "monocratica" | "despacho";

export interface PassoMinuta {
  nome: string;
  detalhe: string;
  /** O passo para e espera o OK do usuário no Claude. */
  ok?: boolean;
}

export const TIPOS_MINUTA: { id: TipoMinuta; nome: string }[] = [
  { id: "voto", nome: "Voto" },
  { id: "monocratica", nome: "Monocrática" },
  { id: "despacho", nome: "Despacho" },
];

const POR_TIPO: Record<TipoMinuta, { pedido: string; documento: string; colar: string; movimento: string }> = {
  voto: {
    pedido: "de voto (Julgamento Colegiado)",
    documento: "Marca Julgamento Colegiado e abre o editor do voto",
    colar: "Ementa, Vistos, relatório e fundamentação entre os marcadores XXX; Arial 14 e estilos Ementa, Parágrafo 1 e Citação",
    movimento: "Conforme a ementa e o último tópico: 237, 238, 239 ou 871; nos outros casos, pergunta a você",
  },
  monocratica: {
    pedido: "de decisão monocrática (Julgamento Monocrático)",
    documento: "Marca Julgamento Monocrático e usa o modelo Documento em Branco (Juiz)",
    colar: "Do item 1 até o final, no lugar de INSIRA O TEXTO AQUI; Arial 14, Parágrafo 1 e assinatura ajustada",
    movimento: "Procura na lupa, em 193 - Julgamento; se couber mais de um, pergunta a você",
  },
  despacho: {
    pedido: "de despacho",
    documento: "Confere que Despacho está marcado e usa o modelo Documento em Branco (Juiz)",
    colar: "Do item 1 até o final, no lugar de INSIRA O TEXTO AQUI; Arial 14, Parágrafo 1 e assinatura ajustada",
    movimento: "Normalmente 11010 - Mero expediente; se o texto pedir outro, pergunta a você",
  },
};

export function passosDaMinuta(tipo: TipoMinuta): PassoMinuta[] {
  const t = POR_TIPO[tipo];
  return [
    { nome: "Planilha Gabinete", detalhe: "Acha as suas minutas já corrigidas e ainda não inseridas; você escolhe qual" },
    { nome: "Versão final no SharePoint", detalhe: "Copia a minuta corrigida para a sua pasta; só exclui a versão antiga com o seu OK", ok: true },
    { nome: "Pré-análise no Projudi", detalhe: t.documento },
    { nome: "Colar e formatar", detalhe: `${t.colar}; imagens da minuta com largura 600` },
    { nome: "Conferir o texto", detalhe: "Compara o texto e as imagens com o Word e confere a prévia" },
    { nome: "Tipo Movimento", detalhe: t.movimento },
    { nome: "Sua conferência", detalhe: "Para e espera você conferir a tela do Projudi", ok: true },
    { nome: "Salvar e Concluir", detalhe: "Só depois do seu OK; preenche a data na planilha e fecha a aba do processo" },
  ];
}

export function pedidoDaMinuta(tipo: TipoMinuta): string {
  return (
    `Inserção minutas Projudi: autorizo começar a inserção de uma minuta ${POR_TIPO[tipo].pedido}. ` +
    "Mostre as minutas prontas para eu escolher e pare para o meu OK antes de excluir a versão antiga e antes de \"Salvar e Concluir\"."
  );
}
