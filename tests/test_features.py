import sqlite3
import time

import pytest

from banco import criar_tabela, salvar_amostra
from features import JANELA, features_atuais


@pytest.fixture
def conn():
    conexao = sqlite3.connect(":memory:")
    criar_tabela(conexao)
    yield conexao
    conexao.close()


def inserir(conn, rams, fim=None, passo=10, cpu=2.0):
    fim = int(time.time()) if fim is None else fim
    inicio = fim - passo * (len(rams) - 1)
    for i, ram in enumerate(rams):
        salvar_amostra(conn, {
            "timestamp": inicio + i * passo,
            "total_kb": 8000000,
            "disponivel_kb": 2000000,
            "uso_pct": ram,
            "swap_total_kb": 4000000,
            "swap_livre_kb": 3000000,
            "uso_swap_pct": 25.0,
            "cpu_uso_pct": cpu,
        })


def test_banco_vazio_nao_tem_features(conn):
    assert features_atuais(conn) is None


def test_ram_subindo_sem_parar_da_saldo_maximo(conn):
    inserir(conn, [70 + i * 0.5 for i in range(JANELA)])
    _, cpu, ram, swap, saldo, cpu_media = features_atuais(conn)

    assert saldo == JANELA - 1
    assert ram == 70 + (JANELA - 1) * 0.5
    assert cpu_media == pytest.approx(2.0)


def test_ram_oscilando_da_saldo_perto_de_zero(conn):
    inserir(conn, [70, 71] * (JANELA // 2))
    assert features_atuais(conn)[4] in (-1, 0, 1)


def test_janela_incompleta_nao_tem_features(conn):
    inserir(conn, [70.0] * (JANELA - 1))
    assert features_atuais(conn) is None


def test_amostra_antiga_nao_conta_como_atual(conn):
    inserir(conn, [70.0] * JANELA, fim=int(time.time()) - 120)
    assert features_atuais(conn) is None


def test_janela_que_atravessa_buraco_e_descartada(conn):
    agora = int(time.time())
    inserir(conn, [70.0] * 10, fim=agora - 3600)
    inserir(conn, [70.0] * (JANELA - 10), fim=agora)
    assert features_atuais(conn) is None
