""" Faz 3 testes rápidos à base comum"""

from common.mensagens import Perf, Tipo, criar, filtro, ler
from common.modelos import Cor, Especialidade, Exame, FichaDoente, SinaisVitais


def ficha():
    return FichaDoente(
        id="doente1",
        idade=40,
        sintoma="trauma",
        sinais=SinaisVitais(90, 97, 36.8, 6),
        hora_chegada=3.5,
        cor=Cor.AMARELO,
        senha="AM001",
        especialidade=Especialidade.ORTOPEDIA,
        exames_feitos=[Exame.RAIO_X],
    )


def test_ficha_sobrevive_a_viagem_na_mensagem():
    msg = criar("x@localhost", Perf.REQUEST, Tipo.ENTRADA_FILA, ficha().para_dict(), "doente1")
    perf, tipo, dados = ler(msg)
    assert (perf, tipo) == (Perf.REQUEST, Tipo.ENTRADA_FILA)
    assert FichaDoente.de_dict(dados) == ficha()


def test_filtro_so_aceita_o_tipo_certo():
    msg = criar("x@localhost", Perf.CFP, Tipo.CEDER_MEDICO, {})
    assert filtro(Tipo.CEDER_MEDICO, Perf.CFP).match(msg)
    assert not filtro(Tipo.EXAME).match(msg)


def test_vermelho_vem_antes_de_azul():
    assert min(Cor.AZUL, Cor.VERMELHO) == Cor.VERMELHO
