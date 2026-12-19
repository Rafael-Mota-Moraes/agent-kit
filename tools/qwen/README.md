# Chat local com Qwen3.6-35B-A3B

Na pasta do projeto, rode `./qwen` para carregar o modelo e abrir o chat. Em outro terminal, `./qwen logs -f` acompanha o carregamento, as requisições e os tempos de inferência. O chat mostra a resposta conforme chega e mantém a conversa até você sair.

A porta padrão é 18080. Se outro serviço ocupar essa porta, o chat iniciado com `./qwen` escolhe uma porta livre e exibe o endereço na abertura. O comando de logs continua o mesmo.

| Comando | Uso |
| --- | --- |
| `./qwen download` | Baixa ou retoma os pesos e confere o SHA-256 publicado pela Unsloth. |
| `./qwen status` | Mostra o progresso do download e consulta os modelos da API local. |
| `./qwen` | Abre o chat com um servidor próprio. Ao sair, libera a memória do modelo. |
| `./qwen serve` | Mantém o servidor aberto até você pressionar Ctrl+C. |
| `./qwen chat` | Abre uma conversa em um servidor já iniciado na porta 18080. |
| `./qwen logs` | Exibe as últimas 50 linhas do log. Acrescente `-f` para seguir ao vivo. |

O chat usa por padrão o contexto nativo de **262.144 tokens** do Qwen3.6-35B-A3B no llama.cpp. Cada resposta pode usar todo o espaço que sobra depois do histórico e da pergunta, até o modelo encerrar a geração. Para escolher um teto menor por resposta, use, por exemplo, `./qwen run --max-tokens 1200`.

No chat, `/limpar` recomeça o histórico e `/sair` encerra a sessão. Ctrl+C durante uma resposta cancela aquele turno.

## Modelo e hardware

O perfil deste notebook usa o llama.cpp com Vulkan, a RTX 4050 de 6 GiB e a RAM do sistema. Os pesos em `models/` são a quantização **UD-Q3_K_M** do Qwen3.6-35B-A3B, com 16,6 GB. A primeira montagem e verificação do download usa aproximadamente 33,2 GB de espaço temporário no total. O servidor escuta em `127.0.0.1`. [Modelo original](https://huggingface.co/Qwen/Qwen3.6-35B-A3B) · [Arquivo GGUF](https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF/blob/main/Qwen3.6-35B-A3B-UD-Q3_K_M.gguf)

A distribuição Linux x64 com Vulkan fica em `.runtime/llama-b13075/`. Se copiar o projeto para outra máquina, extraia o pacote oficial nessa pasta ou disponibilize `llama-server` no PATH. Para consultar a numeração das GPUs, use `.runtime/llama-b13075/llama-server --list-devices`. Para usar só a CPU, rode `./qwen run --device none`. [Release do llama.cpp](https://github.com/ggml-org/llama.cpp/releases/tag/b13075)

## Usar com Transformers

Se você já iniciou `transformers serve` na porta 18080, conecte com `./qwen chat`. Se ele estiver na porta 8000, use `./qwen chat --port 8000`. Você pode indicar um modelo que esse servidor atende com `--model`.

Para a CLI iniciar o Transformers e capturar seus logs, use `./qwen serve --backend transformers --model ID_DO_MODELO`. Esse comando usa o executável da `.venv` do projeto. Os pesos originais do Qwen somam cerca de 72 GB e excedem a memória deste notebook em precisão original. O chat por texto com o GGUF usa apenas o Python 3 do sistema e o llama.cpp. [Arquivos originais](https://huggingface.co/Qwen/Qwen3.6-35B-A3B/tree/main) · [Transformers Serve](https://huggingface.co/docs/transformers/serving)
