# Seleção de modelos do OpenCode

O gerente consulta o cliente instalado e os [catálogos públicos do OpenCode](https://opencode.ai/docs/console/api/models/) no momento de escolher um auxiliar e novamente no terminal filho. Usa HTTPS via `curl` sem credenciais ou conteúdo da tarefa. Não altera a configuração global do OpenCode. A ausência de um catálogo bloqueia aquela origem. O registro anterior serve para comparação. Não há serviço em segundo plano.

## Diagnóstico

Execute na raiz do projeto. Os comandos não iniciam sessões de modelo.

```sh
G="${GERENTE_DIR:?Defina GERENTE_DIR com o caminho absoluto da skill}/scripts/gerente"
"$G" catalog
"$G" catalog --details
"$G" models
```

- `available` aplica as pausas conhecidas à lista de opções elegíveis. Confira também as restrições da entrega ativa. `standard` mostra a ordem inicial e as amostras por função. A decisão efetiva aparece em `selection` no lançamento e em `status`.
- `changes` guarda a última mudança observada na pasta. A primeira leitura estabelece a referência. As seguintes detectam entradas, saídas e campos alterados. `--details` inclui o inventário. `unavailable` indica consulta incompleta, sem gravar remoções falsas.
- `blocked` indica a causa de exclusão. `adapter` indica divergência entre o adaptador local e os protocolos anunciados. `price_mismatch` indica divergência entre preços. `metadata` inclui formato desconhecido. `free_privacy_review` indica opção gratuita sem revisão de privacidade. Reavalie com evidência antes de ampliar as regras.
- `models` preserva a lista técnica usada por scripts anteriores. A execução sempre refaz a validação de cota, cobrança e disponibilidade.

## Admissão

O modelo precisa estar ativo e habilitado no canal oficial, utilizar um adaptador compatível, oferecer texto e ferramentas e dispor de pelo menos 128 mil tokens de contexto e 8.192 de saída. O preço local deve corresponder à tabela pública. Uma troca de título por si só é aceita. Mudanças de identidade, preço ou capacidades entre a decisão e a execução impedem aquela tentativa.

No Go, exija ausência de treinamento, retenção zero, disponibilidade sem limitação regional declarada e franquia mensal positiva no plano Go. O teto inicial por milhão de tokens de texto equivale a 0,3% da referência mensal para entrada, 1,2% para saída, 0,01% para leitura de cache e zero para escrita. Esses limites locais são anteriores ao pico. Dê preferência aos modelos sem multiplicador. Uma regra de pico desconhecida impede a seleção.

Modelos novos do Go que passam nessas condições entram automaticamente. A preferência inicial favorece os modelos já usados. Entre novidades, compare o consumo nominal com nove tokens de cache e um quarto de token de saída por token novo. Esse cenário é uma estimativa inspirada no histórico do NeoPolitics.

Na faixa gratuita, exija tarifa integralmente zerada e identidade já revisada em `FREE_IDENTITIES`. Uma novidade gratuita é listada para revisão. Nunca habilite saldo, recarga ou modelos pagos avulsos.

## Experiência

O histórico é separado pela pasta do projeto, função, complexidade e modelo. O gerente usa as últimas 20 decisões de aceite ou rejeição por grupo. Descarta incidentes técnicos identificados e não interpreta texto livre como instrução. Para métricas antigas sem projeto, associa referências locais a `metrics.json` com o marcador de projeto do caderno. Uma referência repetida conta uma vez.

Com pelo menos cinco resultados por concorrente na mesma faixa, a penalidade dá peso de 60% à rejeição, 20% à média de retrabalho informado com `rework`, 15% à mediana de tempo de resposta e 5% à mediana de tokens. Para cada medida adicional são necessários cinco aceites medidos por concorrente. Normalize cada medida pelo maior valor do grupo. Menor penalidade vem primeiro. Tokens incluem cache e não representam uma fatura. Duas rejeições nos últimos cinco resultados reduzem a preferência mesmo sem alternativa com amostra completa. A diversidade da revisão e a ausência de pico precedem a pontuação. Não duplique tarefas para gerar dados.
