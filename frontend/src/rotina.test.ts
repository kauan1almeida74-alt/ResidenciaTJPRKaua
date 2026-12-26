import { describe, expect, it } from "vitest";
import { ESPERA_LOGIN_S, ID_ETAPA_LOGIN, MAX_AVISOS, PEDIDO_LOGIN_SEM_ENTRAR, concluidas, formatarTempo, NOTA_PROJUDI_ANDAMENTO, NOTA_PROJUDI_CONCLUIDO, TETO_PROJUDI_S, painelInicial, reduzir, type EtapaRotina, type Painel } from "./rotina";

const ETAPAS: EtapaRotina[] = [
  { id: "tjpr-login", nome: "Login fictício", esperaLogin: true, pedidoLogin: "Digite o código" },
  { id: "sharepoint", nome: "Pasta fictícia", esperaLogin: false },
  { id: "projudi", nome: "Sistema fictício", esperaLogin: false },
  { id: "planilha-gabinete", nome: "Planilha fictícia", esperaLogin: false },
  { id: "outra", nome: "Outra fictícia", esperaLogin: false },
];
const H = "08:00";

const T0 = 1_700_000_000_000; // relógio fictício, em ms

/** Faz `n` tiques de 1 s, contados a partir do pedido do login (T0). */
function tiques(p: Painel, n: number): Painel {
  for (let i = 0; i < n; i++) {
    const passados = p.limite === null ? ESPERA_LOGIN_S : ESPERA_LOGIN_S - p.segundos;
    p = reduzir(p, { tipo: "tique", hora: H, agora: T0 + (passados + 1) * 1000 });
  }
  return p;
}

/** Login pedido; por padrão, o painel apertou ENTRAR (falta só o código). */
function esperando(entrar = true): Painel {
  const p = reduzir(painelInicial(ETAPAS), { tipo: "iniciar", hora: H });
  return reduzir(p, { tipo: "loginPedido", hora: H, agora: T0, entrar });
}

function confirmado(): Painel {
  return reduzir(esperando(), { tipo: "loginConfirmado", hora: H });
}

