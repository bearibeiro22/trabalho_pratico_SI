""" Responsável: PESSOA B

Já faz: fila por (cor, hora de chegada), consulta, pedido de exame, alta.
TODO B1: decidir que exame pedir em função do sintoma (agora é uma regra provisória).
TODO B2: tratar ATUALIZAR_PRIORIDADE (reordenar a fila) e DESISTENCIA (remover da fila).
TODO B3: tratar REFUSE de um exame: exame alternativo, esperar ou transferir.
TODO B4: tratar FALTA_MEDICO: reduzir `medicos` durante a ausência.
TODO B5: responder ao CFP/CEDER_MEDICO do Gestor com PROPOSE ou REFUSE,
         e ceder/receber o médico após ACCEPT.
TODO B8: avisar o doente quando vai para exame, com INFORM/EXAME e dados {"exame": ...}.
         Onde: em Consultar.run, dentro do `if exame:`. (A pessoa A precisa disto para a A1.)
TODO B9: registar o fim da consulta: registar(ag.nome, "consulta_fim", f.id).
         Onde: em Consultar.run, logo a seguir ao `await config.esperar(...)`.
         (A pessoa A precisa disto para a A8.)
"""

from spade.agent import Agent
from spade.behaviour import CyclicBehaviour, OneShotBehaviour, PeriodicBehaviour

from common import config
from common.mensagens import Perf, Tipo, criar, ler
from common.modelos import Cor, Especialidade, Exame, FichaDoente
from common.registo import registar


def exame_necessario(f: FichaDoente) -> Exame | None:
    """Regra PROVISÓRIA."""
    if f.exames_feitos or f.cor >= Cor.VERDE:
        return None
    por_sintoma = {"trauma": Exame.RAIO_X, "dor_toracica": Exame.TAC}
    return por_sintoma.get(f.sintoma, Exame.ANALISES)


class AgenteConsultorio(Agent):
    def __init__(self, especialidade: Especialidade):
        super().__init__(config.CONSULTORIOS[especialidade], config.PASSWORD)
        self.nome = especialidade.value
        self.medicos = 1
        self.ocupados = 0
        self.fila: list[FichaDoente] = []
        self.em_exame: dict[str, FichaDoente] = {}

    async def setup(self):
        self.add_behaviour(self.Receber())
        self.add_behaviour(
            self.EnviarEstado(period=config.T_ENTRE_ESTADOS * config.SEGUNDOS_POR_MINUTO)
        )

    def chamar_proximo(self):
        """Chamar sempre que entra alguém na fila ou um médico fica livre."""
        while self.fila and self.ocupados < self.medicos:
            f = min(self.fila, key=lambda d: (d.cor, d.hora_chegada))
            self.fila.remove(f)
            self.ocupados += 1
            self.add_behaviour(self.Consultar(f))

    class Receber(CyclicBehaviour):
        async def run(self):
            msg = await self.receive(timeout=1)
            if not msg:
                return
            perf, tipo, dados = ler(msg)
            ag = self.agent
            if tipo == Tipo.ENTRADA_FILA:
                ag.fila.append(FichaDoente.de_dict(dados))
                ag.chamar_proximo()
            elif tipo == Tipo.EXAME and perf == Perf.INFORM:
                f = ag.em_exame.pop(dados["doente"])
                f.exames_feitos.append(Exame(dados["exame"]))
                ag.fila.append(f)  # volta à fila, com a hora de chegada original
                ag.chamar_proximo()
            elif tipo == Tipo.EXAME and perf == Perf.AGREE:
                pass
            else:
                registar(ag.nome, "por_implementar", detalhe=f"{perf.value}/{tipo.value}")

    class Consultar(OneShotBehaviour):
        def __init__(self, ficha: FichaDoente):
            super().__init__()
            self.ficha = ficha

        async def run(self):
            f, ag = self.ficha, self.agent
            registar(ag.nome, "chamada", f.id, f.cor.name)
            await self.send(criar(config.jid(f.id), Perf.INFORM, Tipo.CHAMADA, {}, f.id))
            await config.esperar(config.T_DESLOCACAO + config.T_CONSULTA)
            exame = exame_necessario(f)
            if exame:
                ag.em_exame[f.id] = f
                dados = {"doente": f.id, "exame": exame.value, "cor": f.cor}
                await self.send(criar(config.EXAMES, Perf.REQUEST, Tipo.EXAME, dados, f.id))
            else:
                registar(ag.nome, "alta", f.id)
                await self.send(criar(config.jid(f.id), Perf.INFORM, Tipo.ALTA, {}, f.id))
            ag.ocupados -= 1
            ag.chamar_proximo()

    class EnviarEstado(PeriodicBehaviour):
        async def run(self):
            ag = self.agent
            dados = {
                "origem": ag.nome,
                "medicos": ag.medicos,
                "ocupados": ag.ocupados,
                "fila": [{"cor": f.cor, "chegada": f.hora_chegada} for f in ag.fila],
            }
            await self.send(criar(config.GESTOR, Perf.INFORM, Tipo.ESTADO, dados))
