import random

from agents.incidentes import PROBABILIDADE_POR_HORA, afetam_o_mesmo_ao_mesmo_tempo, sortear_incidentes


def test_a_mesma_semente_da_os_mesmos_incidentes():
    for semente in range(50):
        assert sortear_incidentes(random.Random(semente), []) == sortear_incidentes(random.Random(semente), [])


def test_o_mesmo_recurso_nao_falha_duas_vezes_ao_mesmo_tempo(monkeypatch):
    for tipo in PROBABILIDADE_POR_HORA:
        monkeypatch.setitem(PROBABILIDADE_POR_HORA, tipo, 1)  # acontece tudo em todas as horas
    for semente in range(50):
        incidentes = sortear_incidentes(random.Random(semente), [])
        assert incidentes
        for posicao, incidente in enumerate(incidentes):
            for outro in incidentes[posicao + 1 :]:
                assert not afetam_o_mesmo_ao_mesmo_tempo(incidente, outro)