describe("rotina real: redutor", () => {
  it("começa parada com todas as etapas aguardando", () => {
    const p = painelInicial(ETAPAS);
    expect(p.fase).toBe("parada");
    expect(p.estados).toEqual(Array(5).fill("aguardando"));
  });

  it("ao iniciar, a etapa do login fica em andamento até a Intranet abrir", () => {
    const p = reduzir(painelInicial(ETAPAS), { tipo: "iniciar", hora: H });
    expect(p.fase).toBe("rodando");
    expect(p.inicio).toBe(H);
    expect(p.estados[0]).toBe("andamento");
    expect(p.avisos[0].texto).not.toMatch(/simula/i);
  });

  it("loginPedido deixa a etapa esperando o login, com 5 minutos", () => {
    const p = esperando();
    expect(p.estados[0]).toBe("login");
    expect(p.segundos).toBe(ESPERA_LOGIN_S);
    expect(p.notas[0]).toBe("Digite o código · 5:00 restantes");
    expect(p.avisos[0].texto).toContain("Já fiz o login");
    expect(p.avisos[0].texto).not.toMatch(/simula/i);
  });

  it("com ENTRAR apertado, pede só o código de uso único", () => {
    const p = esperando(true);
    expect(p.entrar).toBe(true);
    expect(p.avisos[0].texto).toContain("apertou ENTRAR");
    expect(p.avisos[0].texto).toContain("Digite o código de uso único");
  });

  it("sem ENTRAR apertado, pede o login e o código, também a cada tique", () => {
    const p = esperando(false);
    expect(p.entrar).toBe(false);
    expect(p.notas[0]).toBe(`${PEDIDO_LOGIN_SEM_ENTRAR} · 5:00 restantes`);
    expect(p.avisos[0].texto).toContain("Faça o login e o código de uso único");
    expect(p.avisos[0].texto).not.toContain("ENTRAR");
    expect(tiques(p, 1).notas[0]).toBe(`${PEDIDO_LOGIN_SEM_ENTRAR} · 4:59 restantes`);
    // Sem o campo `entrar` (servidor antigo), vale "não apertou".
    const semCampo = reduzir(reduzir(painelInicial(ETAPAS), { tipo: "iniciar", hora: H }), { tipo: "loginPedido", hora: H, agora: T0 });
    expect(semCampo.entrar).toBe(false);
  });

  it("conta o tempo e, sem o clique, falha com a nota e pede o aviso", () => {
    let p = tiques(esperando(), 1);
    expect(p.notas[0]).toBe("Digite o código · 4:59 restantes");
    p = tiques(p, ESPERA_LOGIN_S - 1);
    expect(p.estados[0]).toBe("falhou");
    expect(p.notas[0]).toBe("Login não feito em 5 min");
    expect(p.fase).toBe("terminada");
    expect(p.tempoEsgotado).toBe(true);
    expect(p.avisos[0].tipo).toBe("erro");
    expect(p.estados.slice(1)).toEqual(Array(4).fill("aguardando"));
  });

  it("loginConfirmado conclui o login e põe as demais em andamento", () => {
    const p = confirmado();
    expect(p.estados).toEqual(["concluida", "andamento", "andamento", "andamento", "andamento"]);
    expect(p.confirmado).toBe(true);
    expect(p.fase).toBe("rodando");
  });

  it("a contagem sai do horário-limite: um tique atrasado desconta o tempo todo", () => {
    const p = esperando();
    expect(p.limite).toBe(T0 + ESPERA_LOGIN_S * 1000);
    const depois = reduzir(p, { tipo: "tique", hora: H, agora: T0 + 90_000 }); // aba oculta: 90 s sem tique
    expect(depois.segundos).toBe(ESPERA_LOGIN_S - 90);
    expect(depois.notas[0]).toBe("Digite o código · 3:30 restantes");
    const fim = reduzir(p, { tipo: "tique", hora: H, agora: T0 + ESPERA_LOGIN_S * 1000 + 40_000 });
    expect(fim.tempoEsgotado).toBe(true);
    expect(fim.limite).toBeNull();
  });

  it("a etapa de login é a de id tjpr-login, mesmo que outra espere login antes", () => {
    const etapas: EtapaRotina[] = [
      { id: "outra-espera", nome: "Antes fictícia", esperaLogin: true },
      { id: ID_ETAPA_LOGIN, nome: "Login fictício", esperaLogin: true },
    ];
    const p = reduzir(painelInicial(etapas), { tipo: "iniciar", hora: H });
    expect(p.atual).toBe(1);
    expect(p.estados).toEqual(["aguardando", "andamento"]);
  });

  it("o cancelamento avisa que janelas já pedidas podem abrir", () => {
    const p = reduzir(esperando(), { tipo: "cancelar", hora: H });
    expect(p.avisos[0].texto).toContain("as janelas já pedidas ao Chrome podem abrir mesmo assim.");
  });

  it("segundo clique em 'Já fiz o login' não muda nada", () => {
    const p = confirmado();
    expect(reduzir(p, { tipo: "loginConfirmado", hora: H })).toBe(p);
  });

  it("depois da confirmação o relógio não falha mais a rotina", () => {
    const p = confirmado();
    expect(tiques(p, ESPERA_LOGIN_S + 5)).toEqual(p);
  });

  it("na janela única a nota diz o grupo e só pede o que falta", () => {
    const abertas = ["sharepoint", "projudi", "planilha-gabinete", "outra"].map((id) => ({ id, nome: "x", tela: "principal" as const }));
    const evento = { tipo: "abertas" as const, hora: H, monitores: 1 as const, abertas, unica: true };
    const p = reduzir(confirmado(), { ...evento, pendencias: { sharepoint: "login" } });
    expect(p.notas.slice(1)).toEqual([
      'Aberta no grupo "Gabinete" · Faça o login nessa aba.',
      'Aberta no grupo "Gabinete" · Filtro não automático desta vez: confira o Projudi.',
      'Aberta no grupo "Gabinete", na aba do mês mais recente',
      'Aberta no grupo "Gabinete"',
    ]);
    expect(reduzir(confirmado(), { ...evento, pendencias: { "planilha-gabinete": "mes" } }).notas[3]).toContain("Escolha a aba do mês");
  });

  it("abertas conclui com a tela e as notas, e marca as não abertas", () => {
    const p = reduzir(confirmado(), {
      tipo: "abertas",
      hora: H,
      monitores: 2,
      abertas: [
        { id: "sharepoint", nome: "x", tela: "principal" },
        { id: "projudi", nome: "x", tela: "secundaria" },
        { id: "planilha-gabinete", nome: "x", tela: "secundaria" },
      ],
    });
    expect(p.estados).toEqual(["concluida", "concluida", "concluida", "concluida", "falhou"]);
    expect(p.notas[1]).toBe("Aberta na tela principal · Faça o login se pedir.");
    expect(p.notas[2]).toBe("Aberta na tela secundária · Filtro não automático desta vez: confira o Projudi.");
    expect(p.notas[3]).toBe("Aberta na tela secundária · Escolha a aba do mês mais recente.");
    expect(p.notas[4]).toBe("Não foi aberta");
    expect(p.fase).toBe("terminada");
    expect(concluidas(p)).toBe(4);
  });

  it("com 1 monitor tudo é aberto na tela principal", () => {
    const p = reduzir(confirmado(), {
      tipo: "abertas",
      hora: H,
      monitores: 1,
      abertas: ETAPAS.slice(1).map((e) => ({ id: e.id, nome: e.nome, tela: "secundaria" as const })),
    });
    expect(p.notas[1]).toBe("Aberta na tela principal · Faça o login se pedir.");
    expect(p.notas[4]).toBe("Aberta na tela principal");
    expect(p.avisos[0].texto).toContain("Rotina concluída");
  });

  it("abertas antes da confirmação é ignorado", () => {
    const p = esperando();
    expect(reduzir(p, { tipo: "abertas", hora: H, monitores: 2, abertas: [] })).toBe(p);
  });

  it("erro ao abrir o login falha a etapa atual com o aviso do servidor", () => {
    let p = reduzir(painelInicial(ETAPAS), { tipo: "iniciar", hora: H });
    p = reduzir(p, { tipo: "falhou", hora: H, mensagem: "Mensagem fictícia do servidor" });
    expect(p.estados[0]).toBe("falhou");
    expect(p.fase).toBe("terminada");
    expect(p.avisos[0]).toMatchObject({ tipo: "erro", texto: "Mensagem fictícia do servidor" });
    expect(p.estados.slice(1)).toEqual(Array(4).fill("aguardando"));
  });

  it("erro ao abrir as demais falha as que estavam abrindo e mantém o login concluído", () => {
    const p = reduzir(confirmado(), { tipo: "falhou", hora: H, mensagem: "Erro fictício" });
    expect(p.estados).toEqual(["concluida", "falhou", "falhou", "falhou", "falhou"]);
    expect(p.notas[1]).toBe("Não foi aberta");
    expect(p.fase).toBe("terminada");
  });

  it("cancelar durante a espera para a rotina e a resposta tardia não abre nada", () => {
    let p = reduzir(esperando(), { tipo: "cancelar", hora: H });
    expect(p.estados[0]).toBe("falhou");
    expect(p.notas[0]).toBe("Cancelada por você");
    expect(p.fase).toBe("terminada");
    const antes = p;
    p = reduzir(p, { tipo: "loginPedido", hora: H, agora: T0 });
    p = reduzir(p, { tipo: "loginConfirmado", hora: H });
    p = reduzir(p, { tipo: "abertas", hora: H, monitores: 2, abertas: [{ id: "sharepoint", nome: "x", tela: "principal" }] });
    expect(p).toBe(antes);
  });

  it("reiniciar depois de terminar volta tudo para o começo", () => {
    let p = reduzir(esperando(), { tipo: "cancelar", hora: H });
    p = reduzir(p, { tipo: "iniciar", hora: "09:00" });
    expect(p.estados).toEqual(["andamento", "aguardando", "aguardando", "aguardando", "aguardando"]);
    expect(p.inicio).toBe("09:00");
    expect(p.confirmado).toBe(false);
    expect(p.tempoEsgotado).toBe(false);
  });

  it("não inicia duas vezes nem sem etapas, e ignora eventos fora de hora", () => {
    const rodando = esperando();
    expect(reduzir(rodando, { tipo: "iniciar", hora: H })).toBe(rodando);
    const parado = painelInicial(ETAPAS);
    expect(reduzir(parado, { tipo: "tique", hora: H, agora: T0 })).toBe(parado);
    expect(reduzir(parado, { tipo: "loginConfirmado", hora: H })).toBe(parado);
    expect(reduzir(parado, { tipo: "cancelar", hora: H })).toBe(parado);
    const vazio = painelInicial([]);
    expect(reduzir(vazio, { tipo: "iniciar", hora: H })).toBe(vazio);
  });

  it("guarda só os avisos mais recentes", () => {
    let p = painelInicial(ETAPAS);
    for (let i = 0; i < MAX_AVISOS + 3; i++) p = reduzir(p, { tipo: "avisar", aviso: "informacao", hora: H, texto: `Aviso ${i}` });
    expect(p.avisos).toHaveLength(MAX_AVISOS);
    expect(p.avisos[0].texto).toBe(`Aviso ${MAX_AVISOS + 2}`);
  });

  it("formata minutos e segundos", () => {
    expect(formatarTempo(300)).toBe("5:00");
    expect(formatarTempo(61)).toBe("1:01");
    expect(formatarTempo(-3)).toBe("0:00");
  });
});

