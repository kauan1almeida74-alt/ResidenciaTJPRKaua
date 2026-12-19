// Painel local do gabinete. Só escuta em 127.0.0.1 e não usa dependências externas.
"use strict";

const http = require("node:http");
const fs = require("node:fs");
const path = require("node:path");

const HOST = "127.0.0.1";
const PORT = Number(process.env.PORTA_PAINEL) || 8780;
const PUBLICO = path.join(__dirname, "public");
const CONFIG_LOCAL = path.join(__dirname, "..", "config", "acessos.local.json");
const TIPOS = { ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon" };

// Só aceita pedidos endereçados ao próprio computador (evita DNS rebinding).
function hostPermitido(host) {
  return host === `${HOST}:${PORT}` || host === `localhost:${PORT}`;
}

// Etapas da rotina sem dado sensível: nunca devolve usuário, e-mail nem links.
function etapasPublicas() {
  try {
    const config = JSON.parse(fs.readFileSync(CONFIG_LOCAL, "utf8"));
    return {
      monitores: config.monitores || 1,
      etapas: (config.etapas || []).map(({ id, nome, tela }) => ({ id, nome, tela })),
    };
  } catch {
    return { monitores: 1, etapas: [], aviso: "config/acessos.local.json não encontrado" };
  }
}

function caminhoSeguro(urlPath) {
  const relativo = decodeURIComponent(urlPath.split("?")[0]).replace(/^\/+/, "") || "index.html";
  const absoluto = path.resolve(PUBLICO, relativo);
  return absoluto.startsWith(PUBLICO + path.sep) ? absoluto : null;
}

function responder(res, status, tipo, corpo) {
  res.writeHead(status, {
    "Content-Type": tipo,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'",
    "Cache-Control": "no-store",
  });
  res.end(corpo);
}

function criarServidor() {
  return http.createServer((req, res) => {
    if (!hostPermitido(req.headers.host)) return responder(res, 403, "text/plain; charset=utf-8", "Acesso só pelo próprio computador.");
    if (req.method !== "GET") return responder(res, 405, "text/plain; charset=utf-8", "Método não permitido.");
    if (req.url === "/api/saude") return responder(res, 200, "application/json", JSON.stringify({ ok: true }));
    if (req.url === "/api/etapas") return responder(res, 200, "application/json; charset=utf-8", JSON.stringify(etapasPublicas()));
    let arquivo;
    try { arquivo = caminhoSeguro(req.url); } catch { arquivo = null; }
    if (!arquivo) return responder(res, 400, "text/plain; charset=utf-8", "Caminho inválido.");
    fs.readFile(arquivo, (erro, conteudo) => {
      if (erro) return responder(res, 404, "text/plain; charset=utf-8", "Não encontrado.");
      responder(res, 200, TIPOS[path.extname(arquivo)] || "application/octet-stream", conteudo);
    });
  });
}

if (require.main === module) {
  criarServidor().listen(PORT, HOST, () => console.log(`Painel do gabinete: http://${HOST}:${PORT}`));
}

module.exports = { criarServidor, etapasPublicas, hostPermitido, PORT, HOST };
