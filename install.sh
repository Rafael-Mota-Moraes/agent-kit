#!/bin/sh
# Inicia o menu a partir de qualquer diretório, sem mudar o diretório de quem chamou.
set -eu
if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
    echo 'O Agent Kit requer Python 3.11 ou mais recente.' >&2
    exit 1
fi
base=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec python3 -B "$base/installer.py" "$@"