describe("login percebido pelo servidor", () => {
  const pedido = (esperaS?: number) => {
    const p = reduzir(painelInicial(ETAPAS), { tipo: "iniciar", hora: H });
    return reduzir(p, { tipo: "loginPedido", hora: H, agora: T0, entrar: true, detectaLogin: true, esperaS });
  };

  it("pede só o código e apresenta o botão como reserva", () => {
    const p = pedido();
    expect(p.avisos[0].texto).toContain("Só digite o código de uso único");
    expect(p.avisos[0].texto).toContain("só se ele não perceber");
    expect(p.avisos[0].texto).toContain("Se o login não for feito em 5 min");
  });

  it("usa a espera do servidor na contagem e nos textos; inválida vale 300", () => {
    const p = pedido(600);
    expect(p.limite).toBe(T0 + 600_000);
    expect(p.notas[0]).toBe("Digite o código · 10:00 restantes");
    expect(p.avisos[0].texto).toContain("em 10 min, a rotina para");
    const fim = reduzir(p, { tipo: "tique", hora: H, agora: T0 + 600_000 });
    expect(fim.notas[0]).toBe("Login não feito em 10 min");
    expect(fim.tempoEsgotado).toBe(true);
    expect(pedido(0).segundos).toBe(ESPERA_LOGIN_S);
    expect(pedido(2.5).segundos).toBe(ESPERA_LOGIN_S);
  });

  it("loginEsgotado trata como tempo esgotado, só enquanto espera", () => {
    const p = reduzir(pedido(), { tipo: "loginEsgotado", hora: H });
    expect(p.tempoEsgotado).toBe(true);
    expect(p.notas[0]).toBe("Login não feito em 5 min");
    expect(reduzir(p, { tipo: "loginEsgotado", hora: H })).toBe(p);
    const c = confirmado();
    expect(reduzir(c, { tipo: "loginEsgotado", hora: H })).toBe(c);
  });

  it("semDeteccao volta a pedir o clique, uma vez", () => {
    const p = reduzir(pedido(), { tipo: "semDeteccao", hora: H });
    expect(p.detectaLogin).toBe(false);
    expect(p.estados[0]).toBe("login");
    expect(p.avisos[0].texto).toContain('clique em "Já fiz o login"');
    expect(reduzir(p, { tipo: "semDeteccao", hora: H })).toBe(p);
  });
});

