from unittest.mock import patch

import pytest

import sentinela
from sentinela import COOLDOWN_SEG, deve_alertar, mensagem, verificar

LINHA_VAZAMENTO = (1000, 2.0, 84.8, 15.4, 15, 1.5)


@pytest.mark.parametrize("anomalias, esperado", [
    (6, True),
    (5, True),
    (4, False),
    (0, False),
])
def test_alerta_so_com_anomalia_persistente(anomalias, esperado):
    historico = [True] * anomalias + [False] * (6 - anomalias)
    assert deve_alertar(historico, ultimo_alerta=0, agora=1000) is esperado


def test_nao_alerta_com_pisca_pisca():
    historico = [True, False, True, False, True, False]
    assert deve_alertar(historico, ultimo_alerta=0, agora=1000) is False


def test_nao_alerta_antes_de_encher_o_historico():
    assert deve_alertar([True] * 5, ultimo_alerta=0, agora=1000) is False


def test_respeita_cooldown():
    historico = [True] * 6
    assert deve_alertar(historico, ultimo_alerta=940, agora=1000) is False
    assert deve_alertar(historico, ultimo_alerta=1000 - COOLDOWN_SEG, agora=1000) is True


def test_mensagem_descreve_a_memoria():
    texto = mensagem(LINHA_VAZAMENTO)
    assert texto == "RAM 84.8% · swap 15.4% · saldo +15 em 5 min · CPU média 1.5%"


class ModeloFalso:
    def __init__(self, resposta):
        self.resposta = resposta

    def predict(self, X):
        return [self.resposta]


def test_verificar_alerta_uma_vez_durante_vazamento():
    historico = []
    with patch.object(sentinela, "features_atuais", return_value=LINHA_VAZAMENTO), \
         patch.object(sentinela, "alertar") as alertar, \
         patch("time.time", return_value=5000):
        ultimo = 0
        for _ in range(10):
            ultimo, aviso = verificar(None, ModeloFalso(-1), historico, ultimo)

    assert alertar.call_count == 1
    assert ultimo == 5000
    assert "anomalia" in aviso


def test_verificar_sem_features_zera_o_historico():
    historico = [True] * 5
    with patch.object(sentinela, "features_atuais", return_value=None), \
         patch.object(sentinela, "alertar") as alertar:
        verificar(None, ModeloFalso(-1), historico, 0)

    assert historico == []
    alertar.assert_not_called()


class ModeloComNota(ModeloFalso):
    def decision_function(self, X):
        return [-0.08]


def test_verificar_preenche_o_relatorio():
    relatorio = {}
    with patch.object(sentinela, "features_atuais", return_value=LINHA_VAZAMENTO), \
         patch.object(sentinela, "alertar"):
        verificar(None, ModeloComNota(-1), [], 0, relatorio)

    assert relatorio["anomalia"] is True
    assert relatorio["nota"] == -0.08
    assert relatorio["features"] == {"uso_pct": 84.8, "saldo_30": 15, "cpu_media": 1.5}
