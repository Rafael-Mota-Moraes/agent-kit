# Escolha de paralelismo

Considere a dependência mais lenta. Comece por definir interfaces compartilhadas. Separe investigações, elaboração de testes e mudanças de produto quando forem realmente independentes.

Examine toda a fila autorizada, inclusive entregas distantes. Priorize trabalhos que liberam mais dependentes, revisões prontas e depois as demais frentes independentes. Use o papel adequado para cada tarefa e mantenha o principal disponível para revisar, integrar e validar. Reponha vagas assim que forem liberadas, sem esperar o grupo inteiro.

## Capacidade

O gerente calcula vagas a cada despacho e lançamento. Use `status` para ver `capacity`. O campo `resources` mostra CPUs disponíveis por afinidade, carga média de um minuto e memória disponível em MiB. A estimativa preserva uma CPU quando possível e 2 GiB para o sistema, desconta a carga inteira e prevê 1 GiB adicional por vaga reservada. Esses valores são heurísticas locais. Se faltar telemetria, só admite um auxiliar global. Não encerra trabalhos em andamento quando a capacidade diminui.

As reservas de todas as entregas gerenciadas contam até `close`. Duas rejeições ou tarefas com retrabalho entre as últimas quatro reduzem a entrega a uma vaga até a recuperação. `begin --limit N` e `--codex-limit N` impõem tetos opcionais por entrega. A menor folga da assinatura permite uma vaga global de Codex a cada 10 pontos percentuais livres. Isso não prevê o consumo real. Mantenha as verificações de cota e cobrança. Para autorizar somente um Codex auxiliar, combine `--allow-codex --codex-limit 1`.

Confira terminais externos separadamente. Preserve a execução exclusiva de relógio e desempenho. Use `stage validation` antes das medições e confirme que as outras cargas terminaram. Retome com `stage work` e `dispatch`.

Informe `--estimate` com o tempo previsto da parte individual. Em modo automático, uma escrita estimada em menos de 65 segundos retorna `decision=direct` sem criar um terminal ou reservar o arquivo. A estimativa é opcional. Esse limiar é experimental e vem de duas primeiras edições observadas no NeoPolitics. Reavalie conforme a amostra crescer.

## Edição compartilhada

Defina um único responsável por arquivo. O lançador recusa sobreposição de arquivos declarados entre trabalhos abertos na mesma raiz e edições sobre arquivos já modificados detectados no Git. Verifique também alterações em outros terminais. Centralize arquivos gerados, lockfiles e contratos em um responsável. Não interrompa processos alheios.

## Worktrees

Na fila, edições OpenCode em repositório Git limpo usam worktree automaticamente. Use `--shared` para manter a raiz quando o ambiente exigir. Codex e edições sem base limpa usam a raiz com arquivos exclusivos. Use `--isolate` para exigir isolamento OpenCode em explorações com escrita, riscos de integração ou mudanças maiores independentemente testáveis. Comece na raiz de um Git limpo. O lançador cria um worktree temporário sem branch em HEAD, sem novos commits. Mudanças pendentes e arquivos ignorados do diretório original não são copiados. Confira ferramentas, volumes e configuração de ambiente antes de testar. No NeoPolitics, mantenha os comandos de projeto em `./dev`.

Se a base já tiver alterações locais, não as guarde, apague ou mova para abrir espaço. Use leitura, arquivos independentes ou etapas sequenciais. A revisão do trabalho isolado deve ocorrer no próprio worktree. Siga a [integração](review.md) para importar o patch.
