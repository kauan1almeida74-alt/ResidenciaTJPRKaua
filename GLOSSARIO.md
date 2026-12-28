# Glossário

| Termo | Significado |
|---|---|
| Gabinete | Gabinete de desembargador(a) do TJPR onde a residência acontece. O nome completo, se quiser no cabeçalho do painel, fica em `titulo_painel` de `config/acessos.local.json`. |
| Rotina de abertura | Sequência que abre os sistemas do dia (Intranet, SharePoint, planilhas, Projudi, Trello). |
| Etapa | Um passo da rotina de abertura. No painel aparece na linha do tempo, com o seu estado. |
| Estados da etapa | Aguardando, Em andamento, Esperando seu login, Concluída e Falhou. |
| Atalho | Cartão numerado do "Acesso rápido". Vem da lista `atalhos` da configuração local; sem ela, das etapas. |
| Aviso | Caixa colorida da rotina: Erro (vermelha), Atenção (amarela) ou Informação (azul). |
| Simulação | Estado atual da rotina no painel: os estados mudam, mas nenhum site é aberto. |
| Tela principal / secundária | Monitor onde cada página deve ficar. Com um monitor só, tudo vai para a principal. |
| Localizador | Filtro do Projudi que separa os processos de cada assessor. |
| Despacho Inicial | Grupo de conclusões do Projudi usado na rotina. |
| Minuta | Texto do voto, da decisão monocrática ou do despacho em Word, corrigido pela Desembargadora antes de ir para o Projudi. |
| Pré-análise | Tela do Projudi em que o assessor inclui a minuta e o tipo de movimento antes de concluir. |
| Acessos locais | `config/acessos.local.json`: usuário, e-mail, links e o título do painel. Fica só no computador. |
| Painel | Sistema local em `http://127.0.0.1:8780`: FastAPI (back-end) e React + Vite (front-end, em `frontend/`). |
| Opção B | Visual "Institucional claro" escolhido para o painel: faixa azul-petróleo sobre fundo branco. |
