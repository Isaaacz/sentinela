from unittest.mock import mock_open, patch

import coletor

MEMINFO = """\
MemTotal:        8000000 kB
MemFree:          500000 kB
MemAvailable:    2000000 kB
SwapTotal:       4000000 kB
SwapFree:        3000000 kB
"""


def test_ler_memoria_usa_memavailable():
    with patch("builtins.open", mock_open(read_data=MEMINFO)):
        memoria = coletor.ler_memoria()

    assert memoria["uso_pct"] == 75.0
    assert memoria["uso_swap_pct"] == 25.0
    assert memoria["disponivel_kb"] == 2000000


def test_ler_memoria_sem_swap_nao_divide_por_zero():
    sem_swap = MEMINFO.replace("4000000", "0").replace("3000000", "0")
    with patch("builtins.open", mock_open(read_data=sem_swap)):
        assert coletor.ler_memoria()["uso_swap_pct"] == 0


def test_ler_tempos_cpu_soma_idle_e_iowait():
    stat = "cpu  100 0 50 800 50 0 0 0 0 0\ncpu0 1 2 3 4 5 6 7 8 9 10\n"
    with patch("builtins.open", mock_open(read_data=stat)):
        total, ocioso = coletor.ler_tempos_cpu()

    assert total == 1000
    assert ocioso == 850


def test_ler_cpu_calcula_pela_diferenca():
    leituras = [(1000, 800), (1100, 850)]
    with patch.object(coletor, "ler_tempos_cpu", side_effect=leituras), \
         patch("time.sleep"):
        assert coletor.ler_cpu() == {"cpu_uso_pct": 50.0}
