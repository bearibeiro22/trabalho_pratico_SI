""" Responsável pela integração: PESSOA C

Arranca os agentes, faz chegar os doentes e termina quando todos saírem.
python main.py --cenario normal
python main.py --cenario pico --sem-contingencia
"""

import argparse
import random

import spade

from agents.consultorio import AgenteConsultorio
from agents.doente import AgenteDoente
from agents.exames import AgenteExames
from agents.gestor import AgenteGestor
from agents.incidentes import AgenteIncidentes
from agents.triagem import AgenteTriagem
from common import config, registo
from common.modelos import Especialidade
from simulacao.cenarios import CENARIOS, gerar_doentes

LIMITE_MINUTOS = 1000  # segurança: a simulação para mesmo que alguém fique preso


async def main(args):
    cenario = CENARIOS[args.cenario]
    fixos = [
        AgenteGestor(contingencia=not args.sem_contingencia),
        AgenteExames(),
        *[AgenteConsultorio(e) for e in Especialidade],
        AgenteTriagem(),
    ]
    for a in fixos:
        await a.start()

    config.iniciar_relogio()
    incidentes = AgenteIncidentes(cenario.incidentes)
    await incidentes.start()

    doentes = []
    for intervalo, ficha in gerar_doentes(cenario, random.Random(args.semente)):
        await config.esperar(intervalo)
        d = AgenteDoente(ficha)
        await d.start()
        doentes.append(d)

    while any(d.is_alive() for d in doentes) and config.agora() < LIMITE_MINUTOS:
        await config.esperar(5)

    presos = [d.ficha.id for d in doentes if d.is_alive()]
    print(f"\n{len(doentes) - len(presos)} de {len(doentes)} doentes saíram do SU.", end=" ")
    print(f"Ficaram presos: {presos}" if presos else "")
    for a in [*fixos, incidentes, *[d for d in doentes if d.is_alive()]]:
        await a.stop()

    sufixo = "_sem_contingencia" if args.sem_contingencia else ""
    registo.guardar(f"resultados/{args.cenario}{sufixo}.csv")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cenario", choices=CENARIOS, default="normal")
    p.add_argument("--semente", type=int, default=1)
    p.add_argument("--sem-contingencia", action="store_true")
    argumentos = p.parse_args()
    spade.run(main(argumentos), embedded_xmpp_server=(config.SERVIDOR == "localhost"))