import time

BLOCO_MB = 20
INTERVALO_SEG = 10
LIMITE_MB = 1000

MB = 1024 * 1024

vazamento = []


def total_vazado_mb():
    return len(vazamento) * BLOCO_MB


try:
    print(f"Vazando {BLOCO_MB} MB a cada {INTERVALO_SEG}s, até {LIMITE_MB} MB. Ctrl+C para liberar.")
    while total_vazado_mb() < LIMITE_MB:
        vazamento.append(b"x" * (BLOCO_MB * MB))
        print(f"{time.strftime('%H:%M:%S')} | Vazado: {total_vazado_mb()} MB")
        time.sleep(INTERVALO_SEG)

    print(f"Limite de {LIMITE_MB} MB atingido. Segurando a memória... (Ctrl+C para liberar)")
    while True:
        time.sleep(1)
except KeyboardInterrupt:
    vazamento.clear()
    print("\nMemória liberada.")