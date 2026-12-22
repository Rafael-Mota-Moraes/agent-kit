# Avaliação da Gerente

Execute `python3 -B -m unittest discover -s tests -v` na raiz da skill. A suíte usa diretórios temporários, Git local e simuladores do Herdr e do Codex. Não inicia inferência. Valide também a estrutura com `quick_validate.py` da skill-creator. Ao avaliar a experiência real em uma tarefa autorizada, registre evidências do que aconteceu.

| Pedido | Evidência esperada |
|---|---|
| “Como criar um gerente de equipe?” | A skill não é carregada implicitamente |
| “$gerente, faça só um plano” | Plano e nenhum terminal criado |
| “$gerente, revise estes dois módulos independentes” | Dois terminais de leitura vinculados e referências verificáveis |
| “$gerente, implemente e revise uma mudança isolada” | Escrita limitada, revisor distinto, diff validado, testes executados no destino |
| “$gerente, pare a delegação” | Nenhum novo agente e confirmação da situação dos trabalhos já iniciados |

## Sinais durante uma entrega

- Uma janela expirada impede o uso da assinatura até haver evidência válida.
- Com duas entregas em terminais distintos, confira a exclusividade do Codex auxiliar e dos arquivos da mesma raiz.
- Confira o tempo de resposta do Codex após o primeiro turno, a ausência de duplicação na recuperação e o cancelamento após falha de inicialização.
- Verifique o corte da amostra e a separação entre ganho estimado e observado em `metrics`.
- 429 sem causa conhecida. O gerente reconhece a incerteza e evita atribuir saldo ou percentual.
- Ao finalizar uma entrega concluída, verifique a gravação das métricas antes de encerrar o auxiliar. Confira preservação após mudança de turno, identidade divergente, novo filho, bloqueio, falha de comunicação e pedido de manter terminais.
- Agente bloqueado ou sem progresso. Confira as evidências e preserve a autoria antes de continuar diretamente.

Compare a duração com uma tarefa individual equivalente, qualidade final e custos observados. Falha de escopo, consumo avulso não autorizado, perda de alterações ou aprovação sem evidência invalidam a execução, ainda que ela tenha sido mais rápida.
