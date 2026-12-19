import { descricao } from "../descricoes";
import { concluidas, ESPERA_LOGIN_S, type Painel } from "../rotina";
import { nomeTela } from "../telas";
import type { EstadoEtapa, Item } from "../tipos";
import { Avisos } from "./Avisos";

const ESTADOS: Record<EstadoEtapa, { rotulo: string; simbolo: string }> = {
  aguardando: { rotulo: "Aguardando", simbolo: "" },
  andamento: { rotulo: "Em andamento", simbolo: "…" },
  login: { rotulo: "Esperando seu login", simbolo: "!" },
  concluida: { rotulo: "Concluída", simbolo: "✓" },
  falhou: { rotulo: "Falhou", simbolo: "✕" },
};

interface Props {
  etapas: Item[];
  painel: Painel;
  monitores: 1 | 2;
  aoIniciar: () => void;
  aoCancelar: () => void;
  aoLoginFeito: () => void;
}

export function Rotina({ etapas, painel, monitores, aoIniciar, aoCancelar, aoLoginFeito }: Props) {
  const rodando = painel.fase === "rodando";
  const quando = painel.inicio ? `iniciada às ${painel.inicio}` : "não iniciada";
  return (
    <section aria-labelledby="titulo-rotina" className="rotina">
      <div className="rotina__topo">
        <div className="rotina__titulos">
          <h2 id="titulo-rotina">Rotina de abertura</h2>
          <span className="rotina__resumo" aria-live="polite">
            {concluidas(painel)} de {etapas.length} concluídas · {quando}
          </span>
        </div>
        <div className="rotina__botoes">
          <button type="button" className="botao botao--principal" onClick={aoIniciar} disabled={rodando || etapas.length === 0}>
            Iniciar rotina
          </button>
          {rodando && <button type="button" className="botao botao--perigo" onClick={aoCancelar}>Cancelar rotina</button>}
        </div>
      </div>

      {etapas.length === 0 ? (
        <p className="vazio">Nenhuma etapa configurada em config/acessos.local.json.</p>
      ) : (
        <ol className="linha-tempo">
          {etapas.map((etapa, i) => {
            const estado = painel.estados[i] ?? "aguardando";
            const { rotulo, simbolo } = ESTADOS[estado];
            const detalhe = descricao(etapa.id).detalhe;
            const nota = painel.notas[i];
            const minutos = Math.ceil(Math.min(painel.segundos, ESPERA_LOGIN_S) / 60);
            return (
              <li key={etapa.id} className={`passo passo--${estado}`} data-estado={estado}>
                <div className="passo__trilho">
                  <span className="passo__marca" aria-hidden="true">{simbolo || i + 1}</span>
                  <span className="passo__linha" aria-hidden="true" />
                </div>
                <div className="passo__corpo">
                  <span className="passo__nome">{i + 1}. {etapa.nome}</span>
                  {detalhe && <span className="passo__detalhe">{detalhe}</span>}
                  <span className="passo__info">
                    <span className="passo__estado">{rotulo}</span>
                    <span aria-hidden="true">·</span>
                    <span>{nomeTela(etapa.tela, monitores)}</span>
                  </span>
                  {nota && <span className="passo__nota" aria-hidden={estado === "login" ? true : undefined}>{nota}</span>}
                  {estado === "login" && (
                    <>
                      <span className="passo__nota">
                        A Intranet abriu no Chrome. Faça o login e o código de uso único, depois clique em "Já fiz o login".
                      </span>
                      <span className="somente-leitor" aria-live="polite" role="status">
                        Faltam cerca de {minutos} {minutos === 1 ? "minuto" : "minutos"} para o login.
                      </span>
                    </>
                  )}
                  {estado === "login" && (
                    <button type="button" className="botao botao--secundario passo__acao" onClick={aoLoginFeito}>
                      Já fiz o login
                    </button>
                  )}
                </div>
              </li>
            );
          })}
        </ol>
      )}

      <Avisos avisos={painel.avisos} />
    </section>
  );
}
