""" Responsável: PESSOA B

Já faz: aceita pedidos, uma fila prioritária por sala, devolve o resultado.
"""

from spade.agent import Agent
from spade.behaviour import CyclicBehaviour, OneShotBehaviour, PeriodicBehaviour

from common import config
from common.mensagens import Perf, Tipo, criar, ler
from common.modelos import Exame
from common.registo import registar


class AgenteExames(Agent):
    def __init__(self):
        super().__init__(config.EXAMES, config.PASSWORD)
        self.filas: dict[Exame, list[dict]] = {e: [] for e in Exame}
        self.ocupada: dict[Exame, bool] = {e: False for e in Exame}
        self.avariadas: set[Exame] = set()

    async def setup(self):
        self.add_behaviour(self.Receber())
        self.add_behaviour(self.EnviarEstado(period=config.T_ENTRE_ESTADOS * config.SEGUNDOS_POR_MINUTO))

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
            if perf == Perf.INFORM and tipo == Tipo.AVARIA:
                ag = self.agent
                exame = Exame(dados["exame"])
                ag.avariadas.add(exame)
                registar("exames", "avaria", detalhe=exame.value)
                for pedido in ag.filas[exame]:
                    await self.send(criar(pedido["medico"], Perf.REFUSE, Tipo.EXAME, pedido, pedido["doente"]))
                ag.filas[exame] = []
                ag.add_behaviour(ag.Reparar(exame, dados["duracao"]))
            elif tipo == Tipo.EXAME and perf == Perf.REQUEST and Exame(dados["exame"]) in self.agent.avariadas:
                await self.send(criar(str(msg.sender.bare), Perf.REFUSE, Tipo.EXAME, dados, msg.thread))
            elif tipo == Tipo.EXAME and perf == Perf.REQUEST:
                exame = Exame(dados["exame"])
                medico = str(msg.sender.bare)
                await self.send(criar(medico, Perf.AGREE, Tipo.EXAME, dados, msg.thread))
                pedido = {**dados, "medico": medico, "hora": config.agora()}
                self.agent.filas[exame].append(pedido)
                self.agent.iniciar_proximo(exame)
            elif perf == Perf.INFORM and tipo == Tipo.ATUALIZAR_PRIORIDADE:
                for fila in self.agent.filas.values():
                    for pedido in fila:
                        if pedido["doente"] == dados["doente"]:
                            pedido["cor"] = dados["cor"]
            else:
                registar("exames", "por_implementar", detalhe=f"{perf.value}/{tipo.value}")

    class Reparar(OneShotBehaviour):
        def __init__(self, exame: Exame, duracao: float):
            super().__init__()
            self.exame, self.duracao = exame, duracao

        async def run(self):
            await config.esperar(self.duracao)
            self.agent.avariadas.discard(self.exame)
            registar("exames", "reparado", detalhe=self.exame.value)
    class EnviarEstado(PeriodicBehaviour):
        async def run(self):
            ag = self.agent
            salas = {
                e.value: {"fila": len(ag.filas[e]), "ocupada": ag.ocupada[e], "avariada": e in ag.avariadas}
                for e in Exame
            }
            dados = {"origem": "exames", "salas": salas}
            await self.send(criar(config.GESTOR, Perf.INFORM, Tipo.ESTADO, dados))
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
