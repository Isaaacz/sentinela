import sqlite3
import time

import numpy as np
from sklearn.ensemble import IsolationForest

from features import COLUNAS_FEATURES, carregar_features

CAMINHO_DB = "sentinela.db"
CONTAMINACAO = 0.01
FEATURES_MODELO = ["uso_pct", "saldo_30", "cpu_media"]
PERIODO_VAZAMENTO = ("2026-11-20 20:05", "2026-11-20 20:25")
# Amostras por árvore. O padrão do sklearn (256) deixou de pegar o vazamento
# quando o histórico cresceu: com 6 mil amostras marcava 0 de 115 (e oscilava
# de 0 a 17 conforme a semente). Com cada árvore vendo o histórico inteiro, o
# aviso sai entre 20:13 e 20:14 com 1.800, 3.000, 4.500 ou 6.200 amostras. O
# teto mantém o treino diário em ~6 s com os 30 dias que o banco guarda.
MAX_AMOSTRAS_ARVORE = 16384


MINIMO_AMOSTRAS = 300
INDICES_MODELO = [COLUNAS_FEATURES.index(nome) + 1 for nome in FEATURES_MODELO]


def selecionar(linha):
    return [linha[i] for i in INDICES_MODELO]


def carregar_dados():
    conn = sqlite3.connect(CAMINHO_DB)
    linhas = carregar_features(conn)
    conn.close()
    timestamps = np.array([linha[0] for linha in linhas])
    X = np.array([selecionar(linha) for linha in linhas], dtype=float).reshape(-1, len(FEATURES_MODELO))
    return timestamps, X


def no_periodo(timestamps, inicio, fim):
    horarios = np.array([time.strftime("%Y-%m-%d %H:%M", time.localtime(ts)) for ts in timestamps])
    return (horarios >= inicio) & (horarios <= fim)


def treinar(X):
    modelo = IsolationForest(contamination=CONTAMINACAO, max_samples=min(len(X), MAX_AMOSTRAS_ARVORE),
                             random_state=42)
    modelo.fit(X)
    return modelo


def faixas_normais(X):
    return {
        nome: [round(float(v), 2) for v in np.percentile(X[:, i], [1, 50, 99])]
        for i, nome in enumerate(FEATURES_MODELO)
    }


def treinar_detector():
    timestamps, X = carregar_dados()
    normal = X[~no_periodo(timestamps, *PERIODO_VAZAMENTO)]
    if len(normal) < MINIMO_AMOSTRAS:
        return None, len(normal), {}
    return treinar(normal), len(normal), faixas_normais(normal)


if __name__ == "__main__":
    timestamps, X = carregar_dados()
    teste = no_periodo(timestamps, *PERIODO_VAZAMENTO)

    modelo = treinar(X[~teste])
    print(f"Treinado com {(~teste).sum()} amostras de uso normal | features: {', '.join(FEATURES_MODELO)}")

    alarmes_falsos = (modelo.predict(X[~teste]) == -1).sum()
    print(f"Alarmes no uso normal: {alarmes_falsos} de {(~teste).sum()} ({alarmes_falsos / (~teste).sum() * 100:.1f}%)")

    print(f"\nTeste no vazamento simulado ({PERIODO_VAZAMENTO[0]} → {PERIODO_VAZAMENTO[1][-5:]}):")
    print("Horário    RAM%  saldo  CPU5m | resultado  nota")
    for ts, linha, resultado, nota in zip(
        timestamps[teste], X[teste], modelo.predict(X[teste]), modelo.decision_function(X[teste])
    ):
        if time.localtime(ts).tm_sec >= 11 and resultado == 1:
            continue
        ram, saldo, cpu_media = linha
        rotulo = "ANOMALIA" if resultado == -1 else "normal"
        print(f"{time.strftime('%H:%M:%S', time.localtime(ts))}  {ram:5.1f}  {saldo:+5.0f}  {cpu_media:5.1f} | {rotulo:9}  {nota:+.3f}")
