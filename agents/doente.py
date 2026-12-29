""" Responsável: PESSOA A
TODO A2: PeriodicBehaviour que pode agravar os sinais vitais durante a espera
         e envia REQUEST/RETRIAGEM à Triagem.
TODO A3: desistir após espera excessiva (CANCEL/DESISTENCIA ao consultório).
"""

from spade.agent import Agent
from spade.behaviour import FSMBehaviour, State

from common import config
from common.mensagens import Perf, Tipo, criar, ler
from common.modelos import FichaDoente
from common.registo import registar

CHEGADA = "chegada"
ESPERA = "espera"
CONSULTA = "consulta"
EXAME = "exame"
SAIDA = "saida"

# - percorre os estados chegada, espera, consulta, exame e saída (FSMBehaviour)

class AgenteDoente(Agent):
    def __init__(self, ficha: FichaDoente):
        super().__init__(config.jid(ficha.id), config.PASSWORD)
        self.ficha = ficha
        self.estado = CHEGADA
        self.motivo_saida = ""  # "alta" ou "reencaminhado"

    async def setup(self):
        self.add_behaviour(self.criar_percurso())

    def criar_percurso(self) -> FSMBehaviour:
        """Os estados possíveis e as passagens permitidas entre eles."""
        fsm = FSMBehaviour()
        fsm.add_state(CHEGADA, Chegada(), initial=True)
        fsm.add_state(ESPERA, Espera())
        fsm.add_state(CONSULTA, Consulta())
        fsm.add_state(EXAME, EmExame())
        fsm.add_state(SAIDA, Saida())

        fsm.add_transition(CHEGADA, ESPERA)
        fsm.add_transition(ESPERA, CONSULTA)
        fsm.add_transition(ESPERA, SAIDA)
        fsm.add_transition(CONSULTA, EXAME)
        fsm.add_transition(CONSULTA, SAIDA)
        fsm.add_transition(EXAME, CONSULTA)
        fsm.add_transition(EXAME, SAIDA)
        # sem mensagens novas, o doente continua no mesmo estado
        for estado in (ESPERA, CONSULTA, EXAME):
            fsm.add_transition(estado, estado)
        return fsm


class EstadoDoente(State):
    """O que é comum aos estados: mudar de estado e receber mensagens."""

    def ir_para(self, novo: str):
        self.agent.estado = novo
        registar("doente", "estado", self.agent.ficha.id, novo)
        self.set_next_state(novo)

    def sair(self, motivo: Tipo):
        self.agent.motivo_saida = motivo.value
        self.ir_para(SAIDA)

    async def receber(self) -> tuple[Tipo | None, dict]:
        """Espera por uma mensagem. Se não houver mudança, fica no estado atual."""
        self.set_next_state(self.agent.estado)
        msg = await self.receive(timeout=1)
        if not msg:
            return None, {}
        _, tipo, dados = ler(msg)
        return tipo, dados


class Chegada(EstadoDoente):
    async def run(self):
        f = self.agent.ficha
        f.hora_chegada = config.agora()
        registar("doente", "chegada", f.id, f.sintoma)
        await self.send(criar(config.TRIAGEM, Perf.REQUEST, Tipo.TRIAGEM, f.para_dict(), f.id))
        self.ir_para(ESPERA)


class Espera(EstadoDoente):
    async def run(self):
        tipo, dados = await self.receber()
        if tipo == Tipo.TRIAGEM:  # já tem cor, senha e especialidade
            self.agent.ficha = FichaDoente.de_dict(dados)
        elif tipo == Tipo.CHAMADA:
            self.ir_para(CONSULTA)
        elif tipo == Tipo.REENCAMINHADO:
            self.sair(tipo)


class Consulta(EstadoDoente):
    async def run(self):
        tipo, _ = await self.receber()
        if tipo == Tipo.EXAME:
            self.ir_para(EXAME)
        elif tipo == Tipo.ALTA:
            self.sair(tipo)


class EmExame(EstadoDoente):
    """Inclui esperar pelo exame, fazê-lo e aguardar nova chamada do consultório."""

    async def run(self):
        tipo, _ = await self.receber()
        if tipo == Tipo.CHAMADA:
            self.ir_para(CONSULTA)
        elif tipo == Tipo.REENCAMINHADO:
            self.sair(tipo)


class Saida(EstadoDoente):
    async def run(self):
        registar("doente", f"saida_{self.agent.motivo_saida}", self.agent.ficha.id)
        await self.agent.stop()