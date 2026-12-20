import { describe, expect, it, vi } from "vitest";
import { ErroPainel, MSG_SEM_SERVIDOR, abrirRotina, comChave, avisarUsuario, obterChave } from "./api";

function json(corpo: unknown, status = 200): Response {
  return new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } });
}

describe("api da rotina", () => {
  it("obterChave lê a chave da sessão", async () => {
    const buscar = vi.fn(async () => json({ chave: "chave-ficticia" }));
    expect(await obterChave(buscar)).toBe("chave-ficticia");
    expect(buscar).toHaveBeenCalledWith("/api/sessao");
  });

  it("obterChave falha com texto seguro se a resposta não tiver chave", async () => {
    await expect(obterChave(async () => json({}))).rejects.toThrow(MSG_SEM_SERVIDOR);
    await expect(obterChave(async () => json({}, 500))).rejects.toThrow(MSG_SEM_SERVIDOR);
  });

  it("abrirRotina manda cabeçalhos com chave e Content-Type e o corpo certo", async () => {
    const buscar = vi.fn(async (_u: string, _i?: RequestInit) =>
      json({ abertas: [{ id: "a", nome: "Etapa fictícia", tela: "secundaria" }, { lixo: 1 }], simulado: true }),
    );
    const r = await abrirRotina("demais", 2, "chave-ficticia", buscar);
    const [url, init] = buscar.mock.calls[0];
    expect(url).toBe("/api/rotina/abrir");
    expect(init?.method).toBe("POST");
    expect(init?.headers).toEqual({ "Content-Type": "application/json", "X-Painel-Chave": "chave-ficticia" });
    expect(JSON.parse(init?.body as string)).toEqual({ grupo: "demais", monitores: 2 });
    expect(r).toEqual({ abertas: [{ id: "a", nome: "Etapa fictícia", tela: "secundaria" }], simulado: true, entrar: false });
  });

  it("abrirRotina sem 'simulado' verdadeiro devolve false", async () => {
    const r = await abrirRotina("login", 1, "t", async () => json({ abertas: [] }));
    expect(r).toEqual({ abertas: [], simulado: false, entrar: false });
  });

  it("abrirRotina só considera ENTRAR apertado com 'entrar' verdadeiro", async () => {
    expect((await abrirRotina("login", 1, "t", async () => json({ abertas: [], entrar: true }))).entrar).toBe(true);
    expect((await abrirRotina("login", 1, "t", async () => json({ abertas: [], entrar: "true" }))).entrar).toBe(false);
  });

  it("mostra a mensagem 'erro' do servidor nos status de erro", async () => {
    for (const status of [400, 403, 409, 500]) {
      await expect(abrirRotina("login", 1, "t", async () => json({ erro: "Erro fictício" }, status))).rejects.toThrow("Erro fictício");
    }
  });

  it("erro sem mensagem ou falha de rede usa o texto padrão, sem URL", async () => {
    await expect(abrirRotina("login", 1, "t", async () => json({}, 500))).rejects.toThrow(MSG_SEM_SERVIDOR);
    const rede = abrirRotina("login", 1, "t", async () => {
      throw new TypeError("Failed to fetch http://127.0.0.1:8780/api/rotina/abrir");
    });
    await expect(rede).rejects.toThrow(MSG_SEM_SERVIDOR);
    await rede.catch((e: Error) => expect(e.message).not.toMatch(/http|127\.0\.0\.1/));
  });

  it("avisarUsuario manda o motivo com os mesmos cabeçalhos", async () => {
    const buscar = vi.fn(async (_u: string, _i?: RequestInit) => json({ ok: true, simulado: false }));
    expect(await avisarUsuario("login-tjpr-tempo", "chave-ficticia", buscar)).toEqual({ simulado: false });
    const [url, init] = buscar.mock.calls[0];
    expect(url).toBe("/api/avisar");
    expect(init?.headers).toEqual({ "Content-Type": "application/json", "X-Painel-Chave": "chave-ficticia" });
    expect(JSON.parse(init?.body as string)).toEqual({ motivo: "login-tjpr-tempo" });
  });

  it("comChave: com 403 busca outra chave e tenta uma única vez", async () => {
    const buscar = vi.fn(async () => json({ chave: "chave-nova" }));
    const estado = { chave: "chave-velha" as string | null };
    const usar = vi.fn(async (c: string) => {
      if (c === "chave-velha") throw new ErroPainel("Recusado", 403);
      return "ok";
    });
    expect(await comChave(estado, usar, buscar)).toBe("ok");
    expect(usar.mock.calls.map((c) => c[0])).toEqual(["chave-velha", "chave-nova"]);
    expect(buscar).toHaveBeenCalledTimes(1);
    expect(estado.chave).toBe("chave-nova");
  });

  it("comChave: se o segundo 403 vier, mostra o erro sem tentar de novo", async () => {
    const buscar = vi.fn(async () => json({ chave: "chave-nova" }));
    const usar = vi.fn(async (_c: string): Promise<string> => {
      throw new ErroPainel("Recusado de novo", 403);
    });
    await expect(comChave({ chave: "x" }, usar, buscar)).rejects.toThrow("Recusado de novo");
    expect(usar).toHaveBeenCalledTimes(2);
  });

  it("comChave: outros erros não renovam a chave", async () => {
    const buscar = vi.fn(async () => json({ chave: "chave-nova" }));
    const usar = vi.fn(async (_c: string): Promise<string> => {
      throw new ErroPainel("Falha", 500);
    });
    await expect(comChave({ chave: "x" }, usar, buscar)).rejects.toThrow("Falha");
    expect(usar).toHaveBeenCalledTimes(1);
    expect(buscar).not.toHaveBeenCalled();
  });
});
