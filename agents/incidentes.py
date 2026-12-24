""" Responsável: PESSOA C

Já faz: envia os incidentes definidos no cenário, no minuto marcado.
TODO C5: incidentes aleatórios (probabilidade por hora), com semente fixa para repetir resultados.
"""

from spade.agent import Agent
from spade.behaviour import OneShotBehaviour

from common import config
from common.mensagens import Perf, Tipo, criar
from common.registo import registar


class AgenteIncidentes(Agent):
    def __init__(self, incidentes: list[dict]):
        super().__init__(config.INCIDENTES, config.PASSWORD)
        self.incidentes = incidentes

    async def setup(self):
        for i in self.incidentes:
            self.add_behaviour(self.Provocar(i))

    class Provocar(OneShotBehaviour):
        def __init__(self, incidente: dict):
            super().__init__()
            self.incidente = incidente

        async def run(self):
            i = self.incidente
            await config.esperar(i["minuto"])
            registar("incidentes", i["tipo"].value, detalhe=str(i["dados"]))
            await self.send(criar(i["para"], Perf.INFORM, Tipo(i["tipo"]), i["dados"]))
