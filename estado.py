import json
import os
from pathlib import Path


def caminho_estado():
    if "SENTINELA_ESTADO" in os.environ:
        return Path(os.environ["SENTINELA_ESTADO"])
    cache = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(cache) / "sentinela" / "estado.json"


def gravar_estado(estado, caminho=None):
    caminho = Path(caminho or caminho_estado())
    try:
        caminho.parent.mkdir(parents=True, exist_ok=True)
        temporario = caminho.with_suffix(".tmp")
        temporario.write_text(json.dumps(estado, ensure_ascii=False), encoding="utf-8")
        os.replace(temporario, caminho)
    except OSError:
        pass
