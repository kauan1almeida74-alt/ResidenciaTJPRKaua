"use strict";
const test = require("node:test");
const assert = require("node:assert");
const { criarServidor, etapasPublicas, hostPermitido, PORT } = require("./server");

test("aceita só host local", () => {
  assert.ok(hostPermitido(`127.0.0.1:${PORT}`));
  assert.ok(hostPermitido(`localhost:${PORT}`));
  assert.ok(!hostPermitido(`exemplo.com:${PORT}`));
  assert.ok(!hostPermitido(undefined));
});

test("etapas públicas não expõem usuário, e-mail nem links", () => {
  const texto = JSON.stringify(etapasPublicas());
  assert.doesNotMatch(texto, /https?:\/\//);
  assert.doesNotMatch(texto, /@/);
  assert.doesNotMatch(texto, /[0-9]{11}/);
});

test("bloqueia caminho fora da pasta pública e host estranho", async () => {
  const servidor = criarServidor().listen(0, "127.0.0.1");
  await new Promise((ok) => servidor.once("listening", ok));
  const porta = servidor.address().port;
  const pedir = (caminho, host) => new Promise((ok) => {
    require("node:http").get({ host: "127.0.0.1", port: porta, path: caminho, headers: { Host: host } }, (res) => { res.resume(); ok(res.statusCode); });
  });
  assert.strictEqual(await pedir("/api/saude", "malicioso.com"), 403);
  assert.strictEqual(await pedir("/..%2f..%2fconfig%2facessos.local.json", `127.0.0.1:${PORT}`), 400);
  servidor.close();
});
