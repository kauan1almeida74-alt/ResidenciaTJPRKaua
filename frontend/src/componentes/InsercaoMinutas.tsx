import { useState } from "react";
import { passosDaMinuta, pedidoDaMinuta, TIPOS_MINUTA, type TipoMinuta } from "../minutas";

/** Mostra o procedimento e copia o pedido. Não abre nem altera nada: quem executa é o Claude. */
export function InsercaoMinutas() {
  const [tipo, setTipo] = useState<TipoMinuta>("voto");
  const [recado, setRecado] = useState("");
  const pedido = pedidoDaMinuta(tipo);

  const escolher = (novo: TipoMinuta) => {
    setTipo(novo);
    setRecado("");
  };

  const copiar = async () => {
    try {
      await navigator.clipboard.writeText(pedido);
      setRecado("Pedido copiado. Cole no Claude e envie para começar.");
    } catch {
      setRecado("Não foi possível copiar. Selecione o texto do pedido e copie com Ctrl + C.");
    }
  };

  return (
    <section aria-labelledby="titulo-minutas" className="minutas">
      <div className="rotina__titulos">
        <h2 id="titulo-minutas">Inserção minutas Projudi</h2>
        <span className="rotina__resumo">O Claude executa. Aqui você escolhe o tipo, vê os passos e copia o pedido.</span>
      </div>
      <div className="segmentos" role="group" aria-label="Tipo de minuta">
        {TIPOS_MINUTA.map((t) => (
          <button key={t.id} type="button" className="segmento" aria-pressed={tipo === t.id} onClick={() => escolher(t.id)}>
            {t.nome}
          </button>
        ))}
      </div>
      <ol className="minutas__passos">
        {passosDaMinuta(tipo).map((passo, i) => (
          <li key={passo.nome} className="minutas__passo">
            <span className="minutas__num" aria-hidden="true">{i + 1}</span>
            <div className="minutas__corpo">
              <span className="passo__nome">{passo.nome}</span>
              <span className="passo__detalhe">{passo.detalhe}</span>
              {passo.ok && <span className="minutas__ok">Precisa do seu OK</span>}
            </div>
          </li>
        ))}
      </ol>
      <div className="minutas__pedido">
        <p id="pedido-minuta">{pedido}</p>
        <button type="button" className="botao botao--principal" onClick={copiar} aria-describedby="pedido-minuta">
          Copiar pedido para o Claude
        </button>
        <p className="minutas__recado" role="status">{recado}</p>
      </div>
    </section>
  );
}
