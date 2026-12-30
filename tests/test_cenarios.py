import random
from collections import Counter

from agents.triagem import atribuir_cor
from common.modelos import Cor, FichaDoente
from simulacao.cenarios import PERCENTAGENS, SINTOMAS, Cenario, gerar_doentes, gerar_sinais


def test_a_triagem_da_a_cor_da_gravidade_gerada():
    rng = random.Random(1)
    for gravidade in Cor:
        for sintoma in SINTOMAS[gravidade]:
            for _ in range(500):
                idade = rng.randint(30, 90) if sintoma == "dor_toracica" else rng.randint(0, 90)
                sinais = gerar_sinais(sintoma, gravidade, idade, rng)
                ficha = FichaDoente("doente1", idade, sintoma, sinais, 0)
                assert atribuir_cor(ficha) == gravidade, ficha


def test_as_percentagens_seguem_a_ers():
    n = 20000
    doentes = gerar_doentes(Cenario(n_doentes=n), random.Random(1))
    cores = Counter(atribuir_cor(ficha) for _, ficha in doentes)
    total = sum(PERCENTAGENS.values())
    for cor, percentagem in PERCENTAGENS.items():
        assert abs(100 * cores[cor] / n - 100 * percentagem / total) < 1.5