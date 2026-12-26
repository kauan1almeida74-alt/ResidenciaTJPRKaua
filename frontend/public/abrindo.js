// Aba de espera da janela da rotina: some quando a Intranet abre ou a conexão falha.
(function () {
  function conferir() {
    fetch("/api/rotina/estado", { cache: "no-store" })
      .then(function (r) { return r.json(); })
      .then(function (e) { return e.abertura === "conectando"; })
      .catch(function () { return false; })
      .then(function (esperando) {
        if (esperando) return setTimeout(conferir, 1000);
        window.close();
        document.getElementById("texto").textContent = "Pronto. Pode fechar esta aba.";
      });
  }
  setTimeout(conferir, 1000);
})();
