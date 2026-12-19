export type Saude = "verificando" | "ok" | "fora";

const TEXTO_SAUDE: Record<Saude, string> = {
  verificando: "Verificando o servidor…",
  ok: "Servidor local: 127.0.0.1",
  fora: "Servidor local fora do ar",
};

export function Cabecalho({ titulo, saude }: { titulo: string; saude: Saude }) {
  return (
    <header className="cabecalho">
      <div className="largura cabecalho__linha">
        <div className="cabecalho__marca">
          <span className="cabecalho__selo" aria-hidden="true">GAB</span>
          <div className="cabecalho__textos">
            <h1>{titulo}</h1>
            <span className="cabecalho__sub">Painel local da rotina de trabalho</span>
          </div>
        </div>
        <span className="saude" role="status">
          <span className={`saude__ponto saude__ponto--${saude}`} aria-hidden="true" />
          {TEXTO_SAUDE[saude]}
        </span>
      </div>
    </header>
  );
}
