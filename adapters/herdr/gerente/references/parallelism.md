# Escolha de paralelismo

Considere a dependência mais lenta. Comece por definir interfaces compartilhadas. Separe investigações, elaboração de testes e mudanças de produto quando forem realmente independentes.

| Situação | Decisão inicial |
|---|---|
| Dúvida, plano, correção trivial ou cadeia estritamente sequencial | Trabalhe diretamente |
| Uma investigação independente, pouca memória livre ou limite de uso recente | Um agente |
| Duas frentes sem sobreposição, capacidade disponível | Dois agentes |
| Terceira frente independente com benefício claro e recursos livres | Três agentes |
| Muitos pedidos | Processe em ondas e reserve uma vaga para revisão |

Informe `--estimate` com o tempo previsto da parte individual. Em modo automático, uma escrita estimada em menos de 65 segundos retorna `decision=direct` sem criar um terminal ou reservar o arquivo. A estimativa é opcional. Esse limiar é experimental e vem de duas primeiras edições observadas no NeoPolitics. Reavalie conforme a amostra crescer.

O limite de `begin --limit` vale por entrega e começa em dois. Há até três vagas entre entregas locais do gerente, com no máximo um Codex auxiliar por vez. As reservas duram até `close`. Terminais abertos fora do gerente não entram nesse controle. Considere outras sessões abertas, o uso de CPU, memória e a franquia compartilhada do Go e os limites das alternativas gratuitas. Diminua a quantidade de lançamentos se houver bloqueios repetidos, disputas pelo build ou retrabalho. Meça relógio, benchmarks e desempenho de forma exclusiva quando exigido pelo projeto.

## Edição compartilhada

Defina um único responsável por arquivo. O lançador recusa sobreposição de arquivos declarados entre trabalhos abertos na mesma raiz e edições sobre arquivos já modificados detectados no Git. Verifique também alterações em outros terminais. Centralize arquivos gerados, lockfiles e contratos em um responsável. Não interrompa processos alheios.

## Worktrees

Use `--isolate` para explorações com escrita, riscos de integração ou mudanças maiores independentemente testáveis. Comece na raiz de um Git limpo. O lançador cria um worktree temporário sem branch em HEAD, sem novos commits. Mudanças pendentes e arquivos ignorados do diretório original não são copiados. Confira ferramentas, volumes e configuração de ambiente antes de testar. No NeoPolitics, mantenha os comandos de projeto em `./dev`.

Se a base já tiver alterações locais, não as guarde, apague ou mova para abrir espaço. Use leitura, arquivos independentes ou etapas sequenciais. A revisão do trabalho isolado deve ocorrer no próprio worktree. Siga a [integração](review.md) para importar o patch.
