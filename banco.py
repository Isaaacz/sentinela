import sqlite3

CAMINHO_DB = "sentinela.db"


def conectar():
    return sqlite3.connect(CAMINHO_DB)


def criar_tabela(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS amostras (
            timestamp     INTEGER,
            total_kb      INTEGER,
            disponivel_kb INTEGER,
            uso_pct       REAL,
            swap_total_kb INTEGER,
            swap_livre_kb INTEGER,
            uso_swap_pct  REAL,
            cpu_uso_pct   REAL
        )
    """)


def salvar_amostra(conn, amostra):
    conn.execute("""
        INSERT INTO amostras (timestamp, total_kb, disponivel_kb, uso_pct, swap_total_kb, swap_livre_kb, uso_swap_pct, cpu_uso_pct)
        VALUES (:timestamp, :total_kb, :disponivel_kb, :uso_pct, :swap_total_kb, :swap_livre_kb, :uso_swap_pct, :cpu_uso_pct)
    """, amostra)
    conn.commit()