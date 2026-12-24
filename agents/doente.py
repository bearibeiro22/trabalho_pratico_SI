""" Responsável: PESSOA A

Já faz: chega, pede triagem, espera pela chamada, sai com alta.
TODO A1: transformar em FSMBehaviour (chegada, espera, consulta, exame, saída).
TODO A2: PeriodicBehaviour que pode agravar os sinais vitais durante a espera
         e envia REQUEST/RETRIAGEM à Triagem.
TODO A3: desistir após espera excessiva (CANCEL/DESISTENCIA ao consultório).
"""

from spade.agent import Agent
from spade.behaviour import CyclicBehaviour, OneShotBehaviour

from common import config
from common.mensagens import Perf, Tipo, criar, ler
from common.modelos import FichaDoente
from common.registo import registar


class AgenteDoente(Agent):
    def __init__(self, ficha: FichaDoente):
        super().__init__(config.jid(ficha.id), config.PASSWORD)
        self.ficha = ficha

    async def setup(self):
        self.add_behaviour(self.Receber())
        self.add_behaviour(self.Chegar())

    class Chegar(OneShotBehaviour):
        async def run(self):
            f = self.agent.ficha
            f.hora_chegada = config.agora()
            registar("doente", "chegada", f.id, f.sintoma)
            await self.send(criar(config.TRIAGEM, Perf.REQUEST, Tipo.TRIAGEM, f.para_dict(), f.id))

    class Receber(CyclicBehaviour):
        async def run(self):
            msg = await self.receive(timeout=1)
            if not msg:
                return
            _, tipo, dados = ler(msg)
            if tipo == Tipo.TRIAGEM:
                self.agent.ficha = FichaDoente.de_dict(dados)
            elif tipo == Tipo.CHAMADA:
                pass  # TODO A1: mudar de estado, deixa de poder desistir
            elif tipo in (Tipo.ALTA, Tipo.REENCAMINHADO):
                registar("doente", f"saida_{tipo.value}", self.agent.ficha.id)
                await self.agent.stop()
