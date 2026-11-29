#!/bin/sh
set -eu

cd "$(dirname "$0")/.."

usage() {
    printf 'Uso: %s start | stop | scale <total de réplicas, mínimo 2>\n' "$0"
}

case "${1:-}" in
    start)
        [ "$#" -eq 1 ] || { usage >&2; exit 2; }
        if [ ! -e .env ]; then
            cp .env.example .env
        fi
        docker compose up -d --build --wait
        address=$(docker compose port nginx 80)
        printf 'Abra o Guess Game em http://%s\n' "$address"
        ;;
    stop)
        [ "$#" -eq 1 ] || { usage >&2; exit 2; }
        exec docker compose stop
        ;;
    scale)
        [ "$#" -eq 2 ] || { usage >&2; exit 2; }
        case "$2" in
            ''|0*|1|*[!0-9]*)
                printf '%s\n' 'Informe um número inteiro de réplicas igual ou maior que 2.' >&2
                exit 2
                ;;
        esac
        exec docker compose up -d --no-build --no-deps --no-recreate --wait --scale "backend=$2" backend
        ;;
    -h|--help)
        usage
        ;;
    *)
        usage >&2
        exit 2
        ;;
esac
