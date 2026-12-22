# Perfis e lançamento

Use a raiz do projeto como diretório atual. A variável `G` nos exemplos representa o caminho do executável. Defina-a de novo a cada chamada independente do shell.

```sh
G="${GERENTE_DIR:?Defina GERENTE_DIR com o caminho absoluto da skill}/scripts/gerente"
"$G" quota
"$G" catalog
"$G" begin revisao-mapa --allow-codex --cohort revisao-godot --auto-fill --solo-seconds 480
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

Repita `--file` por arquivo, sem curingas. Para escrita isolada, acrescente `--isolate`. O gerente valida os testes e confere o diff completo. Consulte os [perfis do Codex](models.md). Use `begin --allow-codex` somente com autorização para delegar.

O caminho Codex usa `~/.local/bin/herdr-delegate NOME TAREFA` com os perfis pessoais `gerente-luna`, `gerente-sol` e `gerente-astra`, velocidade padrão. Investigadores e revisores usam sandbox de leitura e deixam o parecer no terminal. Para escrita, a lista de arquivos orienta o Codex. Revise o diff completo, pois o sandbox não impõe essa lista. Os perfis auxiliares desativam os servidores Penpot e Sentry. O perfil do principal permanece intacto.

Reserve `--engine codex --complexity complex --urgent` para uma espera crítica de geração, com pelo menos 50% livres. O modo Fast do perfil `gerente-astra-fast` consome mais cota conforme os [preços do Codex](https://learn.chatgpt.com/docs/pricing). Nunca é ativado automaticamente.
