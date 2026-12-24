""" Responsável: PESSOA B

Já faz: aceita pedidos, uma fila prioritária por sala, devolve o resultado.
TODO B6: tratar AVARIA: a sala fica indisponível durante `duracao` minutos,
         novos pedidos recebem REFUSE e decide-se o que fazer aos que já esperavam.
TODO B7: enviar INFORM/ESTADO ao Gestor (como faz o Consultório).
"""

from spade.agent import Agent
from spade.behaviour import CyclicBehaviour, OneShotBehaviour

from common import config
from common.mensagens import Perf, Tipo, criar, ler
from common.modelos import Exame
from common.registo import registar


class AgenteExames(Agent):
    def __init__(self):
        super().__init__(config.EXAMES, config.PASSWORD)
        self.filas: dict[Exame, list[dict]] = {e: [] for e in Exame}
        self.ocupada: dict[Exame, bool] = {e: False for e in Exame}

    async def setup(self):
        self.add_behaviour(self.Receber())

    def iniciar_proximo(self, exame: Exame):
        if self.filas[exame] and not self.ocupada[exame]:
            pedido = min(self.filas[exame], key=lambda p: (p["cor"], p["hora"]))
            self.filas[exame].remove(pedido)
            self.ocupada[exame] = True
            self.add_behaviour(self.Realizar(exame, pedido))

    class Receber(CyclicBehaviour):
        async def run(self):
            msg = await self.receive(timeout=1)
            if not msg:
                return
            perf, tipo, dados = ler(msg)
            if tipo == Tipo.EXAME and perf == Perf.REQUEST:
                exame = Exame(dados["exame"])
                medico = str(msg.sender.bare)
                await self.send(criar(medico, Perf.AGREE, Tipo.EXAME, dados, msg.thread))
                pedido = {**dados, "medico": medico, "hora": config.agora()}
                self.agent.filas[exame].append(pedido)
                self.agent.iniciar_proximo(exame)
            else:
                registar("exames", "por_implementar", detalhe=f"{perf.value}/{tipo.value}")

    class Realizar(OneShotBehaviour):
        def __init__(self, exame: Exame, pedido: dict):
            super().__init__()
            self.exame, self.pedido = exame, pedido

        async def run(self):
            p = self.pedido
            registar("exames", "exame_inicio", p["doente"], self.exame.value)
            await config.esperar(config.T_DESLOCACAO + config.T_EXAME[self.exame])
            registar("exames", "exame_fim", p["doente"], self.exame.value)
            dados = {"doente": p["doente"], "exame": self.exame.value, "resultado": "ok"}
            await self.send(criar(p["medico"], Perf.INFORM, Tipo.EXAME, dados, p["doente"]))
            self.agent.ocupada[self.exame] = False
            self.agent.iniciar_proximo(self.exame)
