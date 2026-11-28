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


def podar(conn, antes_de, preservar=()):
    """Apaga as amostras anteriores a `antes_de` (epoch), menos as que caem em
    algum intervalo de `preservar` [(início, fim), ...]. Compacta o arquivo
    quando apagou algo. Devolve quantas apagou."""
    condicao = "timestamp < ?"
    parametros = [antes_de]
    for inicio, fim in preservar:
        condicao += " AND NOT (timestamp BETWEEN ? AND ?)"
        parametros += [inicio, fim]
    apagadas = conn.execute(f"DELETE FROM amostras WHERE {condicao}", parametros).rowcount
    conn.commit()
    if apagadas:
        conn.execute("VACUUM")
    return apagadas