describe("Projudi automático", () => {
  const abrir = (ids = ["sharepoint", "projudi", "planilha-gabinete", "outra"]) =>
    reduzir(confirmado(), {
      tipo: "abertas",
      hora: H,
      agora: T0,
      monitores: 2,
      projudiAutomatico: true,
      abertas: ids.map((id) => ({ id, nome: "x", tela: "principal" as const })),
    });

  it("deixa só o Projudi em andamento, mesmo fora das abertas", () => {
    const p = abrir(["sharepoint", "planilha-gabinete", "outra"]);
    expect(p.estados).toEqual(["concluida", "concluida", "andamento", "concluida", "concluida"]);
    expect(p.notas[2]).toBe(NOTA_PROJUDI_ANDAMENTO);
    expect(p.fase).toBe("rodando");
    expect(p.limiteProjudi).toBe(T0 + TETO_PROJUDI_S * 1000);
  });

  it("concluída termina a rotina", () => {
    const p = reduzir(abrir(), { tipo: "projudi", hora: H, resultado: "concluida" });
    expect(p.estados[2]).toBe("concluida");
    expect(p.notas[2]).toBe(NOTA_PROJUDI_CONCLUIDO);
    expect(p.fase).toBe("terminada");
    expect(p.avisos[0].texto).toContain("Rotina concluída");
    expect(reduzir(p, { tipo: "projudi", hora: H, resultado: "falhou" })).toBe(p);
  });

  it("falhou usa a mensagem do servidor na nota e no aviso, e conta as não abertas", () => {
    const p = reduzir(abrir(["projudi"]), { tipo: "projudi", hora: H, resultado: "falhou", mensagem: "Falha fictícia" });
    expect(p.estados[2]).toBe("falhou");
    expect(p.notas[2]).toBe("Falha fictícia");
    expect(p.avisos[1]).toMatchObject({ tipo: "erro", texto: "Sistema fictício: Falha fictícia" });
    expect(p.avisos[0].texto).toContain("3 etapa(s) não foram abertas");
    expect(p.fase).toBe("terminada");
  });

  it("o teto do servidor muda o limite e o texto", () => {
    const p = reduzir(confirmado(), { tipo: "abertas", hora: H, agora: T0, monitores: 1, projudiAutomatico: true, tetoProjudiS: 630, abertas: [] });
    expect(p.limiteProjudi).toBe(T0 + 630_000);
    expect(reduzir(p, { tipo: "tique", hora: H, agora: T0 + 629_000 })).toBe(p);
    expect(reduzir(p, { tipo: "tique", hora: H, agora: T0 + 630_000 }).notas[2]).toBe("Sem resposta do Projudi em 10 min 30 s. Confira no Chrome.");
  });

  it("falha do Projudi fora das abertas não diz que ele não foi aberto", () => {
    const mensagem = "Filtro fictício falhou; o Projudi foi aberto pelo Chrome.";
    const p = reduzir(abrir(["sharepoint", "planilha-gabinete", "outra"]), { tipo: "projudi", hora: H, resultado: "falhou", mensagem });
    expect(p.notas[2]).toBe(mensagem);
    expect(p.avisos[0].texto).toBe(`Sistema fictício: ${mensagem}`);
    expect(p.fase).toBe("terminada");
  });

  it("sem resposta em 8 min vale falha", () => {
    const antes = abrir();
    expect(reduzir(antes, { tipo: "tique", hora: H, agora: T0 + TETO_PROJUDI_S * 1000 - 1 })).toBe(antes);
    const p = reduzir(antes, { tipo: "tique", hora: H, agora: T0 + TETO_PROJUDI_S * 1000 });
    expect(p.notas[2]).toBe("Sem resposta do Projudi em 8 min. Confira no Chrome.");
    expect(p.fase).toBe("terminada");
  });

  it("cancelar avisa que a automação pode continuar e ignora a resposta tardia", () => {
    const p = reduzir(abrir(), { tipo: "cancelar", hora: H });
    expect(p.avisos[0].texto).toContain("a automação já iniciada no Chrome pode continuar");
    expect(p.estados[2]).toBe("falhou");
    expect(p.estados[1]).toBe("concluida");
    expect(reduzir(p, { tipo: "projudi", hora: H, resultado: "concluida" })).toBe(p);
  });
});
