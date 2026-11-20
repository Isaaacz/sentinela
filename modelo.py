import sqlite3

import numpy as np
from sklearn.ensemble import IsolationForest

CAMINHO_DB = "sentinela.db"
FEATURES = ["cpu_uso_pct", "uso_pct", "uso_swap_pct"]
CONTAMINACAO = 0.01


def carregar_dados():
    conn = sqlite3.connect(CAMINHO_DB)
    linhas = conn.execute(f"SELECT {', '.join(FEATURES)} FROM amostras").fetchall()
    conn.close()
    return np.array(linhas)


def treinar(X):
    modelo = IsolationForest(contamination=CONTAMINACAO, random_state=42)
    modelo.fit(X)
    return modelo


if __name__ == "__main__":
    X = carregar_dados()
    modelo = treinar(X)
    print(f"Treinado com {X.shape[0]} amostras e {X.shape[1]} features: {', '.join(FEATURES)}")

    testes = np.array([
        [5.0, 70.0, 30.0],
        [98.0, 95.0, 80.0],
        [5.0, 50.0, 85.0],
        [70.0, 50.0, 30.0],
        [10.0, 50.0, 15.0],
    ])

    print("\nCPU%   RAM%   Swap%  | resultado  nota")
    for amostra, resultado, nota in zip(
        testes, modelo.predict(testes), modelo.decision_function(testes)
    ):
        cpu, ram, swap = amostra
        rotulo = "ANOMALIA" if resultado == -1 else "normal"
        print(f"{cpu:5.1f}  {ram:5.1f}  {swap:5.1f}  | {rotulo:9}  {nota:+.3f}")

    anomalias = (modelo.predict(X) == -1).sum()
    print(f"\nAnomalias no treino: {anomalias} de {len(X)} ({anomalias / len(X) * 100:.1f}%)")
