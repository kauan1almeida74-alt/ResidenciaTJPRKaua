import type { Aviso, TipoAviso } from "../tipos";

const ROTULOS: Record<TipoAviso, string> = { erro: "Erro", atencao: "Atenção", informacao: "Informação" };

export function Avisos({ avisos }: { avisos: Aviso[] }) {
  return (
    <div className="avisos">
      <h3>Avisos</h3>
      <ul className="avisos__lista" aria-live="polite">
        {avisos.length === 0 && <li className="vazio">Nenhum aviso por enquanto.</li>}
        {avisos.map((aviso) => (
          <li key={aviso.id} className={`aviso aviso--${aviso.tipo}`}>
            <span className="aviso__tipo">{ROTULOS[aviso.tipo]} · {aviso.hora}</span>
            <p>{aviso.texto}</p>
          </li>
        ))}
      </ul>
    </div>
  );
}
