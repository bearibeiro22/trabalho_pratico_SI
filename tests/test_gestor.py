import pytest
import spade
from spade.agent import Agent
from spade.behaviour import CyclicBehaviour, OneShotBehaviour

from agents.gestor import (
    DURACAO_DA_CEDENCIA,
    AgenteGestor,
    calcular_indicadores,
    calcular_saturacao,
    deve_haver_contingencia,
    escolher_melhor_proposta,
)
from common import config
from common.mensagens import Perf, Tipo, criar, ler
from common.modelos import Cor


def criar_estado(nome_consultorio, doentes_em_fila, medicos=1, ocupados=1):
    return {"origem": nome_consultorio, "medicos": medicos, "ocupados": ocupados, "fila": doentes_em_fila}


def criar_fila(numero_de_doentes):
    return [{"cor": Cor.AMARELO, "chegada": 0} for _ in range(numero_de_doentes)]


def test_indicadores():
    fila = [{"cor": 2, "chegada": 10}, {"cor": 2, "chegada": 20}, {"cor": 4, "chegada": 0}]
    estados = {
        "ortopedia": criar_estado("ortopedia", fila, medicos=2, ocupados=1),
        "pediatria": criar_estado("pediatria", []),
    }
    indicadores = calcular_indicadores(estados, minuto_atual=30)
    assert indicadores["taxa_ocupacao"] == 2 / 3
    assert indicadores["saturacao_global"] == 1
    assert indicadores["espera_media_por_cor"] == {Cor.LARANJA: 15, Cor.VERDE: 30}
    assert indicadores["saturacao_por_consultorio"] == {"ortopedia": 1.5, "pediatria": 0}


def test_saturacao_sem_medicos():
    assert calcular_saturacao(0, 0) == 0
    assert calcular_saturacao(1, 0) == float("inf")


def test_contingencia_liga_e_desliga_em_limiares_diferentes():
    assert not deve_haver_contingencia(1.5, contingencia_ligada=False)
    assert deve_haver_contingencia(2, contingencia_ligada=False)
    assert deve_haver_contingencia(1.5, contingencia_ligada=True)
    assert not deve_haver_contingencia(1, contingencia_ligada=True)


def test_escolher_melhor_proposta():
    assert escolher_melhor_proposta({"ortopedia": 2, "pediatria": 0}, fila_de_quem_pede=5) == "pediatria"
    assert escolher_melhor_proposta({"ortopedia": 5}, fila_de_quem_pede=5) is None  # ceder não ajudava
    assert escolher_melhor_proposta({}, fila_de_quem_pede=5) is None


# --- protocolos completos, com consultórios e triagem simulados (o Openfire tem de estar aberto) ---

NAO_RESPONDE = "nao_responde"


class AgenteSimulado(Agent):
    """Guarda o que recebe. Ao CFP responde com o seu custo, recusa (None) ou não responde."""

    def __init__(self, nome, custo=NAO_RESPONDE, atraso=0):
        super().__init__(config.jid(nome), config.PASSWORD)
        self.custo, self.atraso = custo, atraso
        self.mensagens_recebidas = []

    async def setup(self):
        self.add_behaviour(ComportamentoResponderAoGestor())


class ComportamentoResponderAoGestor(CyclicBehaviour):
    async def run(self):
        mensagem = await self.receive(timeout=1)
        if not mensagem:
            return
        performative, tipo, dados = ler(mensagem)
        custo = self.agent.custo
        self.agent.mensagens_recebidas.append((performative, tipo, dados))
        if performative == Perf.CFP and custo != NAO_RESPONDE:
            await config.esperar(self.agent.atraso)
            resposta = Perf.REFUSE if custo is None else Perf.PROPOSE
            await self.send(criar(config.GESTOR, resposta, Tipo.CEDER_MEDICO, {"custo": custo}, mensagem.thread))


class ComportamentoAvisarGreve(OneShotBehaviour):
    def __init__(self, duracao):
        super().__init__()
        self.duracao = duracao

    async def run(self):
        await self.send(criar(config.GESTOR, Perf.INFORM, Tipo.GREVE, {"duracao": self.duracao}))


