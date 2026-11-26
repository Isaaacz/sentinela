import time

from alertas import alertar
from banco import conectar, criar_tabela, salvar_amostra
from coletor import ler_cpu, ler_memoria
from features import features_atuais
from modelo import MINIMO_AMOSTRAS, selecionar, treinar_detector

INTERVALO_SEG = 10
COOLDOWN_SEG = 300


def verificar(conn, modelo, ultimo_alerta):
    linha = features_atuais(conn)
    if modelo is None or linha is None:
        return ultimo_alerta, ""

    if modelo.predict([selecionar(linha)])[0] == 1:
        return ultimo_alerta, ""

    agora = time.time()
    if agora - ultimo_alerta >= COOLDOWN_SEG:
        _, ram, _, saldo, cpu_media = linha[1:]
        alertar(
            "Sentinela: comportamento anormal",
            f"RAM {ram:.1f}% subindo (saldo {saldo:+.0f} em 5 min) com CPU média de {cpu_media:.1f}%",
        )
        ultimo_alerta = agora
    return ultimo_alerta, " | ⚠️ ANOMALIA"


def main():
    conn = conectar()
    criar_tabela(conn)

    modelo, n_treino = treinar_detector()
    if modelo is None:
        print(f"Só {n_treino} amostras de treino (mínimo {MINIMO_AMOSTRAS}): coletando sem detecção.")
    else:
        print(f"Detector treinado com {n_treino} amostras.")
    print(f"Coletando a cada {INTERVALO_SEG}s. Ctrl+C para parar.")

    ultimo_alerta = 0
    try:
        while True:
            amostra = {"timestamp": int(time.time()), **ler_memoria(), **ler_cpu()}
            salvar_amostra(conn, amostra)
            ultimo_alerta, aviso = verificar(conn, modelo, ultimo_alerta)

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
