import sqlite3

import pytest

from banco import criar_tabela, podar, salvar_amostra


@pytest.fixture
def conn():
    conexao = sqlite3.connect(":memory:")
    criar_tabela(conexao)
    yield conexao
    conexao.close()


def inserir(conn, timestamps):
    for ts in timestamps:
        salvar_amostra(conn, {
            "timestamp": ts, "total_kb": 8000000, "disponivel_kb": 2000000, "uso_pct": 75.0,
            "swap_total_kb": 4000000, "swap_livre_kb": 3000000, "uso_swap_pct": 25.0, "cpu_uso_pct": 2.0,
        })


def restantes(conn):
    return [ts for (ts,) in conn.execute("SELECT timestamp FROM amostras ORDER BY timestamp")]


def test_podar_apaga_so_o_que_e_antigo(conn):
    inserir(conn, [100, 200, 300, 400])
    assert podar(conn, antes_de=300) == 2
    assert restantes(conn) == [300, 400]


def test_podar_preserva_os_intervalos_pedidos(conn):
    inserir(conn, [100, 150, 200, 250, 300, 400])
    assert podar(conn, antes_de=350, preservar=[(150, 250)]) == 2
    assert restantes(conn) == [150, 200, 250, 400]


def test_podar_sem_nada_antigo_nao_apaga(conn):
    inserir(conn, [500, 600])
    assert podar(conn, antes_de=100) == 0
    assert restantes(conn) == [500, 600]
