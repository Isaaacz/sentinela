import sqlite3

conn = sqlite3.connect("sentinela.db")


def valor(sql):
    """Para consultas que devolvem um único valor."""
    return conn.execute(sql).fetchone()[0]


def linha(sql):
    """Para consultas que devolvem uma linha com vários valores."""
    return conn.execute(sql).fetchone()


def linhas(sql):
    """Para consultas que devolvem várias linhas."""
    return conn.execute(sql).fetchall()


total = valor("SELECT COUNT(*) FROM amostras")
print(f"Total de amostras: {total} (~{total * 11 // 60} min de coleta)")

media, minimo, maximo = linha("""
    SELECT ROUND(AVG(cpu_uso_pct), 1), MIN(cpu_uso_pct), MAX(cpu_uso_pct)
    FROM amostras
""")
print(f"CPU  → média {media}% | mín {minimo}% | máx {maximo}%")

media, minimo, maximo = linha("""
    SELECT ROUND(AVG(uso_pct), 1), MIN(uso_pct), MAX(uso_pct)
    FROM amostras
""")
print(f"RAM  → média {media}% | mín {minimo}% | máx {maximo}%")

print("\nTop 3 picos de CPU:")
for horario, cpu in linhas("""
    SELECT datetime(timestamp, 'unixepoch', 'localtime'), cpu_uso_pct
    FROM amostras
    ORDER BY cpu_uso_pct DESC
    LIMIT 3
"""):
    print(f"  {horario}  {cpu}%")

acima_50 = valor("SELECT COUNT(*) FROM amostras WHERE cpu_uso_pct > 50")
print(f"\nAmostras com CPU > 50%: {acima_50} ({acima_50 / total * 100:.1f}% do tempo)")

conn.close()