"""Draws docs/vazamento-claro.svg and docs/vazamento-escuro.svg: the simulated
leak of 20 Nov as Sentinela sees it, with the samples the detector flags and
the moment the alert fires. Needs matplotlib on top of requirements.txt:

    pip install matplotlib
    python docs/grafico_vazamento.py      (from the repository root, with sentinela.db)
"""
import os
import sys
import time
from collections import deque
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import modelo  # noqa: E402
import sentinela  # noqa: E402

TEMAS = {
    "claro": dict(fundo="#fcfcfb", tinta="#0b0b0b", tinta2="#52514e", grade="#e4e3df",
                  serie="#2a78d6", alerta="#d03b3b", faixa="#f0efec"),
    "escuro": dict(fundo="#1a1a19", tinta="#f0efec", tinta2="#c3c2b7", grade="#383835",
                   serie="#3987e5", alerta="#e66767", faixa="#2a2a28"),
}


def dados():
    timestamps, X = modelo.carregar_dados()
    teste = modelo.no_periodo(timestamps, *modelo.PERIODO_VAZAMENTO)
    normal = X[~teste]
    detector = modelo.treinar(normal)
    faixas = modelo.faixas_normais(normal)
    marcadas = detector.predict(X[teste]) == -1
    historico, ultimo, aviso = deque(maxlen=sentinela.JANELA_PERSISTENCIA), 0, None
    for ts, anomalia in zip(timestamps[teste], marcadas):
        historico.append(anomalia)
        if sentinela.deve_alertar(historico, ultimo, ts):
            aviso = ts
            break
    return timestamps[teste], X[teste], marcadas, aviso, faixas, len(normal)


def desenhar(tema, nome, ts, X, marcadas, aviso, faixas, n_treino):
    c = TEMAS[tema]
    horas = [datetime.fromtimestamp(t) for t in ts]   # local time, as the experiment was logged
    plt.rcParams.update({"font.family": "sans-serif", "font.size": 10, "svg.fonttype": "none",
                         "text.color": c["tinta"], "axes.labelcolor": c["tinta2"],
                         "xtick.color": c["tinta2"], "ytick.color": c["tinta2"]})
    fig, (ram, saldo) = plt.subplots(2, 1, figsize=(8, 4.6), sharex=True,
                                     gridspec_kw={"height_ratios": [1, 1.25], "hspace": 0.35})
    fig.patch.set_facecolor(c["fundo"])
    for ax in (ram, saldo):
        ax.set_facecolor(c["fundo"])
        ax.grid(axis="y", color=c["grade"], linewidth=0.8)
        ax.set_axisbelow(True)
        for lado in ("top", "right", "left"):
            ax.spines[lado].set_visible(False)
        ax.spines["bottom"].set_color(c["grade"])
        ax.tick_params(length=0)

    ram.plot(horas, X[:, 0], color=c["serie"], linewidth=2)
    ram.set_title("RAM in use (%)", loc="left", fontsize=10, color=c["tinta2"], pad=4)

    limite = faixas["saldo_30"][2]
    saldo.axhspan(-100, limite, color=c["faixa"], zorder=0)   # the normal range, below its 99th percentile
    saldo.plot(horas, X[:, 1], color=c["serie"], linewidth=2, zorder=2)
    saldo.axhline(limite, color=c["tinta2"], linewidth=1, linestyle=(0, (4, 3)), zorder=1)
    saldo.set_ylim(min(-6, X[:, 1].min() - 2), X[:, 1].max() + 4)
    saldo.text(horas[2], limite + 0.6, f"your normal goes up to +{limite:.0f}", color=c["tinta2"], fontsize=9)
    flag = [h for h, m in zip(horas, marcadas) if m]
    saldo.scatter(flag, X[marcadas, 1], s=20, color=c["alerta"], edgecolors=c["fundo"], linewidths=1.2, zorder=3,
                  label="flagged as anomalous")
    saldo.set_title("Rises minus falls of RAM in the last 5 min", loc="left", fontsize=10, color=c["tinta2"], pad=4)
    if aviso is not None:
        h = horas[list(ts).index(aviso)]
        for ax in (ram, saldo):
            ax.axvline(h, color=c["alerta"], linewidth=1.2, zorder=1)
        ram.text(h, ram.get_ylim()[1], "  alert", color=c["alerta"], fontsize=9, va="top")
    saldo.legend(loc="upper left", frameon=False, fontsize=9, labelcolor=c["tinta2"])
    saldo.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))

    fig.subplots_adjust(top=0.83)
    fig.suptitle("A simulated memory leak, as Sentinela sees it", x=0.125, ha="left", fontsize=12,
                 fontweight="bold", color=c["tinta"], y=0.995)
    fig.text(0.125, 0.935, f"Real samples, 20 Nov; detector trained on {n_treino:,} samples of normal use",
             fontsize=9, color=c["tinta2"])
    fig.savefig(nome, facecolor=c["fundo"], bbox_inches="tight", pad_inches=0.15, metadata={"Date": None})
    plt.close(fig)


if __name__ == "__main__":
    pasta = os.path.dirname(os.path.abspath(__file__))
    args = dados()
    for tema in TEMAS:
        desenhar(tema, os.path.join(pasta, f"vazamento-{tema}.svg"), *args)
    ts, _, marcadas, aviso, _, n = args
    print(f"{marcadas.sum()} of {len(marcadas)} leak samples flagged; alert at "
          f"{time.strftime('%H:%M:%S', time.localtime(aviso)) if aviso else 'none'} (trained on {n})")
