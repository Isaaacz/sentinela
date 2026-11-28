import os
import sqlite3
import time
from collections import deque

from alertas import alertar
from banco import conectar, criar_tabela, podar, salvar_amostra
from coletor import ler_cpu, ler_memoria
from estado import gravar_estado
from features import features_atuais
from modelo import CONTAMINACAO, FEATURES_MODELO, MINIMO_AMOSTRAS, PERIODO_VAZAMENTO, selecionar, treinar_detector

INTERVALO_SEG = 10
COOLDOWN_SEG = 300
JANELA_PERSISTENCIA = 6
MINIMO_ANOMALIAS = 5
# Retreina sozinho para acompanhar o uso: uma vez por dia com detector, e a
# cada 10 min enquanto ainda faltam amostras, para a detecção ligar assim que
# houver dados (sem esperar o serviço reiniciar).
RETREINO_SEG = 24 * 3600
RETREINO_SEM_DETECTOR_SEG = 600
# O banco guarda 30 dias (~13 MB), podados junto com cada treino. O vazamento
# simulado fica para sempre: é o conjunto de teste do experimento do README.
DIAS_RETENCAO = 30


def deve_alertar(historico, ultimo_alerta, agora):
    persistente = len(historico) == JANELA_PERSISTENCIA and sum(historico) >= MINIMO_ANOMALIAS
    return persistente and agora - ultimo_alerta >= COOLDOWN_SEG


def mensagem(linha):
    _, _, ram, swap, saldo, cpu_media = linha
    return (f"RAM {ram:.1f}% · swap {swap:.1f}% · saldo {saldo:+.0f} em 5 min · "
            f"CPU média {cpu_media:.1f}%")


# Como cada feature do modelo aparece no aviso, conforme saiu da faixa para
# cima ou para baixo: (título, linha). A linha recebe o valor e o limite.
DESCRICOES = {
    ("uso_pct", "acima"): ("RAM acima do seu normal", "RAM em {v:.1f}% (seu normal vai até {l:.1f}%)"),
    ("uso_pct", "abaixo"): ("RAM abaixo do seu normal", "RAM em {v:.1f}% (seu normal começa em {l:.1f}%)"),
    ("saldo_30", "acima"): ("memória subindo sem parar",
                            "subiu {v:.0f} vezes mais do que desceu em 5 min (seu normal vai até {l:.0f})"),
    ("saldo_30", "abaixo"): ("memória caindo sem parar",
                             "desceu {v_neg:.0f} vezes mais do que subiu em 5 min (seu normal vai até {l_neg:.0f})"),
    ("cpu_media", "acima"): ("CPU acima do seu normal", "CPU média em {v:.1f}% (seu normal vai até {l:.1f}%)"),
    ("cpu_media", "abaixo"): ("CPU abaixo do seu normal", "CPU média em {v:.1f}% (seu normal começa em {l:.1f}%)"),
}


def fora_do_normal(linha, faixas):
    """As features fora da faixa normal do treino (p1 a p99), da mais longe
    para a mais perto, como (nome, valor, limite, "acima" | "abaixo")."""
    fora = []
    for nome, valor in zip(FEATURES_MODELO, selecionar(linha)):
        if nome not in faixas:
            continue
        baixo, _, alto = faixas[nome]
        largura = max(alto - baixo, 1e-9)
        if valor > alto:
            fora.append(((valor - alto) / largura, nome, valor, alto, "acima"))
        elif valor < baixo:
            fora.append(((baixo - valor) / largura, nome, valor, baixo, "abaixo"))
    return [item[1:] for item in sorted(fora, reverse=True)]


def explicar(linha, faixas):
    """Título e texto do aviso dizendo o que fugiu do normal e por quanto.
    Sem faixas (detector antigo), cai no aviso só com os números."""
    resumo = mensagem(linha)
    if not faixas:
        return "Sentinela: memória fora do padrão", resumo
    fora = fora_do_normal(linha, faixas)
    if not fora:
        # O Isolation Forest olha a combinação: cada valor pode estar dentro da
        # sua faixa e o conjunto, mesmo assim, nunca ter aparecido no treino.
        return ("Sentinela: combinação incomum",
                "Nenhum valor sozinho saiu do normal, mas juntos eles não aparecem no seu uso.\n" + resumo)
    linhas = [DESCRICOES[nome, lado][1].format(v=valor, v_neg=-valor, l=limite, l_neg=-limite)
              for nome, valor, limite, lado in fora]
    nome, _, _, lado = fora[0]
    return f"Sentinela: {DESCRICOES[nome, lado][0]}", "\n".join(linhas) + "\n" + resumo


def verificar(conn, modelo, historico, ultimo_alerta, relatorio=None, faixas=None):
    linha = features_atuais(conn)
    if modelo is None or linha is None:
        historico.clear()
        return ultimo_alerta, ""

    entrada = [selecionar(linha)]
    anomalia = modelo.predict(entrada)[0] == -1
    historico.append(anomalia)
    if relatorio is not None:
        relatorio["features"] = dict(zip(FEATURES_MODELO, (round(v, 2) for v in entrada[0])))
        if hasattr(modelo, "decision_function"):
            relatorio["nota"] = round(float(modelo.decision_function(entrada)[0]), 4)

    agora = time.time()
    if deve_alertar(historico, ultimo_alerta, agora):
        alertar(*explicar(linha, faixas))
        ultimo_alerta = agora

    if relatorio is not None:
        relatorio["anomalia"] = bool(anomalia)
    aviso = f" | anomalia {sum(historico)}/{len(historico)}" if anomalia else ""
    return ultimo_alerta, aviso


