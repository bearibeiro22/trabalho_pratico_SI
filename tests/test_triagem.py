import pytest

from agents.triagem import atribuir_cor
from common.modelos import Cor, FichaDoente, SinaisVitais


@pytest.mark.parametrize(
    "idade, sintoma, fc, spo2, temperatura, dor, esperada",
    [
        (40, "tosse", 80, 84, 36.5, 0, Cor.VERMELHO),
        (40, "tosse", 80, 91, 36.5, 0, Cor.LARANJA),
        (40, "tosse", 80, 94, 36.5, 0, Cor.AMARELO),
        (40, "tosse", 80, 95, 36.5, 0, Cor.AZUL),
        (40, "trauma", 80, 98, 36.5, 8, Cor.LARANJA),
        (40, "trauma", 80, 98, 36.5, 5, Cor.AMARELO),
        (40, "trauma", 80, 98, 36.5, 1, Cor.VERDE),
        (40, "dor_toracica", 80, 98, 36.5, 2, Cor.LARANJA),
        (40, "febre", 80, 98, 41.0, 0, Cor.LARANJA),
        (40, "febre", 80, 98, 38.5, 0, Cor.AMARELO),
        (40, "febre", 80, 98, 37.5, 0, Cor.VERDE),
        (5, "febre", 80, 98, 38.5, 0, Cor.LARANJA),
        (5, "tosse", 140, 98, 36.5, 0, Cor.AMARELO),
        (40, "tosse", 140, 98, 36.5, 0, Cor.AZUL),
    ],
)
def test_atribuir_cor(idade, sintoma, fc, spo2, temperatura, dor, esperada):
    sinais = SinaisVitais(fc, spo2, temperatura, dor)
    assert atribuir_cor(FichaDoente("doente1", idade, sintoma, sinais, 0)) == esperada