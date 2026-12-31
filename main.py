import argparse
import random

import spade

from agents.consultorio import AgenteConsultorio
from agents.doente import AgenteDoente
from agents.exames import AgenteExames
from agents.gestor import AgenteGestor
from agents.incidentes import AgenteIncidentes, sortear_incidentes
from agents.triagem import AgenteTriagem
from common import config, registo
from common.modelos import Especialidade
from simulacao.cenarios import CENARIOS, gerar_doentes

LIMITE_MINUTOS = 1000  # segurança: a simulação para mesmo que alguém fique preso
MINUTOS_ENTRE_VERIFICACOES = 5


async def simular_urgencia(argumentos):
    """Corre uma simulação completa e guarda os eventos num CSV."""
    cenario = CENARIOS[argumentos.cenario]
    agentes_do_hospital = [
        AgenteGestor(pode_atuar=not argumentos.sem_contingencia),
        AgenteExames(),
        *[AgenteConsultorio(especialidade) for especialidade in Especialidade],
        AgenteTriagem(),
    ]
    for agente in agentes_do_hospital:
        await agente.start()

    config.iniciar_relogio()  # só agora, para o arranque dos agentes não contar como tempo simulado
    agente_incidentes = AgenteIncidentes(escolher_incidentes(cenario, argumentos))
    await agente_incidentes.start()

    agentes_doente = await fazer_chegar_doentes(cenario, argumentos.semente)
    await esperar_que_todos_saiam(agentes_doente)

    doentes_presos = [doente for doente in agentes_doente if doente.is_alive()]
    mostrar_resumo(len(agentes_doente), doentes_presos)
    for agente in [*agentes_do_hospital, agente_incidentes, *doentes_presos]:
        await agente.stop()
    registo.guardar(caminho_dos_resultados(argumentos))


def escolher_incidentes(cenario, argumentos) -> list[dict]:
    """Os incidentes do cenário e, se for pedido, outros sorteados."""
    incidentes = list(cenario.incidentes)
    if argumentos.incidentes_aleatorios:
        # gerador à parte: os doentes são os mesmos com e sem incidentes
        gerador_aleatorio = random.Random(f"incidentes{argumentos.semente}")
        incidentes += sortear_incidentes(gerador_aleatorio, incidentes)
    return incidentes


async def fazer_chegar_doentes(cenario, semente: int) -> list[AgenteDoente]:
    agentes_doente = []
    for minutos_ate_chegar, ficha in gerar_doentes(cenario, random.Random(semente)):
        await config.esperar(minutos_ate_chegar)
        agente_doente = AgenteDoente(ficha)
        await agente_doente.start()
        agentes_doente.append(agente_doente)
    return agentes_doente


async def esperar_que_todos_saiam(agentes_doente: list[AgenteDoente]):
    while any(doente.is_alive() for doente in agentes_doente) and config.agora() < LIMITE_MINUTOS:
        await config.esperar(MINUTOS_ENTRE_VERIFICACOES)


def mostrar_resumo(total_de_doentes: int, doentes_presos: list[AgenteDoente]):
    print(f"\n{total_de_doentes - len(doentes_presos)} de {total_de_doentes} doentes saíram do SU.")
    if doentes_presos:
        print(f"Ficaram presos: {[doente.ficha.id for doente in doentes_presos]}")


def caminho_dos_resultados(argumentos) -> str:
    nome_ficheiro = argumentos.cenario
    if argumentos.incidentes_aleatorios:
        nome_ficheiro += "_incidentes"
    if argumentos.sem_contingencia:
        nome_ficheiro += "_sem_contingencia"
    return f"resultados/{nome_ficheiro}.csv"


def ler_argumentos():
    leitor_de_argumentos = argparse.ArgumentParser()
    leitor_de_argumentos.add_argument("--cenario", choices=CENARIOS, default="normal")
    leitor_de_argumentos.add_argument("--semente", type=int, default=1)
    leitor_de_argumentos.add_argument("--sem-contingencia", action="store_true")
    leitor_de_argumentos.add_argument("--incidentes-aleatorios", action="store_true")
    return leitor_de_argumentos.parse_args()


if __name__ == "__main__":
    spade.run(simular_urgencia(ler_argumentos()))