def precisa_treinar(tem_detector, treinado_em, agora):
    espera = RETREINO_SEG if tem_detector else RETREINO_SEM_DETECTOR_SEG
    return agora - treinado_em >= espera


def retreinar(atual):
    """Treina de novo; se falhar ou ainda faltar amostra, fica com o detector
    atual. `atual` e o retorno são (modelo, n_treino, faixas)."""
    try:
        novo = treinar_detector()
    except Exception as erro:  # banco ocupado, dado estranho: tenta na próxima
        print(f"Retreino falhou ({erro}); mantendo o detector atual.")
        return atual
    if novo[0] is None and atual[0] is not None:
        return atual
    return novo


def periodo_preservado():
    """O vazamento simulado em epoch, com 10 min antes (as features de cada
    amostra precisam das 30 anteriores) e o último minuto inteiro."""
    inicio, fim = (time.mktime(time.strptime(h, "%Y-%m-%d %H:%M")) for h in PERIODO_VAZAMENTO)
    return int(inicio) - 600, int(fim) + 59


def podar_antigas(conn, agora):
    """Apaga o que passou de DIAS_RETENCAO, menos o vazamento. Banco ocupado
    (a interface lendo) não é erro: poda no próximo treino."""
    try:
        return podar(conn, agora - DIAS_RETENCAO * 86400, [periodo_preservado()])
    except sqlite3.OperationalError as erro:
        print(f"Poda adiada ({erro}).")
        return 0


def estado_atual(amostra, inicio, n_treino, faixas, historico, ultimo_alerta, alertas, relatorio, detector,
                 treinado_em=0):
    return {
        "ts": amostra["timestamp"],
        "pid": os.getpid(),
        "inicio": inicio,
        "intervalo_seg": INTERVALO_SEG,
        "detector": detector,
        "n_treino": n_treino,
        "treinado_em": int(treinado_em),
        "retreino_seg": RETREINO_SEG if detector else RETREINO_SEM_DETECTOR_SEG,
        "minimo_amostras": MINIMO_AMOSTRAS,
        "contaminacao": CONTAMINACAO,
        "faixas": faixas,
        "persistencia": [MINIMO_ANOMALIAS, JANELA_PERSISTENCIA],
        "cooldown_seg": COOLDOWN_SEG,
        "historico": [bool(h) for h in historico],
        "ultimo_alerta": int(ultimo_alerta),
        "alertas": alertas,
        "amostra": amostra,
        **relatorio,
    }


def main():
    conn = conectar()
    criar_tabela(conn)

    inicio = int(time.time())
    if apagadas := podar_antigas(conn, time.time()):
        print(f"{apagadas} amostras com mais de {DIAS_RETENCAO} dias apagadas.")
    modelo, n_treino, faixas = treinar_detector()
    treinado_em = time.time()
    if modelo is None:
        print(f"Só {n_treino} amostras de treino (mínimo {MINIMO_AMOSTRAS}): coletando sem detecção.")
    else:
        print(f"Detector treinado com {n_treino} amostras.")
    print(f"Coletando a cada {INTERVALO_SEG}s. Ctrl+C para parar.")

    historico = deque(maxlen=JANELA_PERSISTENCIA)
    ultimo_alerta = 0
    alertas = 0
    try:
        while True:
            if precisa_treinar(modelo is not None, treinado_em, time.time()):
                if apagadas := podar_antigas(conn, time.time()):
                    print(f"{apagadas} amostras com mais de {DIAS_RETENCAO} dias apagadas.")
                tinha = modelo is not None
                modelo, n_treino, faixas = retreinar((modelo, n_treino, faixas))
                treinado_em = time.time()
                if modelo is not None:
                    print(f"Detector {'retreinado' if tinha else 'treinado'} com {n_treino} amostras.")
            amostra = {"timestamp": int(time.time()), **ler_memoria(), **ler_cpu()}
            salvar_amostra(conn, amostra)
            relatorio = {}
            antes = ultimo_alerta
            ultimo_alerta, aviso = verificar(conn, modelo, historico, ultimo_alerta, relatorio, faixas)
            alertas += ultimo_alerta != antes
            gravar_estado(estado_atual(amostra, inicio, n_treino, faixas, historico,
                                       ultimo_alerta, alertas, relatorio, modelo is not None, treinado_em))

            print(
                f"{time.strftime('%H:%M:%S')} | CPU {amostra['cpu_uso_pct']}% | "
                f"RAM {amostra['uso_pct']}% | Swap {amostra['uso_swap_pct']}%{aviso}"
            )
            time.sleep(INTERVALO_SEG)
    except KeyboardInterrupt:
        print("\nColeta encerrada.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
