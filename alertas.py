import shutil
import subprocess


def alertar(titulo, mensagem):
    if shutil.which("notch"):
        comando = ["notch", "warn", titulo, mensagem]
    elif shutil.which("notify-send"):
        comando = ["notify-send", "-u", "critical", "-a", "Sentinela", titulo, mensagem]
    else:
        print(f"[ALERTA] {titulo}: {mensagem}")
        return
    subprocess.run(comando, check=False)


if __name__ == "__main__":
    alertar("Sentinela", "Teste de alerta")
