# Monitoramento e recuperação

Execute `status` na pasta e no terminal da entrega para consultar os trabalhos, a fila e os alertas. Confira o vínculo com `hc get` e acompanhe com `hc wait` e `hc read`. O comando `quota` consulta as janelas da assinatura pelo servidor local do Codex.

Se a leitura falhar ou uma janela estiver esgotada, suspenda novos lançamentos. Informe o bloqueio, o trabalho preservado e o prazo de renovação quando disponível. Não deduza saldo a partir de um erro HTTP 429.

Confirme a parada de cada agente antes de assumir os arquivos. Se o estado for `unconfirmed`, confira o endereço, o pai e o turno. Preserve o diff e avalie o resultado antes de registrar `close`. Uma falha exige revisão manual. Use `dispatch` para retomar a fila autorizada quando houver recursos.

Até `finish`, as tarefas ficam no diretório privado da entrega. Consulte os [critérios de revisão e encerramento](review.md).
