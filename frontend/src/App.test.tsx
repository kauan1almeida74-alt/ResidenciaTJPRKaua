import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";

// Só dados fictícios: nenhum nome, link ou usuário real.
const ETAPAS_FICTICIAS = {
  monitores: 2,
  etapas: [
    { id: "tjpr-login", nome: "Login fictício", tela: "principal" },
    { id: "pasta-teste", nome: "Pasta fictícia", tela: "secundaria" },
  ],
  atalhos: [
    { id: "a1", nome: "Atalho fictício um", tela: "principal" },
    { id: "a2", nome: "Atalho fictício dois", tela: "secundaria" },
  ],
};

function respostaJson(corpo: unknown, status = 200): Response {
  return new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } });
}

interface Opcoes {
  abrir?: (corpo: { grupo: string; monitores: number }) => Response;
}

function simularServidor(etapas: unknown = ETAPAS_FICTICIAS, opcoes: Opcoes = {}) {
  const abrirPadrao = (corpo: { grupo: string }) =>
    respostaJson({
      abertas: corpo.grupo === "login" ? [ETAPAS_FICTICIAS.etapas[0]] : [ETAPAS_FICTICIAS.etapas[1]],
      simulado: false,
    });
  const buscar = vi.fn(async (url: string, init?: RequestInit) => {
    if (url === "/api/saude") return respostaJson({ ok: true });
    if (url === "/api/etapas") return respostaJson(etapas);
    if (url === "/api/sessao") return respostaJson({ chave: "chave-ficticia" });
    if (url === "/api/rotina/abrir") return (opcoes.abrir ?? abrirPadrao)(JSON.parse(init?.body as string));
    if (url === "/api/avisar") return respostaJson({ ok: true, simulado: false });
    return respostaJson({}, 404);
  });
  vi.stubGlobal("fetch", buscar);
  return buscar;
}

function chamadas(buscar: ReturnType<typeof simularServidor>, rota: string) {
  return buscar.mock.calls.filter((c) => c[0] === rota);
}

const estadosDe = (c: HTMLElement) => [...c.querySelectorAll(".passo")].map((p) => p.getAttribute("data-estado"));

