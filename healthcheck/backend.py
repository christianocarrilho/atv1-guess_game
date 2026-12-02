"""Health check do backend Flask executado pelo Docker.

O jogo abre uma única conexão com o PostgreSQL quando o processo inicia e não
reconecta. Se o PostgreSQL reiniciar depois disso, a conexão do Flask fica
inválida e as rotas do jogo passam a responder 500, embora /health continue
respondendo 200.

Este script detecta essa situação comparando o horário de início do servidor
PostgreSQL com o horário de início do processo Flask (PID 1 do container). Se o
banco iniciou depois do Flask, o script encerra o Flask com SIGINT. O container
termina, e a política de reinício do Compose o inicia de novo com uma conexão
nova. Enquanto o banco estiver indisponível, o script apenas reporta falha e não
encerra nada.
"""

import os
import signal
import sys
from urllib.request import urlopen

import psycopg2


def flask_start_epoch():
    with open("/proc/stat") as stat:
        boot = next(int(line.split()[1]) for line in stat if line.startswith("btime"))
    with open("/proc/1/stat") as stat:
        fields = stat.read().rsplit(")", 1)[1].split()
    # starttime é o campo 22 de /proc/<pid>/stat, contado em ticks desde o boot.
    return boot + int(fields[19]) / os.sysconf("SC_CLK_TCK")


def postgres_start_epoch():
    conn = psycopg2.connect(
        dbname=os.environ["FLASK_DB_NAME"],
        user=os.environ["FLASK_DB_USER"],
        password=os.environ["FLASK_DB_PASSWORD"],
        host=os.environ["FLASK_DB_HOST"],
        connect_timeout=2,
    )
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT extract(epoch FROM pg_postmaster_start_time())")
            return float(cursor.fetchone()[0])
    finally:
        conn.close()


def main():
    try:
        urlopen("http://127.0.0.1:5000/health", timeout=2).close()
    except Exception:
        return 1

    try:
        postgres_started = postgres_start_epoch()
    except psycopg2.Error:
        return 1

    if postgres_started > flask_start_epoch():
        os.kill(1, signal.SIGINT)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
