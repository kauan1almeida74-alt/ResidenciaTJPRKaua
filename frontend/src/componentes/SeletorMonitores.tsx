interface Props {
  monitores: 1 | 2;
  aoMudar: (monitores: 1 | 2) => void;
}

export function SeletorMonitores({ monitores, aoMudar }: Props) {
  return (
    <div className="faixa-monitores">
      <div className="largura faixa-monitores__linha">
        <span id="rotulo-monitores" className="faixa-monitores__rotulo">Monitores:</span>
        <div role="group" aria-labelledby="rotulo-monitores" className="segmentos">
          <button type="button" className="segmento" aria-pressed={monitores === 1} onClick={() => aoMudar(1)}>
            1 monitor (tudo na principal)
          </button>
          <button type="button" className="segmento" aria-pressed={monitores === 2} onClick={() => aoMudar(2)}>
            2 monitores
          </button>
        </div>
        <span className="faixa-monitores__resumo">
          {monitores === 1 ? "Tudo abre na tela principal." : "Cada atalho e etapa indica a tela em que abre."}
        </span>
      </div>
    </div>
  );
}
