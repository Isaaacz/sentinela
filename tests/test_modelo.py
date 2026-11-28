import numpy as np

import modelo
from modelo import faixas_normais, treinar


def test_cada_arvore_ve_o_historico_inteiro():
    X = np.random.default_rng(0).normal(size=(500, 3))
    assert treinar(X).max_samples_ == 500


def test_amostras_por_arvore_tem_teto(monkeypatch):
    monkeypatch.setattr(modelo, "MAX_AMOSTRAS_ARVORE", 100)
    X = np.random.default_rng(0).normal(size=(500, 3))
    assert treinar(X).max_samples_ == 100


def test_faixas_normais_por_feature():
    X = np.column_stack([np.arange(101.0), np.zeros(101), np.full(101, 5.0)])
    faixas = faixas_normais(X)
    assert faixas["uso_pct"] == [1.0, 50.0, 99.0]
    assert faixas["saldo_30"] == [0.0, 0.0, 0.0]
    assert faixas["cpu_media"] == [5.0, 5.0, 5.0]
