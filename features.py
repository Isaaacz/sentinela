import sqlite3
import time

CAMINHO_DB = "sentinela.db"
JANELA = 30
INTERVALO_MAX_SEG = JANELA * 11 * 1.5

CONSULTA_VARIACAO = f"""
    SELECT
        timestamp,
        uso_pct,
        uso_pct - LAG(uso_pct, {JANELA}) OVER (ORDER BY timestamp) AS variacao,
        timestamp - LAG(timestamp, {JANELA}) OVER (ORDER BY timestamp) AS intervalo_seg
    FROM amostras
"""

CONSULTA_VALIDAS = f"""
    SELECT * FROM ({CONSULTA_VARIACAO})
    WHERE variacao IS NOT NULL AND intervalo_seg <= {INTERVALO_MAX_SEG}
"""

COLUNAS_FEATURES = ["cpu_uso_pct", "uso_pct", "uso_swap_pct", "saldo_30", "cpu_media"]

CONSULTA_FEATURES = f"""
    WITH passos AS (
        SELECT timestamp, cpu_uso_pct, uso_pct, uso_swap_pct,
               uso_pct > LAG(uso_pct) OVER (ORDER BY timestamp) AS subiu,
               uso_pct < LAG(uso_pct) OVER (ORDER BY timestamp) AS desceu
        FROM amostras
    ),
    janelas AS (
        SELECT timestamp, cpu_uso_pct, uso_pct, uso_swap_pct,
               SUM(subiu) OVER w - SUM(desceu) OVER w AS saldo_30,
               AVG(cpu_uso_pct) OVER w AS cpu_media,
               COUNT(*) OVER w AS n,
               timestamp - MIN(timestamp) OVER w AS duracao_seg
        FROM passos
        WINDOW w AS (ORDER BY timestamp ROWS BETWEEN {JANELA - 1} PRECEDING AND CURRENT ROW)
    )
    SELECT timestamp, {', '.join(COLUNAS_FEATURES)}
    FROM janelas
    WHERE n = {JANELA} AND duracao_seg <= {INTERVALO_MAX_SEG}
    ORDER BY timestamp
"""


IDADE_MAX_SEG = 30


def carregar_features(conn):
    return conn.execute(CONSULTA_FEATURES).fetchall()


def features_atuais(conn):
    linha = conn.execute(f"""
        SELECT * FROM ({CONSULTA_FEATURES})
        ORDER BY timestamp DESC
        LIMIT 1
    """).fetchone()
    if linha is None or time.time() - linha[0] > IDADE_MAX_SEG:
        return None
    return linha


def main():
    conn = sqlite3.connect(CAMINHO_DB)

    total, com_buraco = conn.execute(f"""
        SELECT COUNT(*), SUM(intervalo_seg > {INTERVALO_MAX_SEG})
        FROM ({CONSULTA_VARIACAO})
        WHERE variacao IS NOT NULL
    """).fetchone()
    print(f"Janelas de {JANELA} amostras: {total} | atravessam um buraco na coleta: {com_buraco}")

    maior_subida, maior_descida, media = conn.execute(f"""
        SELECT MAX(variacao), MIN(variacao), ROUND(AVG(variacao), 2)
        FROM ({CONSULTA_VALIDAS})
    """).fetchone()
    print(f"Variação da RAM em ~5 min → maior subida {maior_subida:+.1f} pts | "
          f"maior descida {maior_descida:+.1f} pts | média {media:+.2f} pts")

    print("\nTop 5 subidas de RAM em ~5 min:")
    for horario, ram, variacao in conn.execute(f"""
        SELECT datetime(timestamp, 'unixepoch', 'localtime'), uso_pct, variacao
        FROM ({CONSULTA_VALIDAS})
        ORDER BY variacao DESC
        LIMIT 5
    """):
        print(f"  {horario}  RAM {ram:4.1f}%  ({variacao:+.1f} pts)")

    print("\nOnde a coleta teve buracos:")
    for horario, intervalo in conn.execute("""
        SELECT datetime(timestamp, 'unixepoch', 'localtime'),
               timestamp - LAG(timestamp) OVER (ORDER BY timestamp) AS intervalo
        FROM amostras
        ORDER BY intervalo DESC
        LIMIT 3
    """):
        if intervalo and intervalo > 60:
            print(f"  voltou às {horario} depois de {intervalo // 60} min sem dados")

    conn.close()


if __name__ == "__main__":
    main()
