if [[ -n ${HC_TERMINAL_ID:-} && -n ${HC_TERMINAL_SOCKET:-} ]]; then
    export HERDR=1

    # Evita reutilizar o servidor de outro terminal e identifica a sessão no contexto do Codex.
    function codex {
        local -a herdr_options
        if (( ! ${@[(Ie)--no-daemon]} )); then
            herdr_options+=(--no-daemon)
        fi
        herdr_options+=(-c 'developer_instructions="Esta sessão do Codex foi iniciada no Herdr (HERDR=1). Quando o usuário pedir delegação, use o Herdr para que cada subagente apareça sob o terminal principal. Para cada Codex, execute ~/.local/bin/herdr-delegate NOME TAREFA, com nome curto e único, passando como segundo argumento o escopo, contexto e restrições da tarefa. Para outro agente solicitado, use hc run --bg com nome e diretório de trabalho, respeitando as restrições do projeto. Confira o vínculo e o status com hc get, informe os nomes ao usuário e acompanhe até o resultado com hc wait e hc read. Não substitua por subagentes internos invisíveis sem combinar com o usuário. Esta preferência não autoriza delegação por si só."')
        command codex "${herdr_options[@]}" "$@"
    }
fi
