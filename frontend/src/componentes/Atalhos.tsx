import { nomeTela, telaEfetiva } from "../telas";
import type { Item } from "../tipos";

interface Props {
  atalhos: Item[];
  monitores: 1 | 2;
  aoAbrir: (atalho: Item) => void;
}

export function Atalhos({ atalhos, monitores, aoAbrir }: Props) {
  return (
    <section aria-labelledby="titulo-atalhos" className="atalhos">
      <h2 id="titulo-atalhos">Acesso rápido</h2>
      {atalhos.length === 0 ? (
        <p className="vazio">Nenhum atalho configurado em config/acessos.local.json.</p>
      ) : (
        <ul className="atalhos__grade">
          {atalhos.map((atalho, i) => (
            <li key={atalho.id}>
              <button type="button" className="atalho" onClick={() => aoAbrir(atalho)}>
                <span className="atalho__topo">
                  <span className="atalho__nome">{atalho.nome}</span>
                  <span className="atalho__num" aria-hidden="true">{String(i + 1).padStart(2, "0")}</span>
                </span>
                <span className={`etiqueta-tela etiqueta-tela--${telaEfetiva(atalho.tela, monitores)}`}>
                  {nomeTela(atalho.tela, monitores)}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
