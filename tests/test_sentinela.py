from unittest.mock import patch

import sqlite3
import time

import pytest

import sentinela
from sentinela import (COOLDOWN_SEG, RETREINO_SEG, RETREINO_SEM_DETECTOR_SEG, deve_alertar, explicar,
                       fora_do_normal, mensagem, periodo_preservado, podar_antigas, precisa_treinar,
                       retreinar, verificar)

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


FAIXAS = {"uso_pct": [35.2, 71.0, 84.7], "saldo_30": [-12.0, -3.0, 6.0], "cpu_media": [0.73, 3.77, 78.07]}


def test_fora_do_normal_ordena_pelo_mais_distante():
    fora = fora_do_normal((1000, 2.0, 92.4, 15.4, 15, 1.5), FAIXAS)
    assert [(nome, lado) for nome, _, _, lado in fora] == [("saldo_30", "acima"), ("uso_pct", "acima")]


def test_explicar_diz_o_que_fugiu_e_por_quanto():
    titulo, texto = explicar((1000, 2.0, 93.0, 10.0, 4, 3.0), FAIXAS)
    assert titulo == "Sentinela: RAM acima do seu normal"
    assert texto.splitlines()[0] == "RAM em 93.0% (seu normal vai até 84.7%)"
    assert texto.splitlines()[-1] == mensagem((1000, 2.0, 93.0, 10.0, 4, 3.0))


def test_explicar_memoria_subindo_vem_primeiro_quando_e_o_mais_estranho():
    titulo, texto = explicar((1000, 2.0, 92.4, 15.4, 15, 1.5), FAIXAS)
    assert titulo == "Sentinela: memória subindo sem parar"
    assert texto.splitlines()[:2] == [
        "subiu 15 vezes mais do que desceu em 5 min (seu normal vai até 6)",
        "RAM em 92.4% (seu normal vai até 84.7%)",
    ]


def test_explicar_valor_abaixo_da_faixa():
    titulo, texto = explicar((1000, 2.0, 60.0, 5.0, -20, 1.0), FAIXAS)
    assert titulo == "Sentinela: memória caindo sem parar"
    assert texto.splitlines()[0] == "desceu 20 vezes mais do que subiu em 5 min (seu normal vai até 12)"


def test_explicar_combinacao_incomum_quando_tudo_esta_na_faixa():
    titulo, texto = explicar((1000, 2.0, 80.0, 10.0, 2, 3.0), FAIXAS)
    assert titulo == "Sentinela: combinação incomum"
    assert "juntos" in texto


def test_explicar_sem_faixas_mantem_o_aviso_antigo():
    assert explicar(LINHA_VAZAMENTO, {}) == ("Sentinela: memória fora do padrão", mensagem(LINHA_VAZAMENTO))


def test_verificar_manda_o_aviso_explicado():
    with patch.object(sentinela, "features_atuais", return_value=LINHA_VAZAMENTO), \
         patch.object(sentinela, "alertar") as alertar, \
         patch("time.time", return_value=5000):
        historico, ultimo = [], 0
        for _ in range(6):
            ultimo, _ = verificar(None, ModeloFalso(-1), historico, ultimo, faixas=FAIXAS)

    titulo, texto = alertar.call_args.args
    assert titulo == "Sentinela: memória subindo sem parar"
    assert "RAM em 84.8% (seu normal vai até 84.7%)" in texto


def test_retreina_uma_vez_por_dia_com_detector():
    assert precisa_treinar(True, treinado_em=0, agora=RETREINO_SEG - 1) is False
    assert precisa_treinar(True, treinado_em=0, agora=RETREINO_SEG) is True


def test_sem_detector_tenta_de_novo_logo():
    assert precisa_treinar(False, treinado_em=0, agora=RETREINO_SEM_DETECTOR_SEG - 1) is False
    assert precisa_treinar(False, treinado_em=0, agora=RETREINO_SEM_DETECTOR_SEG) is True


def test_retreinar_troca_pelo_detector_novo():
    novo = (ModeloFalso(1), 900, FAIXAS)
    with patch.object(sentinela, "treinar_detector", return_value=novo):
        assert retreinar((ModeloFalso(1), 400, {})) == novo


def test_retreinar_liga_a_deteccao_quando_chegam_amostras():
    novo = (ModeloFalso(1), 300, FAIXAS)
    with patch.object(sentinela, "treinar_detector", return_value=novo):
        assert retreinar((None, 250, {})) == novo


def test_retreinar_mantem_o_atual_se_falhar():
    atual = (ModeloFalso(1), 400, FAIXAS)
    with patch.object(sentinela, "treinar_detector", side_effect=RuntimeError("database is locked")):
        assert retreinar(atual) == atual


def test_retreinar_nao_perde_o_detector_por_falta_de_amostras():
    atual = (ModeloFalso(1), 400, FAIXAS)
    with patch.object(sentinela, "treinar_detector", return_value=(None, 120, {})):
        assert retreinar(atual) == atual


def test_periodo_preservado_cobre_o_vazamento_e_a_janela_antes():
    inicio, fim = periodo_preservado()
    comeco_vazamento = time.mktime(time.strptime("2026-11-20 20:05", "%Y-%m-%d %H:%M"))
    fim_vazamento = time.mktime(time.strptime("2026-11-20 20:25", "%Y-%m-%d %H:%M"))
    assert inicio <= comeco_vazamento - 300   # as 30 amostras (5 min) que a primeira feature usa
    assert fim >= fim_vazamento + 50          # o minuto 20:25 inteiro


def test_podar_antigas_mantem_o_vazamento_e_os_ultimos_30_dias():
    conn = sqlite3.connect(":memory:")
    sentinela.criar_tabela(conn)
    inicio, fim = periodo_preservado()
    agora = fim + 90 * 86400
    for ts in [inicio - 86400, inicio, fim, fim + 86400, agora - 29 * 86400, agora]:
        sentinela.salvar_amostra(conn, {
            "timestamp": ts, "total_kb": 1, "disponivel_kb": 1, "uso_pct": 1.0,
            "swap_total_kb": 1, "swap_livre_kb": 1, "uso_swap_pct": 1.0, "cpu_uso_pct": 1.0,
        })
    assert podar_antigas(conn, agora) == 2
    restantes = [ts for (ts,) in conn.execute("SELECT timestamp FROM amostras ORDER BY timestamp")]
    assert restantes == [inicio, fim, agora - 29 * 86400, agora]


def test_podar_antigas_com_banco_ocupado_tenta_depois():
    with patch.object(sentinela, "podar", side_effect=sqlite3.OperationalError("database is locked")):
        assert podar_antigas(None, time.time()) == 0
