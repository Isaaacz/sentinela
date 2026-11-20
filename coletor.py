def ler_memoria():
    valores = {}
    with open("/proc/meminfo") as f:
        for linha in f:
            nome, resto = linha.split(":")
            valores[nome] = int(resto.split()[0])

    total = valores["MemTotal"]
    disponivel = valores["MemAvailable"]
    uso = (total - disponivel) / total * 100

    swap_total = valores["SwapTotal"]
    swap_livre = valores["SwapFree"]

    if swap_total == 0:
        uso_swap = 0
    else:
        uso_swap = (swap_total - swap_livre) / swap_total * 100
    

    return {
        "total_kb": total,
        "disponivel_kb": disponivel,
        "uso_pct": round(uso, 1),
        "swap_total_kb": swap_total,
        "swap_livre_kb": swap_livre,
        "uso_swap_pct": round(uso_swap, 1),
    }


if __name__ == "__main__":
    print(ler_memoria())