async def simular_gestor(consultorios, doentes_em_fila, minutos, duracao_da_greve=None, pode_atuar=True):
    """Corre o Gestor com medicina_interna cheia. Devolve as mensagens que cada agente recebeu."""
    gestor = AgenteGestor(pode_atuar)
    agentes = [AgenteSimulado("triagem"), *consultorios]
    for agente in agentes:
        await agente.start()
    gestor.estado_por_consultorio["medicina_interna"] = criar_estado(
        "medicina_interna", criar_fila(doentes_em_fila)
    )
    for consultorio in consultorios:
        nome = consultorio.jid.local
        gestor.estado_por_consultorio[nome] = criar_estado(nome, [])
    config.iniciar_relogio()
    await gestor.start()
    if duracao_da_greve:
        gestor.add_behaviour(ComportamentoAvisarGreve(duracao_da_greve))
    await config.esperar(minutos)
    for agente in [gestor, *agentes]:
        await agente.stop()
    return {agente.jid.local: agente.mensagens_recebidas for agente in agentes}


@pytest.fixture(scope="module")
def mensagens_por_simulacao():
    """Corre as simulações uma só vez e guarda as mensagens, para os testes as verificarem."""
    resultados = {}

    async def correr_simulacoes():
        resultados["duas_propostas"] = await simular_gestor(
            [AgenteSimulado("ortopedia", custo=2), AgenteSimulado("pediatria", custo=0)],
            doentes_em_fila=6,
            minutos=15,
        )
        resultados["todos_recusam"] = await simular_gestor(
            [AgenteSimulado("ortopedia", custo=None), AgenteSimulado("pediatria", custo=None)],
            doentes_em_fila=6,
            minutos=15,
        )
        resultados["proposta_atrasada"] = await simular_gestor(
            [AgenteSimulado("ortopedia", custo=0, atraso=6), AgenteSimulado("pediatria")],
            doentes_em_fila=6,
            minutos=15,
        )
        # 9 doentes para 3 médicos: há sobrecarga, e a greve acaba antes dela
        resultados["greve_e_sobrecarga"] = await simular_gestor(
            [AgenteSimulado("ortopedia"), AgenteSimulado("pediatria")],
            doentes_em_fila=9,
            minutos=25,
            duracao_da_greve=12,
        )
        resultados["sem_contingencia"] = await simular_gestor(
            [AgenteSimulado("ortopedia", custo=0)],
            doentes_em_fila=9,
            minutos=15,
            duracao_da_greve=5,
            pode_atuar=False,
        )

    spade.run(correr_simulacoes())
    return resultados


def performatives_da_negociacao(mensagens):
    return [performative for performative, tipo, _ in mensagens if tipo == Tipo.CEDER_MEDICO]


def test_aceita_a_melhor_proposta_e_rejeita_a_outra(mensagens_por_simulacao):
    mensagens = mensagens_por_simulacao["duas_propostas"]
    assert performatives_da_negociacao(mensagens["ortopedia"]) == [Perf.CFP, Perf.REJECT]
    assert performatives_da_negociacao(mensagens["pediatria"]) == [Perf.CFP, Perf.ACCEPT]
    _, _, dados_da_aceitacao = mensagens["pediatria"][-1]
    assert dados_da_aceitacao == {"para": "medicina_interna", "duracao": DURACAO_DA_CEDENCIA}


def test_se_todos_recusam_ninguem_e_aceite(mensagens_por_simulacao):
    mensagens = mensagens_por_simulacao["todos_recusam"]
    assert performatives_da_negociacao(mensagens["ortopedia"]) == [Perf.CFP]
    assert performatives_da_negociacao(mensagens["pediatria"]) == [Perf.CFP]


def test_proposta_atrasada_e_rejeitada_e_quem_nao_responde_nao_bloqueia(mensagens_por_simulacao):
    mensagens = mensagens_por_simulacao["proposta_atrasada"]
    assert performatives_da_negociacao(mensagens["ortopedia"]) == [Perf.CFP, Perf.REJECT]
    assert performatives_da_negociacao(mensagens["pediatria"]) == [Perf.CFP]


def test_greve_e_sobrecarga_juntam_as_cores(mensagens_por_simulacao):
    mensagens = mensagens_por_simulacao["greve_e_sobrecarga"]["triagem"]
    avisos = [dados for _, tipo, dados in mensagens if tipo == Tipo.CONTINGENCIA]
    assert {"ativa": True, "cores": [4, 5], "motivo": "greve+sobrecarga"} in avisos
    assert avisos[-1] == {"ativa": True, "cores": [4, 5], "motivo": "sobrecarga"}


def test_sem_contingencia_o_gestor_nao_envia_nada(mensagens_por_simulacao):
    assert mensagens_por_simulacao["sem_contingencia"] == {"triagem": [], "ortopedia": []}
