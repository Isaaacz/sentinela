import time
from banco import conectar, criar_tabela, salvar_amostra
from coletor import ler_memoria, ler_cpu

INTERVALO_SEG = 10


conn = conectar()
criar_tabela(conn)
print(f"Coletando a cada {INTERVALO_SEG}s. Ctrl+C para parar.")

try:
    while True:
        memoria = ler_memoria()
        cpu = ler_cpu()

        amostra = {"timestamp": int(time.time()), **memoria, **cpu}
        salvar_amostra(conn, amostra)

        hora = time.strftime("%H:%M:%S")
        print(
            f"{hora} | CPU {amostra['cpu_uso_pct']}% | "
            f"RAM {amostra['uso_pct']}% | Swap {amostra['uso_swap_pct']}%"
        )

        time.sleep(INTERVALO_SEG)
except KeyboardInterrupt:
    print("\nColeta encerrada.")
finally:
    conn.close()