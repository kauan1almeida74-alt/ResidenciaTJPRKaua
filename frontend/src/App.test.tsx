import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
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

function simularServidor(etapas: unknown = ETAPAS_FICTICIAS) {
  const buscar = vi.fn(async (url: string) => {
    if (url === "/api/saude") return respostaJson({ ok: true });
    if (url === "/api/etapas") return respostaJson(etapas);
    return respostaJson({}, 404);
  });
  vi.stubGlobal("fetch", buscar);
  return buscar;
}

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
    expect(screen.getAllByText("Espaço reservado para uma nova automação")).toHaveLength(3);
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

  it("rotina simulada: login, andamento e cancelamento", async () => {
    simularServidor();
    const { container } = render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: "Iniciar rotina" }));

    const estados = () => [...container.querySelectorAll(".passo")].map((p) => p.getAttribute("data-estado"));
    expect(estados()).toEqual(["login", "aguardando"]);
    expect(screen.getByText(/Digite o código de uso único · 5:00 restantes/)).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Já fiz o login (simulação)" }));
    expect(estados()).toEqual(["concluida", "andamento"]);
    expect(screen.getByText(/1 de 2 concluídas/)).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Cancelar rotina" }));
    expect(estados()).toEqual(["concluida", "falhou"]);
    expect(screen.getByText("Cancelada por você")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Iniciar rotina" })).toBeTruthy();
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
