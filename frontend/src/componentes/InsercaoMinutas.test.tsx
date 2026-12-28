import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { InsercaoMinutas } from "./InsercaoMinutas";

function simularCopia(copiar: (texto: string) => Promise<void>) {
  vi.stubGlobal("navigator", { clipboard: { writeText: copiar } });
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("inserção minutas Projudi", () => {
  it("mostra os passos do tipo escolhido e os dois pontos de OK", () => {
    const buscar = vi.fn();
    vi.stubGlobal("fetch", buscar);
    render(<InsercaoMinutas />);
    expect(screen.getByRole("heading", { name: "Inserção minutas Projudi" })).toBeTruthy();
    expect(screen.getByText(/marcadores XXX/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Despacho" }));
    expect(screen.getByRole("button", { name: "Despacho" }).getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByText(/11010 - Mero expediente/)).toBeTruthy();
    expect(screen.queryByText(/marcadores XXX/)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Monocrática" }));
    expect(screen.getByText(/193 - Julgamento/)).toBeTruthy();
    expect(screen.getAllByText("Precisa do seu OK")).toHaveLength(2);
    expect(buscar).not.toHaveBeenCalled(); // só mostra: nada é pedido ao servidor
  });

  it("copia o pedido do tipo escolhido", async () => {
    const copiar = vi.fn(async (_texto: string) => undefined);
    simularCopia(copiar);
    render(<InsercaoMinutas />);
    fireEvent.click(screen.getByRole("button", { name: "Despacho" }));
    fireEvent.click(screen.getByRole("button", { name: "Copiar pedido para o Claude" }));
    expect(await screen.findByText(/Pedido copiado/)).toBeTruthy();
    expect(copiar.mock.calls[0][0]).toContain("minuta de despacho");
    fireEvent.click(screen.getByRole("button", { name: "Voto" }));
    expect(screen.queryByText(/Pedido copiado/)).toBeNull(); // o copiado já não é o do tipo na tela
  });

  it("avisa quando não consegue copiar", async () => {
    simularCopia(async () => Promise.reject(new Error("negado")));
    render(<InsercaoMinutas />);
    fireEvent.click(screen.getByRole("button", { name: "Copiar pedido para o Claude" }));
    expect(await screen.findByText(/Não foi possível copiar/)).toBeTruthy();
  });
});
