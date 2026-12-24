""" Responsável: PESSOA C

Já faz: recebe e guarda o último estado de cada consultório.
TODO C1: PeriodicBehaviour que calcula ocupação global, espera média por cor e saturação.
TODO C2: sobrecarga: enviar REQUEST/CONTINGENCIA à Triagem, e desativar
         quando a situação normaliza (usar limiares diferentes para ligar e desligar).
TODO C3: Contract Net para reforçar um consultório: CFP aos outros, recolher
         PROPOSE/REFUSE até um prazo, ACCEPT ao melhor e REJECT aos restantes.
TODO C4: greve: serviços mínimos, com a mesma mensagem CONTINGENCIA (outras cores e motivo).
TODO C6: integração em main.py e correr todas as simulações finais.
Tudo isto só deve atuar se `self.contingencia` for True (para comparar com e sem).
"""

from spade.agent import Agent
from spade.behaviour import CyclicBehaviour

from common import config
from common.mensagens import Tipo, ler
from common.registo import registar


class AgenteGestor(Agent):
    def __init__(self, contingencia: bool = True):
        super().__init__(config.GESTOR, config.PASSWORD)
        self.contingencia = contingencia
        self.estados: dict[str, dict] = {}

    async def setup(self):
        self.add_behaviour(self.Receber())

    class Receber(CyclicBehaviour):
        async def run(self):
            msg = await self.receive(timeout=1)
            if not msg:
                return
            perf, tipo, dados = ler(msg)
            if tipo == Tipo.ESTADO:
                self.agent.estados[dados["origem"]] = dados
            else:
                registar("gestor", "por_implementar", detalhe=f"{perf.value}/{tipo.value}")
