import json

from estado import gravar_estado


def test_grava_o_estado_atomicamente(tmp_path):
    caminho = tmp_path / "sub" / "estado.json"
    gravar_estado({"nota": -0.1, "texto": "memória"}, caminho)

    assert json.loads(caminho.read_text(encoding="utf-8")) == {"nota": -0.1, "texto": "memória"}
    assert not caminho.with_suffix(".tmp").exists()