beforeEach(() => window.localStorage.clear());
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("painel", () => {
  it("mostra cabeçalho, atalhos numerados, rotina e futuras automações", async () => {
    simularServidor();
    render(<App />);
    expect(await screen.findByText("Atalho fictício um")).toBeTruthy();
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Gabinete · Residência TJPR");
    expect(screen.getByText("01")).toBeTruthy();
    expect(screen.getByText("02")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Rotina de abertura" })).toBeTruthy();
    expect(screen.getByText("1. Login fictício")).toBeTruthy();
    expect(screen.getAllByText("Espaço reservado para uma nova automação")).toHaveLength(2);
    expect(screen.getByRole("heading", { name: "Inserção minutas Projudi" })).toBeTruthy();
    await waitFor(() => expect(screen.getByText("Servidor local: 127.0.0.1")).toBeTruthy());
  });

  it("usa o título da configuração local quando existe", async () => {
    simularServidor({ ...ETAPAS_FICTICIAS, titulo: "Gabinete Fictício" });
    render(<App />);
    await waitFor(() => expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Gabinete Fictício"));
  });

  it("com 1 monitor tudo vai para a tela principal", async () => {
    simularServidor();
    render(<App />);
    await screen.findByText("Atalho fictício dois");
    expect(screen.getAllByText("Tela secundária").length).toBeGreaterThan(0);
    const umMonitor = screen.getByRole("button", { name: "1 monitor (tudo na principal)" });
    fireEvent.click(umMonitor);
    expect(umMonitor.getAttribute("aria-pressed")).toBe("true");
    expect(screen.queryAllByText("Tela secundária")).toHaveLength(0);
    expect(window.localStorage.getItem("painel.monitores")).toBe("1");
  });

  it("começa com o número de monitores da configuração", async () => {
    simularServidor({ ...ETAPAS_FICTICIAS, monitores: 1 });
    render(<App />);
    await screen.findByText("Atalho fictício um");
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "1 monitor (tudo na principal)" }).getAttribute("aria-pressed")).toBe("true"),
    );
  });

  it("rotina real: abre o login, espera o clique e abre as demais uma única vez", async () => {
    const buscar = simularServidor();
    const { container } = render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: "Iniciar rotina" }));

    await waitFor(() => expect(estadosDe(container)).toEqual(["login", "aguardando"]));
    expect((screen.getByRole("button", { name: "Iniciar rotina" }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText(/A Intranet abriu no Chrome\. Faça o login/)).toBeTruthy();
    expect(screen.queryByText(/simulação/i)).toBeNull();
    const [, init] = chamadas(buscar, "/api/rotina/abrir")[0];
    expect(JSON.parse(init?.body as string)).toEqual({ grupo: "login", monitores: 2 });
    expect((init?.headers as Record<string, string>)["X-Painel-Chave"]).toBe("chave-ficticia");

    const botao = screen.getByRole("button", { name: "Já fiz o login" });
    fireEvent.click(botao);
    fireEvent.click(botao);
    await waitFor(() => expect(estadosDe(container)).toEqual(["concluida", "concluida"]));
    expect(screen.getByText("Aberta na tela secundária")).toBeTruthy();
    expect(chamadas(buscar, "/api/rotina/abrir")).toHaveLength(2);
    expect(screen.getByText(/2 de 2 concluídas/)).toBeTruthy();
    expect((screen.getByRole("button", { name: "Iniciar rotina" }) as HTMLButtonElement).disabled).toBe(false);
  });

  it("quando o servidor apertou ENTRAR, a tela pede só o código de uso único", async () => {
    simularServidor(ETAPAS_FICTICIAS, {
      abrir: (corpo) => respostaJson({ abertas: corpo.grupo === "login" ? [ETAPAS_FICTICIAS.etapas[0]] : [], simulado: false, entrar: true }),
    });
    const { container } = render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: "Iniciar rotina" }));
    await waitFor(() => expect(estadosDe(container)).toEqual(["login", "aguardando"]));
    expect(screen.getByText(/^A Intranet abriu no Chrome e o painel apertou ENTRAR com a senha salva\. Digite o código de uso único/)).toBeTruthy();
    expect(screen.queryByText(/Faça o login e o código/)).toBeNull();
  });

  it("mostra o aviso de modo de teste e a mensagem de erro do servidor", async () => {
    simularServidor(ETAPAS_FICTICIAS, { abrir: () => respostaJson({ erro: "Chrome fictício indisponível" }, 409) });
    const { container } = render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: "Iniciar rotina" }));
    expect(await screen.findByText("Chrome fictício indisponível")).toBeTruthy();
    expect(estadosDe(container)).toEqual(["falhou", "aguardando"]);

    cleanup();
    simularServidor(ETAPAS_FICTICIAS, { abrir: () => respostaJson({ abertas: [], simulado: true }) });
    render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: "Iniciar rotina" }));
    expect(await screen.findByText("Modo de teste: nada foi aberto no Chrome.")).toBeTruthy();
  });

  it("erro de rede mostra o texto padrão, sem endereço", async () => {
    const buscar = simularServidor();
    buscar.mockImplementation(async (url: string) => {
      if (url === "/api/etapas") return respostaJson(ETAPAS_FICTICIAS);
      if (url === "/api/saude") return respostaJson({ ok: true });
      throw new TypeError("Failed to fetch");
    });
    render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: "Iniciar rotina" }));
    expect(await screen.findByText("Não foi possível falar com o servidor do painel")).toBeTruthy();
  });

  it("cancelar a espera não abre as demais", async () => {
    const buscar = simularServidor();
    const { container } = render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: "Iniciar rotina" }));
    await screen.findByRole("button", { name: "Já fiz o login" });
    fireEvent.click(screen.getByRole("button", { name: "Cancelar rotina" }));
    expect(estadosDe(container)).toEqual(["falhou", "aguardando"]);
    expect(screen.getByText("Cancelada por você")).toBeTruthy();
    expect(chamadas(buscar, "/api/rotina/abrir")).toHaveLength(1);
  });

  it("depois de 5 min sem o clique, falha e chama o aviso do Windows", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const buscar = simularServidor();
      const { container } = render(<App />);
      fireEvent.click(await screen.findByRole("button", { name: "Iniciar rotina" }));
      await screen.findByRole("button", { name: "Já fiz o login" });
      await act(async () => {
        await vi.advanceTimersByTimeAsync(5 * 60 * 1000 + 1000);
      });
      expect(estadosDe(container)).toEqual(["falhou", "aguardando"]);
      expect(screen.getByText("Login não feito em 5 min")).toBeTruthy();
      expect(chamadas(buscar, "/api/avisar")).toHaveLength(1);
      expect(JSON.parse(chamadas(buscar, "/api/avisar")[0][1]?.body as string)).toEqual({ motivo: "login-tjpr-tempo" });
      expect(chamadas(buscar, "/api/rotina/abrir")).toHaveLength(1);
    } finally {
      vi.useRealTimers();
    }
  });

  it("resposta atrasada de uma execução antiga não mexe na nova", async () => {
    let soltar: (r: Response) => void = () => undefined;
    let n = 0;
    simularServidor(ETAPAS_FICTICIAS, {
      abrir: () => {
        n++;
        if (n === 1) return new Promise<Response>((r) => (soltar = r)) as unknown as Response;
        return respostaJson({ abertas: [ETAPAS_FICTICIAS.etapas[0]], simulado: false });
      },
    });
    const { container } = render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: "Iniciar rotina" }));
    fireEvent.click(await screen.findByRole("button", { name: "Cancelar rotina" }));
    expect(screen.getByText(/podem abrir mesmo assim/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Iniciar rotina" }));
    await waitFor(() => expect(estadosDe(container)).toEqual(["login", "aguardando"]));
    await act(async () => {
      soltar(respostaJson({ erro: "Resposta velha fictícia" }, 409));
      await Promise.resolve();
    });
    expect(screen.queryByText("Resposta velha fictícia")).toBeNull();
    expect(estadosDe(container)).toEqual(["login", "aguardando"]);
  });

  it("falha do aviso do Windows mostra aviso de erro próprio", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const buscar = simularServidor();
      buscar.mockImplementation(async (url: string, init?: RequestInit) => {
        if (url === "/api/avisar") return respostaJson({ erro: "Falha fictícia" }, 500);
        if (url === "/api/saude") return respostaJson({ ok: true });
        if (url === "/api/etapas") return respostaJson(ETAPAS_FICTICIAS);
        if (url === "/api/sessao") return respostaJson({ chave: "chave-ficticia" });
        return respostaJson({ abertas: [ETAPAS_FICTICIAS.etapas[0]], simulado: false, corpo: init?.body });
      });
      render(<App />);
      fireEvent.click(await screen.findByRole("button", { name: "Iniciar rotina" }));
      await screen.findByRole("button", { name: "Já fiz o login" });
      await act(async () => {
        await vi.advanceTimersByTimeAsync(5 * 60 * 1000 + 1000);
      });
      expect(screen.getByText("Não foi possível mostrar o aviso do Windows.")).toBeTruthy();
    } finally {
      vi.useRealTimers();
    }
  });

  it("chave velha (403): busca outra e tenta uma única vez", async () => {
    let sessoes = 0;
    const buscar = simularServidor();
    buscar.mockImplementation(async (url: string, init?: RequestInit) => {
      if (url === "/api/saude") return respostaJson({ ok: true });
      if (url === "/api/etapas") return respostaJson(ETAPAS_FICTICIAS);
      if (url === "/api/sessao") return respostaJson({ chave: ++sessoes === 1 ? "chave-velha" : "chave-nova" });
      const chave = (init?.headers as Record<string, string>)["X-Painel-Chave"];
      if (chave === "chave-velha") return respostaJson({ erro: "Chave recusada" }, 403);
      return respostaJson({ abertas: [ETAPAS_FICTICIAS.etapas[0]], simulado: false });
    });
    const { container } = render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: "Iniciar rotina" }));
    await waitFor(() => expect(estadosDe(container)).toEqual(["login", "aguardando"]));
    expect(chamadas(buscar, "/api/rotina/abrir")).toHaveLength(2);
    expect(sessoes).toBe(2);
  });

  it("começa com os monitores de /api/etapas, sem passar por 2", async () => {
    simularServidor({ ...ETAPAS_FICTICIAS, monitores: 1 });
    render(<App />);
    expect(screen.getByRole("button", { name: "1 monitor (tudo na principal)" }).getAttribute("aria-pressed")).toBe("true");
    await screen.findByText("Atalho fictício um");
    expect(screen.getByRole("button", { name: "1 monitor (tudo na principal)" }).getAttribute("aria-pressed")).toBe("true");
  });

  it("clicar num atalho só gera um aviso, sem abrir site", async () => {
    simularServidor();
    const abrir = vi.spyOn(window, "open");
    render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: /Atalho fictício um/ }));
    const avisos = screen.getByRole("heading", { name: "Avisos" }).parentElement!;
    expect(within(avisos).getByText(/Atalho fictício um: a abertura pelo painel ainda não foi feita/)).toBeTruthy();
    expect(abrir).not.toHaveBeenCalled();
  });

  it("sem configuração local mostra o aviso e desliga o botão da rotina", async () => {
    simularServidor({ monitores: 1, etapas: [], atalhos: [], aviso: "config/acessos.local.json não encontrado ou inválido" });
    render(<App />);
    expect(await screen.findByText(/não encontrado ou inválido/)).toBeTruthy();
    expect((screen.getByRole("button", { name: "Iniciar rotina" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("avisa quando o servidor não responde", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => respostaJson({}, 500)));
    render(<App />);
    expect(await screen.findByText(/Não foi possível ler as etapas/)).toBeTruthy();
    await waitFor(() => expect(screen.getByText("Servidor local fora do ar")).toBeTruthy());
  });
});

describe("login percebido e Projudi automático", () => {
  const ETAPAS = {
    monitores: 1,
    etapas: [
      { id: "tjpr-login", nome: "Login fictício", tela: "principal" },
      { id: "projudi", nome: "Sistema fictício", tela: "principal" },
    ],
    atalhos: [],
  };
  type Estado = { login?: string; projudi?: string; projudi_mensagem?: string };

  /** Servidor fictício: `estado` é lido a cada consulta de /api/rotina/estado. */
  function servidor(estado: () => Estado | Promise<Estado>, projudiAutomatico = false) {
    const buscar = simularServidor(ETAPAS);
    buscar.mockImplementation(async (url: string, init?: RequestInit) => {
      if (url === "/api/saude") return respostaJson({ ok: true });
      if (url === "/api/etapas") return respostaJson(ETAPAS);
      if (url === "/api/sessao") return respostaJson({ chave: "chave-ficticia" });
      if (url === "/api/rotina/estado") return respostaJson(await estado());
      if (url === "/api/avisar") return respostaJson({ ok: true });
      const { grupo } = JSON.parse(init?.body as string);
      return grupo === "login"
        ? respostaJson({ abertas: [ETAPAS.etapas[0]], entrar: true, detecta_login: true, espera_s: 120 })
        : respostaJson({ abertas: [ETAPAS.etapas[1]], projudi_automatico: projudiAutomatico });
    });
    return buscar;
  }

  const passar = (ms: number) =>
    act(async () => {
      await vi.advanceTimersByTimeAsync(ms);
    });

  async function iniciar() {
    const { container } = render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: "Iniciar rotina" }));
    await screen.findByRole("button", { name: "Já fiz o login" });
    return container;
  }

  beforeEach(() => vi.useFakeTimers({ shouldAdvanceTime: true }));
  afterEach(() => vi.useRealTimers());

  it("segue sozinho quando o login é percebido, abrindo as demais uma vez", async () => {
    let n = 0;
    const buscar = servidor(() => {
      if (++n === 1) throw new TypeError("Failed to fetch");
      return { login: n === 2 ? "esperando" : "feito" };
    });
    const container = await iniciar();
    expect(screen.getByText("Código de uso único · espera de até 2 min")).toBeTruthy();
    await passar(7000);
    expect(estadosDe(container)).toEqual(["concluida", "concluida"]);
    expect(chamadas(buscar, "/api/rotina/abrir")).toHaveLength(2);
    expect(chamadas(buscar, "/api/rotina/estado")).toHaveLength(3);
  });

  it("não sobrepõe consultas e ignora o 'feito' atrasado depois do clique", async () => {
    let soltar: (e: Estado) => void = () => undefined;
    const buscar = servidor(() => new Promise<Estado>((r) => (soltar = r)));
    const container = await iniciar();
    await passar(8000);
    expect(chamadas(buscar, "/api/rotina/estado")).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: "Já fiz o login" }));
    await act(async () => soltar({ login: "feito" }));
    await passar(4000);
    expect(estadosDe(container)).toEqual(["concluida", "concluida"]);
    expect(chamadas(buscar, "/api/rotina/abrir")).toHaveLength(2);
  });

  it("'tempo' para a rotina e avisa o Windows uma vez", async () => {
    const buscar = servidor(() => ({ login: "tempo" }));
    const container = await iniciar();
    await passar(6000);
    expect(estadosDe(container)).toEqual(["falhou", "aguardando"]);
    expect(screen.getByText("Login não feito em 2 min")).toBeTruthy();
    expect(chamadas(buscar, "/api/avisar")).toHaveLength(1);
    expect(chamadas(buscar, "/api/rotina/estado")).toHaveLength(1);
  });

  it("'indisponivel' para de consultar e pede o clique", async () => {
    const buscar = servidor(() => ({ login: "indisponivel" }));
    await iniciar();
    await passar(8000);
    expect(chamadas(buscar, "/api/rotina/estado")).toHaveLength(1);
    expect(screen.getByText(/depois clique em "Já fiz o login"/, { selector: "#pedido-login" })).toBeTruthy();
    expect(screen.getByText(/o painel não consegue perceber o login/)).toBeTruthy();
  });

  it("acompanha o Projudi até concluir", async () => {
    let projudi = "andamento";
    const buscar = servidor(() => ({ login: "feito", projudi }), true);
    const container = await iniciar();
    await passar(5000);
    expect(estadosDe(container)).toEqual(["concluida", "andamento"]);
    projudi = "concluida";
    await passar(3000);
    expect(estadosDe(container)).toEqual(["concluida", "concluida"]);
    expect(screen.getByText("Filtrado pelo localizador e ordenado por Recebimento.")).toBeTruthy();
    const total = chamadas(buscar, "/api/rotina/estado").length;
    await passar(6000);
    expect(chamadas(buscar, "/api/rotina/estado")).toHaveLength(total);
  });

  it("cancelar durante o Projudi para as consultas", async () => {
    const buscar = servidor(() => ({ login: "feito", projudi: "andamento" }), true);
    await iniciar();
    await passar(5000);
    fireEvent.click(screen.getByRole("button", { name: "Cancelar rotina" }));
    const total = chamadas(buscar, "/api/rotina/estado").length;
    await passar(6000);
    expect(chamadas(buscar, "/api/rotina/estado")).toHaveLength(total);
    expect(screen.getByText(/a automação já iniciada no Chrome pode continuar/)).toBeTruthy();
  });
});
