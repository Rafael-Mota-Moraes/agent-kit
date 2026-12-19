# Monitoramento e recuperação

1. Consulte `"$G" status` ao voltar de cada etapa. Leia `metrics.alerts` antes de decidir pela recuperação. Use o endereço atual retornado, inclusive após uma substituição. Compare o terminal pai e os identificadores. O lançamento conserva o nome lógico e acrescenta `-r1` ao nome da segunda tentativa.
2. Para esperar, use `hc wait ENDERECO --timeout 60` uma vez e processe o resultado. Leia o que o agente reportou com `hc read --lines 60 ENDERECO`. Para um ajuste, use `hc send ENDERECO 'Instrução delimitada'`. Verifique a entrega antes de reenviar. Não reenvie o pedido inicial às cegas.
3. O Herdr usa o protocolo de status do programa. Se aparecer `unknown`, confira `hc get ENDERECO` e leia a saída. Em `unconfirmed`, compare `hc ls --all`, diretório, pai e etiqueta. Não adivinhe a identidade de um terminal. Para encerrar um programa sem status, use a saída normal da aplicação após confirmar que o trabalho acabou. Não mate terminais de terceiros.
4. Em bloqueio de permissão, examine a solicitação e o escopo. Não aceite automaticamente. Em falha de edição, inspecione o diff e os testes antes de propor nova tentativa. Use `"$G" rework NOME` para registrar uma rodada de correção e `"$G" conflict NOME` para conflito observado manualmente. Colisões de arquivos entre trabalhos abertos já são contabilizadas.
5. Se necessário, use `hc interrupt ENDERECO` apenas no agente confirmado desta entrega e espere a parada antes de transferir a autoria. Se perdeu o vínculo, não inicie cópia da tarefa enquanto a primeira puder editar.

## Limites e comunicação

O comando `quota` lê as janelas disponíveis no [servidor local do Codex](https://learn.chatgpt.com/docs/app-server) e no Console do OpenCode. Uma ausência de dados deixa a cota desconhecida e impede novas delegações naquela assinatura. O Codex usa a janela com menor folga. O Go exige os medidores válidos de cinco horas, semana e mês, sem limite alcançado e com uso inferior a 95% em cada janela. A reserva vale para novos lançamentos. Uma sessão em execução pode continuar consumindo cota.

Confirme no mesmo espaço do Console que **Usar saldo** em **Go subscription** e **Recarga automática** em **Cobrança** estão desligados. Faça uma pergunta por vez e aproveite confirmações anteriores. Apenas após confirmação humana use `billing-confirmed`. A API de uso não verifica essas opções. O registro privado guarda a confirmação por espaço e uma impressão digital do identificador da conexão do Go. Isso detecta troca de identificador, sem comprovar a titularidade da chave. Ao mudar de configuração use `billing-forget` e confira o Console novamente. Esses comandos só alteram o registro local. Nunca exporte credenciais.

Os alertas de `metrics.alerts` são por entrega. `other_alerts` traz pausas registradas em outras entregas ativas. Em `quota` e `status`, `previous_limits` mostra prazos de Go, acesso gratuito e HTTP 429 ainda vigentes de trabalhos encerrados. O lançador os respeita sem contabilizar o mesmo incidente de novo. Prazos desconhecidos ficam restritos à entrega original. O catálogo de `models` informa elegibilidade técnica e não libera um modelo em pausa. Confira o estado do agente e as evidências em `hc read` se o banco não tiver dados. Modelo presente no catálogo e preço zero não comprovam disponibilidade de cota. O alerta identifica o modelo que recebeu o erro. Não presuma que o limite abrange só aquele modelo. Um prazo sugerido não garante a renovação.

| Sinal | Conduta |
|---|---|
| `go` | Pause o provedor Go até a renovação da janela afetada. Depois de confirmar a parada do autor, use alternativa gratuita elegível ou assuma a tarefa. |
| `free` | Preserve o diff, reduza o uso gratuito e respeite o prazo. A franquia Go é independente. |
| `go_active` | O cliente informou que o Go está ativo durante o uso da faixa gratuita. Confira o Go antes de trocar. Pause a faixa gratuita nesta entrega. |
| `model_budget` | Suspenda o modelo afetado e confira se há outra opção elegível. |
| `budget` | Bloqueie novas delegações e repetições nesta entrega. Não altere créditos, plano, chaves ou limites. |
| `rate` | O 429 por si só não identifica a causa. Suspenda novos lançamentos até o prazo informado. Sem prazo, mantenha a pausa na entrega e avance diretamente. |
| `unexpected_cost` | Avise imediatamente que apareceu custo positivo no registro do OpenCode, inclusive no Go. Não afirme cobrança efetiva sem evidência. Suspenda lançamentos e confira os agentes antes de interromper o trabalho afetado. |

`retry_at` é a data local com fuso, calculada a partir do prazo indicado pelo provedor ou da tentativa agendada pelo cliente. Se estiver ausente, diga que o prazo é desconhecido. Alertas anteriores permanecem nas métricas após uma troca. `paused` informa se a restrição continua em vigor. Informe somente mudanças relevantes. Não anuncie uma nova execução até confirmar o vínculo e o trabalho.

Se um agente de escrita ainda não realizou a primeira edição, confira se o contrato já está disponível. Se o revisor já verificou os caminhos solicitados, peça o parecer com as evidências disponíveis. Após compactação, confirme que o agente continua atuando sobre a tarefa original. Se um agente não avançar em duas verificações, compare o último resultado, a atividade no terminal e o estado das permissões. Um teste demorado ou uma espera do provedor não comprova travamento. Confira arquivos e registre o ponto de retomada antes de assumir uma tarefa. Se já houver repetição interna no OpenCode, não abra uma cópia.

## Falhas recorrentes

Consulte `cooldowns` em `status` e `catalog`. Duas tentativas diferentes com falha de transporte, indisponibilidade ou HTTP 404, 410, 500, 502, 503 ou 504 em até 30 minutos pausam o identificador completo por 30 minutos a partir da segunda falha. O horário tem fuso local. A pausa persiste entre entregas e terminais e também impede fixar aquele modelo. Consultar a mesma tentativa novamente não prolonga a pausa. Respostas pendentes, limites, alertas de custo e recusas de qualidade seguem regras próprias. Não lance testes de inferência para verificar o retorno do serviço.

## Recuperação limitada

A automação roda durante `status --recover`, sem serviço residente. O Codex requer revisão manual após falha. No OpenCode, uma única repetição pode ocorrer após término confirmado se houver limite confirmado de franquia ou falha transitória de transporte ou serviço na sessão local. Exige outro modelo aprovado, seleção não fixada e tarefa de leitura ou isolamento comprovadamente limpo. Escrita compartilhada, orçamento esgotado, tarefa com edição parcial, ausência de evidências ou agente ainda vivo exigem avaliação do gerente. Não use cobrança por consumo. Se o segundo modelo também falhar, continue diretamente ou relate o impedimento.

## Estado

Retome com `status` na mesma pasta e terminal. Até `finish`, instruções e metadados ficam em arquivos privados sob `${XDG_STATE_HOME:-~/.local/state}/gerente`. O caminho é exibido por `begin`. Se perder o terminal pai, preserve os worktrees e confira os arquivos manualmente antes de outra execução. O encerramento normal remove a ficha ativa e conserva métricas sem o texto da tarefa. O OpenCode e o Herdr têm históricos próprios.
