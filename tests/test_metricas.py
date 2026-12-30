import pytest
from simulacao.metricas import metricas_por_cor, ocupacao, resumir_doentes


def evento(minuto, agente, nome, doente="", detalhe=""):
    return {"minuto": minuto, "agente": agente, "evento": nome, "doente": doente, "detalhe": detalhe}


# d1 = amarelo (espera 20 min e faz raio-X)
# d2 = amarelo (espera 80 min)
# d3 = verde (desiste)
# d4 = verde (piora e é chamado como Laranja)
EVENTOS = [
    evento(0, "doente", "chegada", "d1"),
    evento(0, "triagem", "triado", "d1", "AMARELO AM001 ortopedia"),
    evento(0, "triagem", "triado", "d2", "AMARELO AM002 ortopedia"),
    evento(0, "triagem", "triado", "d3", "VERDE VD003 ortopedia"),
    evento(0, "triagem", "triado", "d4", "VERDE VD004 ortopedia"),
    evento(20, "ortopedia", "chamada", "d1", "AMARELO"),
    evento(30, "ortopedia", "consulta_fim", "d1"),
    evento(30, "exames", "exame_inicio", "d1", "raio_x"),
    evento(40, "triagem", "retriado", "d4", "VERDE > LARANJA LA004"),
    evento(50, "exames", "exame_fim", "d1", "raio_x"),
    evento(50, "ortopedia", "falta_medico", "", "medicos=0"),
    evento(70, "ortopedia", "medico_regressou", "", "medicos=1"),
    evento(80, "ortopedia", "chamada", "d2", "AMARELO"),
    evento(90, "ortopedia", "consulta_fim", "d2"),
    evento(90, "ortopedia", "chamada", "d4", "LARANJA"),
    evento(100, "ortopedia", "consulta_fim", "d4"),
    evento(0, "triagem", "triado", "d5", "LARANJA LA005 ortopedia"),
    evento(100, "ortopedia", "transferido", "d5"),
    evento(100, "doente", "saida_reencaminhado", "d5"),
    evento(100, "doente", "saida_desistencia", "d3"),
]


def test_metricas_por_cor():
    m = metricas_por_cor(resumir_doentes(EVENTOS))
    assert m["AMARELO"]["espera_media"] == 50
    assert m["AMARELO"]["dentro_do_alvo"] == 50
    assert m["VERDE"]["desistiram"] == 50
    assert m["VERDE"]["pioraram"] == 1
    assert m["VERDE"]["espera_media"] is None  # um desistiu e o outro mudou de cor
    assert (m["LARANJA"]["transferidos"], m["LARANJA"]["reencaminhados"]) == (1, 0)
    assert m["AZUL"]["doentes"] == 0


def test_ocupacao():
    o = ocupacao(EVENTOS)
    assert o["ortopedia"] == pytest.approx(100 * 30 / 80)  # 100 min menos 20 sem médico
    assert o["raio_x"] == pytest.approx(20)
    assert o["tac"] == 0