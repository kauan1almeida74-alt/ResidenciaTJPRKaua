import { describe, expect, it } from "vitest";
import { DURACAO_ETAPA_S, ESPERA_LOGIN_S, MAX_AVISOS, concluidas, formatarTempo, painelInicial, reduzir, type EtapaSimulada, type Painel } from "./rotina";

const ETAPAS: EtapaSimulada[] = [
  { nome: "Login fictício", esperaLogin: true, pedidoLogin: "Digite o código" },
  { nome: "Pasta fictícia", esperaLogin: false },
  { nome: "Quadro fictício", esperaLogin: true },
];
const H = "08:00";

function tiques(p: Painel, n: number): Painel {
  for (let i = 0; i < n; i++) p = reduzir(p, { tipo: "tique", hora: H });
  return p;
}

describe("rotina simulada", () => {
  it("começa parada com todas as etapas aguardando", () => {
    const p = painelInicial(ETAPAS);
    expect(p.fase).toBe("parada");
    expect(p.estados).toEqual(["aguardando", "aguardando", "aguardando"]);
  });

  it("ao iniciar, a primeira etapa espera o login e avisa", () => {
    const p = reduzir(painelInicial(ETAPAS), { tipo: "iniciar", hora: H });
    expect(p.fase).toBe("rodando");
    expect(p.inicio).toBe(H);
    expect(p.estados[0]).toBe("login");
    expect(p.notas[0]).toBe("Digite o código · 5:00 restantes");
    expect(p.avisos.map((a) => a.tipo)).toEqual(["atencao", "informacao"]);
  });

  it("conta o tempo do login e falha depois de 5 min", () => {
    let p = reduzir(painelInicial(ETAPAS), { tipo: "iniciar", hora: H });
    p = tiques(p, 1);
    expect(p.notas[0]).toBe("Digite o código · 4:59 restantes");
    p = tiques(p, ESPERA_LOGIN_S - 1);
    expect(p.estados[0]).toBe("falhou");
    expect(p.notas[0]).toBe("Login não feito em 5 min");
    expect(p.fase).toBe("terminada");
    expect(p.avisos[0].tipo).toBe("erro");
    expect(p.estados.slice(1)).toEqual(["aguardando", "aguardando"]);
  });

  it("login feito conclui a etapa e passa para a próxima em andamento", () => {
    let p = reduzir(painelInicial(ETAPAS), { tipo: "iniciar", hora: H });
    p = reduzir(p, { tipo: "loginFeito", hora: H });
    expect(p.estados).toEqual(["concluida", "andamento", "aguardando"]);
    expect(concluidas(p)).toBe(1);
  });

  it("percorre todas as etapas até concluir", () => {
    let p = reduzir(painelInicial(ETAPAS), { tipo: "iniciar", hora: H });
    p = reduzir(p, { tipo: "loginFeito", hora: H });
    p = tiques(p, DURACAO_ETAPA_S);
    expect(p.estados).toEqual(["concluida", "concluida", "login"]);
    expect(p.notas[2]).toBe("Esperando seu login · 5:00 restantes");
    p = reduzir(p, { tipo: "loginFeito", hora: H });
    expect(p.fase).toBe("terminada");
    expect(concluidas(p)).toBe(3);
    expect(p.avisos[0].texto).toContain("Rotina concluída");
  });

  it("cancelar marca a etapa atual como falhou", () => {
    let p = reduzir(painelInicial(ETAPAS), { tipo: "iniciar", hora: H });
    p = reduzir(p, { tipo: "loginFeito", hora: H });
    p = reduzir(p, { tipo: "cancelar", hora: H });
    expect(p.estados).toEqual(["concluida", "falhou", "aguardando"]);
    expect(p.notas[1]).toBe("Cancelada por você");
    expect(p.fase).toBe("terminada");
  });

  it("reiniciar depois de terminar volta tudo para o começo", () => {
    let p = reduzir(painelInicial(ETAPAS), { tipo: "iniciar", hora: H });
    p = reduzir(p, { tipo: "cancelar", hora: H });
    p = reduzir(p, { tipo: "iniciar", hora: "09:00" });
    expect(p.estados).toEqual(["login", "aguardando", "aguardando"]);
    expect(p.inicio).toBe("09:00");
  });

  it("ignora eventos fora de hora e rotina sem etapas", () => {
    const parado = painelInicial(ETAPAS);
    expect(reduzir(parado, { tipo: "tique", hora: H })).toBe(parado);
    expect(reduzir(parado, { tipo: "loginFeito", hora: H })).toBe(parado);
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
