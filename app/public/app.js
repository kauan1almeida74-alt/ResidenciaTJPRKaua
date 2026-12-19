"use strict";
fetch("/api/etapas").then((r) => r.json()).then(({ etapas, monitores, aviso }) => {
  const lista = document.getElementById("etapas");
  lista.textContent = "";
  if (aviso) { const li = document.createElement("li"); li.textContent = aviso; lista.append(li); return; }
  for (const etapa of etapas) {
    const li = document.createElement("li");
    li.textContent = etapa.nome;
    const tela = document.createElement("span");
    tela.textContent = monitores < 2 ? "tela principal" : `tela ${etapa.tela === "secundaria" ? "secundária" : "principal"}`;
    li.append(tela);
    lista.append(li);
  }
});
