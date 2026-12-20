export function FuturasAutomacoes() {
  return (
    <section aria-labelledby="titulo-futuras" className="futuras">
      <h2 id="titulo-futuras">Futuras automações</h2>
      <div className="futuras__grade">
        {[1, 2, 3].map((n) => (
          <div key={n} className="futuras__vaga">Espaço reservado para uma nova automação</div>
        ))}
      </div>
    </section>
  );
}
