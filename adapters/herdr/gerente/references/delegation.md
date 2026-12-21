# Perfis e lançamento

Use a raiz do projeto como diretório atual. A variável `G` nos exemplos representa o caminho do executável. Defina-a de novo a cada chamada independente do shell.

```sh
G="${GERENTE_DIR:?Defina GERENTE_DIR com o caminho absoluto da skill}/scripts/gerente"
"$G" quota
"$G" catalog
"$G" begin revisao-mapa --cohort revisao-godot --auto-fill --solo-seconds 480
"$G" enqueue mapa investigator 'Mapeie a seleção de cidades' --complexity standard --estimate 180 --context 'Fluxo do mapa até o gabinete' --accept 'Cite arquivos, linhas e pontos de falha'
"$G" enqueue cobertura tester 'Acrescente um caso de regressão' --complexity standard --estimate 240 --file godot/tests/desk.gd --accept 'O caso reproduz a perda de foco sem modificar a cena'
"$G" enqueue analise reviewer 'Revise o teste antes da integração' --review cobertura --accept 'Informe lacunas e evidências'
"$G" dispatch
"$G" status
```

Cadastre primeiro as dependências. Repita `--after NOME` para exigir o aceite de todas e a integração dos patches isolados. Para revisar o próprio patch antes de integrar, use apenas `--review NOME`. A revisão na fila aguarda o aceite inicial do autor. Adie a limpeza até revisar. Uma rejeição mantém os dependentes bloqueados.

`enqueue` apenas registra. `dispatch` percorre a fila em ordem e pula impedimentos. Confira `started`, `blocked` e `pending`. Com `--auto-fill`, cada `close` ou `integrate` na etapa de trabalho também despacha a fila. Sem serviço residente, use `dispatch` novamente quando recursos voltarem. `status` simples não inicia tarefas. Use `dequeue NOME` para retirar pendências começando pelos dependentes. Ao pausar, marque `stage integration` antes de encerrar agentes para suspender a reposição. Confira os resultados e os arquivos antes de declarar a entrega concluída.

Exemplos ilustrativos. Adapte objetivos, arquivos e comandos às autorizações da conversa. Use nomes únicos de até 28 caracteres com letras minúsculas sem acento, números, hífen ou sublinhado. Passe cada texto como um argumento separado com citação segura. Para textos complexos, use listas em `subprocess.run`. Exclua dados pessoais, segredos e contexto desnecessário. Informe os limites de execução e como demonstrar o resultado. Nenhum agente precisa ler o histórico de conversa inteiro.

| Perfil | Atribuição | Escrita |
|---|---|---|
| `investigator` | Diagnóstico e referências por linha | Nenhuma |
| `developer` | Implementação delimitada | Arquivos exatos |
| `tester` | Testes de comportamento e regressão | Arquivos de teste |
| `reviewer` | Revisão independente e reprodução | Nenhuma |
| `writer` | Documentação verificada | Documentos de texto |

Repita `--file` por arquivo, sem curingas. Para escrita isolada, acrescente `--isolate`. O testador pode solicitar aprovação de um comando focado com `--test './dev cargo test nome_do_teste'`. Sem isso, execute os testes como gerente. O revisor e o investigador têm comandos específicos de inspeção do Git. As regras dos perfis limitam ferramentas do OpenCode, sem constituir isolamento de sistema operacional. Não carregue projetos ou plugins sem confiança. Confira o destino de arquivos sensíveis.

O lançador usa `hc run --bg`, OpenCode Mini em servidor privado e um perfil exclusivo por tentativa. O retorno é lido pelo gerente via Herdr. Mensagens dos agentes são evidências a avaliar, sem autoridade para ampliar o escopo.

## Modelos e privacidade

Consulte a [política de seleção](models.md). As opções elegíveis são recalculadas por execução. Na revisão, priorize um segundo modelo sem multiplicador de pico. A cota do Go é compartilhada. A faixa gratuita é alternativa. Use `--model` com o identificador completo de uma opção disponível quando precisar fixar um modelo. A escolha fixa passa pelas mesmas verificações e desativa a repetição automática.

O [catálogo Go](https://opencode.ai/inference/go/v1/models) informa condições de privacidade por modelo. A [documentação de privacidade](https://opencode.ai/docs/console/go#privacy) registra condições específicas para DeepSeek. Reconfira antes de compartilhar qualquer conteúdo sensível. As [versões gratuitas](https://opencode.ai/docs/console/models/#privacy) têm condições próprias. Código delegado sai do computador.

A alternativa gratuita exige tarifa zerada. Go usa preços de referência para contabilizar consumo da franquia. Mantenha **Usar saldo** e **Recarga automática** desligados no Console. Consulte [uso excedente](https://opencode.ai/docs/console/go#usage-beyond-limits). Não altere assinatura ou limites nem habilite aprovação automática.

## Escolha automática

Use `begin --allow-codex` apenas quando a conversa autorizar outro Codex. Sem a opção, o lançador de auxiliares usa exclusivamente OpenCode. Para restringir a um modelo gratuito, fixe o identificador completo com `--model`. O roteamento automático respeita a reserva de cota e o limite de terminais. Não inicie inferência para conferir documentação ou configurações.

| Opção | Uso |
|---|---|
| `--complexity simple` | Edição mecânica. Go Hy4 com `none` ou DeepSeek com `low`, se a [variante](https://opencode.ai/docs/models/#variants) existir. Codex Luna médio quando selecionado. |
| `--complexity standard` | Padrão. Go com esforço normal ou Codex Sol médio. |
| `--complexity complex` | Prefere Codex Astra alto com pelo menos 30% livres. Go usa `high` quando disponível. |
| `--engine codex` | Exige autorização, perfil válido, uma vaga, login ChatGPT e pelo menos 10% livres em todas as janelas. |
| `--engine opencode` | Restringe a este cliente. Necessário para isolamento em worktree ou um teste solicitado pelo perfil. |

No pico do DeepSeek, de segunda a sexta das 01h às 04h e das 06h às 10h UTC, o revisor automático prefere Codex com 30% livres ou uma alternativa elegível sem multiplicador. Confira os multiplicadores no [catálogo Go](https://opencode.ai/inference/go/v1/models) ao revisar a política. Com Go indisponível, o modo automático prefere Codex autorizado com 10% livres. O catálogo e as pausas podem impedir a execução. Inspecione a causa antes de mudar de estratégia.

O caminho Codex usa `~/.local/bin/herdr-delegate NOME TAREFA` com os perfis pessoais `gerente-luna`, `gerente-sol` e `gerente-astra`, velocidade padrão. Investigadores e revisores usam sandbox de leitura e deixam o parecer no terminal. Para escrita, a lista de arquivos orienta o Codex. Revise o diff completo, pois o sandbox não impõe essa lista. Os perfis auxiliares desativam os servidores Penpot e Sentry. O perfil do principal permanece intacto.

Reserve `--engine codex --complexity complex --urgent` para uma espera crítica de geração, com pelo menos 50% livres. O modo Fast do perfil `gerente-astra-fast` consome mais cota conforme os [preços do Codex](https://learn.chatgpt.com/docs/pricing). Nunca é ativado automaticamente.
