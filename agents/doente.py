# - percorre os estados chegada, espera, consulta, exame e saída (FSMBehaviour)
# - PeriodicBehaviour que pode agravar os sinais vitais durante a espera e envia REQUEST/RETRIAGEM à Triagem
# - desistir após espera excessiva (CANCEL/DESISTENCIA ao consultório)


import random
from spade.agent import Agent
from spade.behaviour import FSMBehaviour, PeriodicBehaviour, State
from common import config
from common.mensagens import Perf, Tipo, criar, ler
from common.modelos import Cor, FichaDoente, SinaisVitais
from common.registo import registar

CHEGADA = "chegada"
ESPERA = "espera"
CONSULTA = "consulta"
EXAME = "exame"
SAIDA = "saida"

T_ENTRE_AGRAVAMENTOS = 10  # de quantos em quantos minutos o doente pode piorar
PROB_AGRAVAMENTO = 0.016  # probabilidade de piorar em cada uma dessas vezes (32,8% em 4 horas)
# PROB_AGRAVAMENTO = 0.1 # aumentar para ver mais casos de agravamento

def sortear_paciencia(rng: random.Random) -> float: # minutos que o doente aceita esperar
    sorteio = rng.random()
    if sorteio < 0.51: # 51%: até 2 horas
        return 120
    if sorteio < 0.68: # 17%: entre 2 e 8 horas
        return rng.uniform(120, 480)
    return float("inf") # 32%: nunca desiste

class AgenteDoente(Agent):
    def __init__(self, ficha: FichaDoente):
        super().__init__(config.jid(ficha.id), config.PASSWORD)
        self.ficha = ficha
        self.estado = CHEGADA
        self.motivo_saida = ""  # "alta" ou "reencaminhado"
        self.rng = random.Random(str(ficha)) # sorteio próprio de cada doente
        self.paciencia = sortear_paciencia(self.rng)

    async def setup(self):
        self.add_behaviour(self.criar_percurso())
        self.add_behaviour(Agravamento(period=T_ENTRE_AGRAVAMENTOS * config.SEGUNDOS_POR_MINUTO))

    def deve_desistir(self) -> bool:
        f = self.ficha
        if f.cor is None or f.cor <= Cor.LARANJA: # só não desiste quem não tem triagem feita ou doentes com pulseira vermelha ou laranja
            return False
        return config.agora() - f.hora_chegada > self.paciencia
    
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
        perf, tipo, dados = ler(msg)
        if perf == Perf.INFORM:
            return tipo, dados
        registar("doente", "nao_compreendida", self.agent.ficha.id, f"{perf.value}/{tipo.value}")
        return None, {}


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
        elif self.agent.deve_desistir():
            f = self.agent.ficha
            registar("doente", "desistencia", f.id, f.cor.name)
            consultorio = config.CONSULTORIOS[f.especialidade]
            await self.send(criar(consultorio, Perf.CANCEL, Tipo.DESISTENCIA, {"doente": f.id}, f.id))
            self.sair(Tipo.DESISTENCIA)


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


def agravar(sinais: SinaisVitais, rng: random.Random) -> None:
    """Piora os sinais vitais, sem sair de valores possíveis."""
    sinais.spo2 = max(70, sinais.spo2 - rng.randint(2, 6))
    sinais.freq_cardiaca = min(180, sinais.freq_cardiaca + rng.randint(10, 25))
    sinais.dor = min(10, sinais.dor + rng.randint(1, 3))


class Agravamento(PeriodicBehaviour):
    """Corre em paralelo com o percurso, mas só atua na sala de espera."""

    async def run(self):
        ag = self.agent
        f = ag.ficha
        # só piora quem está à espera, já foi triado e ainda pode subir de prioridade
        if ag.estado != ESPERA or f.cor is None or f.cor == Cor.VERMELHO:
            return
        if ag.rng.random() >= PROB_AGRAVAMENTO:
            return
        agravar(f.sinais, ag.rng)
        s = f.sinais
        registar("doente", "agravamento", f.id, f"spo2={s.spo2} fc={s.freq_cardiaca} dor={s.dor}")
        await self.send(criar(config.TRIAGEM, Perf.REQUEST, Tipo.RETRIAGEM, f.para_dict(), f.id))