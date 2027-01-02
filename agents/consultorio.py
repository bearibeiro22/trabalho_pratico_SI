""" Responsável: PESSOA B

Já faz: fila por (cor, hora de chegada), consulta, pedido de exame, alta.
"""

from spade.agent import Agent
from spade.behaviour import CyclicBehaviour, OneShotBehaviour, PeriodicBehaviour

from common import config
from common.mensagens import Perf, Tipo, criar, ler
from common.modelos import Cor, Especialidade, Exame, FichaDoente
from common.registo import registar


EXAME_POR_SINTOMA = {
    "trauma": Exame.RAIO_X,
    "tosse": Exame.RAIO_X,
    "dor_toracica": Exame.TAC,
    "febre": Exame.ANALISES,
    "dor_abdominal": Exame.ANALISES,
}


def exame_necessario(f: FichaDoente) -> Exame | None:
    if f.exames_feitos or f.cor >= Cor.VERDE:
        return None
    return EXAME_POR_SINTOMA.get(f.sintoma)


EXAME_ALTERNATIVO = {Exame.TAC: Exame.RAIO_X, Exame.RAIO_X: Exame.TAC}


class AgenteConsultorio(Agent):
    def __init__(self, especialidade: Especialidade):
        super().__init__(config.CONSULTORIOS[especialidade], config.PASSWORD)
        self.nome = especialidade.value
        self.medicos = 2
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
        self.fila.sort(key=lambda d: (d.cor, d.hora_chegada))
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
            if perf == Perf.REQUEST and tipo == Tipo.ENTRADA_FILA:
                ag.fila.append(FichaDoente.de_dict(dados))
                ag.chamar_proximo()
            elif perf == Perf.REQUEST and tipo == Tipo.ATUALIZAR_PRIORIDADE:
                atualizou_fila = False
                for f in ag.fila + list(ag.em_exame.values()):
                    if f.id == dados["doente"]:
                        f.cor = Cor(dados["cor"])
                        registar(ag.nome, "prioridade_atualizada", f.id, f.cor.name)
                        await self.send(
                            criar(config.EXAMES, Perf.INFORM, Tipo.ATUALIZAR_PRIORIDADE, dados, f.id)
                        )
                        if f in ag.fila:
                            atualizou_fila = True
                if atualizou_fila:
                    ag.fila.sort(key=lambda d: (d.cor, d.hora_chegada))
                    ag.chamar_proximo()
            elif perf == Perf.CANCEL and tipo == Tipo.DESISTENCIA:
                antes = len(ag.fila)
                ag.fila = [f for f in ag.fila if f.id != dados["doente"]]
                if len(ag.fila) != antes:
                    registar(ag.nome, "desistencia_removida", dados["doente"])
            elif perf == Perf.INFORM and tipo == Tipo.FALTA_MEDICO:
                ag.medicos -= 1
                registar(ag.nome, "falta_medico", detalhe=f"medicos={ag.medicos}")
                ag.add_behaviour(ag.Regressar(dados["duracao"]))
            elif perf == Perf.CFP and tipo == Tipo.CEDER_MEDICO:
                urgente = any(f.cor <= Cor.LARANJA for f in ag.fila)
                if ag.medicos < 1 or urgente or (ag.medicos == 1 and ag.fila):
                    await self.send(criar(config.GESTOR, Perf.REFUSE, Tipo.CEDER_MEDICO, dados, msg.thread))
                else:
                    proposta = {"custo": len(ag.fila) + ag.ocupados}
                    await self.send(criar(config.GESTOR, Perf.PROPOSE, Tipo.CEDER_MEDICO, proposta, msg.thread))
            elif perf == Perf.ACCEPT and tipo == Tipo.CEDER_MEDICO:
                ag.medicos -= 1
                registar(ag.nome, "cede_medico", detalhe=f"medicos={ag.medicos}")
                ag.add_behaviour(ag.Ceder(dados))
            elif perf == Perf.REJECT and tipo == Tipo.CEDER_MEDICO:
                pass
            elif perf == Perf.INFORM and tipo == Tipo.CEDER_MEDICO:
                ag.medicos += 1
                if dados.get("devolvido"):
                    registar(ag.nome, "medico_devolvido", detalhe=f"medicos={ag.medicos}")
                else:
                    registar(ag.nome, "recebe_medico", detalhe=f"medicos={ag.medicos}")
                    ag.add_behaviour(ag.Devolver(str(msg.sender.bare), dados["duracao"]))
                ag.chamar_proximo()
            elif tipo == Tipo.EXAME and perf == Perf.INFORM:
                f = ag.em_exame.pop(dados["doente"])
                f.exames_feitos.append(Exame(dados["exame"]))
                ag.fila.append(f)  # volta à fila, com a hora de chegada original
                ag.chamar_proximo()
            elif tipo == Tipo.EXAME and perf == Perf.REFUSE:
                f = ag.em_exame[dados["doente"]]
                registar(ag.nome, "exame_recusado", f.id, dados["exame"])
                alternativo = EXAME_ALTERNATIVO.get(Exame(dados["exame"]))
                if alternativo and not dados.get("alternativa"):
                    dados.update(exame=alternativo.value, alternativa=True)
                    await self.send(criar(config.EXAMES, Perf.REQUEST, Tipo.EXAME, dados, f.id))
                elif f.cor <= Cor.LARANJA:
                    del ag.em_exame[f.id]
                    registar(ag.nome, "transferido", f.id)
                    await self.send(criar(config.jid(f.id), Perf.INFORM, Tipo.REENCAMINHADO, {}, f.id))
                else:
                    ag.add_behaviour(ag.PedirMaisTarde(dados))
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
            registar(ag.nome, "consulta_fim", f.id)
            exame = exame_necessario(f)
            if exame:
                ag.em_exame[f.id] = f
                await self.send(
                    criar(config.jid(f.id), Perf.INFORM, Tipo.EXAME, {"exame": exame.value}, f.id)
                )
                dados = {"doente": f.id, "exame": exame.value, "cor": f.cor}
                await self.send(criar(config.EXAMES, Perf.REQUEST, Tipo.EXAME, dados, f.id))
            else:
                registar(ag.nome, "alta", f.id)
                await self.send(criar(config.jid(f.id), Perf.INFORM, Tipo.ALTA, {}, f.id))
            ag.ocupados -= 1
            ag.chamar_proximo()

    class PedirMaisTarde(OneShotBehaviour):
        def __init__(self, dados: dict):
            super().__init__()
            self.dados = dados

        async def run(self):
            await config.esperar(15)
            self.dados["cor"] = self.agent.em_exame[self.dados["doente"]].cor
            await self.send(
                criar(config.EXAMES, Perf.REQUEST, Tipo.EXAME, self.dados, self.dados["doente"])
            )

    class Regressar(OneShotBehaviour):
        def __init__(self, duracao: float):
            super().__init__()
            self.duracao = duracao

        async def run(self):
            await config.esperar(self.duracao)
            ag = self.agent
            ag.medicos += 1
            registar(ag.nome, "medico_regressou", detalhe=f"medicos={ag.medicos}")
            ag.chamar_proximo()

    class Ceder(OneShotBehaviour):
        def __init__(self, dados: dict):
            super().__init__()
            self.dados = dados

        async def run(self):
            ag = self.agent
            while ag.ocupados > max(ag.medicos, 0):
                await config.esperar(1)
            destino = config.jid(self.dados["para"])
            await self.send(criar(destino, Perf.INFORM, Tipo.CEDER_MEDICO, self.dados))

    class Devolver(OneShotBehaviour):
        def __init__(self, origem: str, duracao: float):
            super().__init__()
            self.origem, self.duracao = origem, duracao

        async def run(self):
            await config.esperar(self.duracao)
            ag = self.agent
            ag.medicos -= 1
            registar(ag.nome, "devolve_medico", detalhe=f"medicos={ag.medicos}")
            while ag.ocupados > max(ag.medicos, 0):
                await config.esperar(1)
            await self.send(criar(self.origem, Perf.INFORM, Tipo.CEDER_MEDICO, {"devolvido": True}))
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

