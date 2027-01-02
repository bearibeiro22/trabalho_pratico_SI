import asyncio

from spade.agent import Agent
from spade.behaviour import CyclicBehaviour, OneShotBehaviour, PeriodicBehaviour

from common import config
from common.mensagens import Perf, Tipo, criar, ler
from common.modelos import Cor
from common.registo import registar

MINUTOS_ENTRE_MONITORIZACOES = 10

SATURACAO_PARA_LIGAR_CONTINGENCIA = 2
SATURACAO_PARA_DESLIGAR_CONTINGENCIA = 1
SATURACAO_PARA_PEDIR_MEDICO = 3

CORES_A_REENCAMINHAR_EM_SOBRECARGA = [Cor.VERDE, Cor.AZUL]
CORES_A_REENCAMINHAR_EM_GREVE = [Cor.VERDE, Cor.AZUL]  

PRAZO_PARA_RECEBER_PROPOSTAS = 3
DURACAO_DA_CEDENCIA = 60
MINUTOS_ATE_NOVO_PEDIDO = 20  

MOTIVO_SOBRECARGA = "sobrecarga"
MOTIVO_GREVE = "greve"


def calcular_saturacao(numero_doentes_em_fila: int, numero_medicos: int) -> float:
    # Doentes em fila por médico. Havendo fila e nenhum médico, a saturação é infinita.
    if numero_doentes_em_fila == 0:
        return 0.0
    if numero_medicos <= 0:
        return float("inf")
    return numero_doentes_em_fila / numero_medicos


def calcular_espera_media_por_cor(doentes_em_fila: list[dict], minuto_atual: float) -> dict[Cor, float]:
   #Há quantos minutos esperam, em média, os doentes de cada cor que ainda estão em fila.
    esperas_por_cor = {}
    for doente in doentes_em_fila:
        minutos_de_espera = minuto_atual - doente["chegada"]
        esperas_por_cor.setdefault(Cor(doente["cor"]), []).append(minutos_de_espera)
    return {cor: sum(esperas) / len(esperas) for cor, esperas in sorted(esperas_por_cor.items())}


def calcular_indicadores(estado_por_consultorio: dict[str, dict], minuto_atual: float) -> dict:
    # Resume o SU a partir do último estado que cada consultório enviou.
    total_medicos = 0
    total_medicos_ocupados = 0
    total_medicos_presentes = 0
    doentes_em_fila = []
    saturacao_por_consultorio = {}
    for nome_consultorio, estado in estado_por_consultorio.items():
        total_medicos += estado["medicos"]
        total_medicos_ocupados += estado["ocupados"]
        # um médico que falta acaba primeiro a consulta: pode haver mais ocupados do que médicos
        total_medicos_presentes += max(estado["medicos"], estado["ocupados"])
        doentes_em_fila += estado["fila"]
        saturacao_por_consultorio[nome_consultorio] = calcular_saturacao(
            len(estado["fila"]), estado["medicos"]
        )
    taxa_ocupacao = total_medicos_ocupados / total_medicos_presentes if total_medicos_presentes else 0.0
    return {
        "taxa_ocupacao": taxa_ocupacao,
        "numero_doentes_em_fila": len(doentes_em_fila),
        "saturacao_global": calcular_saturacao(len(doentes_em_fila), total_medicos),
        "saturacao_por_consultorio": saturacao_por_consultorio,
        "espera_media_por_cor": calcular_espera_media_por_cor(doentes_em_fila, minuto_atual),
    }


def deve_haver_contingencia(saturacao_global: float, contingencia_ligada: bool) -> bool:
    # Liga no limiar alto e, depois de ligada, só desliga no limiar baixo (histerese).
    if contingencia_ligada:
        return saturacao_global > SATURACAO_PARA_DESLIGAR_CONTINGENCIA
    return saturacao_global >= SATURACAO_PARA_LIGAR_CONTINGENCIA


def escolher_melhor_proposta(custo_por_consultorio: dict[str, float], fila_de_quem_pede: int) -> str | None:
    # Escolhe o consultório com menos doentes em fila, desde que tenha menos do que quem pede.
    melhor_consultorio = None
    menor_custo = fila_de_quem_pede
    for nome_consultorio, custo in custo_por_consultorio.items():
        if custo < menor_custo:
            menor_custo = custo
            melhor_consultorio = nome_consultorio
    return melhor_consultorio


class NegociacaoDeMedico:
    # Uma ronda de negociação: quem precisa do médico, a quem se pediu e o que responderam.

    def __init__(self, identificador: str, consultorio_a_reforcar: str, consultorios_convidados: list[str]):
        self.identificador = identificador  
        self.consultorio_a_reforcar = consultorio_a_reforcar
        self.consultorios_convidados = consultorios_convidados
        self.consultorios_que_responderam = set()
        self.custo_por_consultorio = {}  
        self.todos_responderam = asyncio.Event()

    def guardar_resposta(self, nome_consultorio: str, performative: Perf, dados: dict):
        if nome_consultorio not in self.consultorios_convidados:
            return
        self.consultorios_que_responderam.add(nome_consultorio)
        if performative == Perf.PROPOSE:
            self.custo_por_consultorio[nome_consultorio] = dados["custo"]
        if len(self.consultorios_que_responderam) == len(self.consultorios_convidados):
            self.todos_responderam.set()




class AgenteGestor(Agent):
    def __init__(self, pode_atuar: bool = True):
        super().__init__(config.GESTOR, config.PASSWORD)
        self.pode_atuar = pode_atuar
        self.estado_por_consultorio = {}
        self.estado_das_salas_de_exame = {}
        self.cores_por_motivo_ativo = {} 
        self.minuto_fim_da_greve = 0.0
        self.negociacao_em_curso = None
        self.numero_de_negociacoes = 0
        self.minuto_fim_do_reforco = {} 
        self.minuto_do_proximo_pedido = {}  

    async def setup(self):
        receber_mensagens = ComportamentoReceberMensagens()
        monitorizar_urgencia = ComportamentoMonitorizarUrgencia(
            period=MINUTOS_ENTRE_MONITORIZACOES * config.SEGUNDOS_POR_MINUTO
        )
        self.add_behaviour(receber_mensagens)
        self.add_behaviour(monitorizar_urgencia)

    async def ligar_contingencia(self, comportamento, motivo: str, cores_a_reencaminhar: list[Cor]):
        self.cores_por_motivo_ativo[motivo] = cores_a_reencaminhar
        registar("gestor", "contingencia_ligada", detalhe=motivo)
        await self.informar_triagem_da_contingencia(comportamento, motivo)

    async def desligar_contingencia(self, comportamento, motivo: str):
        del self.cores_por_motivo_ativo[motivo]
        registar("gestor", "contingencia_desligada", detalhe=motivo)
        await self.informar_triagem_da_contingencia(comportamento, motivo)

    async def informar_triagem_da_contingencia(self, comportamento, motivo_que_mudou: str):
        #Envia à Triagem tudo o que fica em vigor.

        # Greve e sobrecarga podem coincidir, por isso juntam-se as cores das duas e só se envia ativa=False quando 
        #    já não houver nenhum motivo. A Triagem só tem de guardar a última mensagem.

        cores_em_vigor = set()
        for cores in self.cores_por_motivo_ativo.values():
            cores_em_vigor.update(cores)
        dados = {
            "ativa": bool(self.cores_por_motivo_ativo),
            "cores": sorted(cores_em_vigor),
            "motivo": "+".join(sorted(self.cores_por_motivo_ativo)) or motivo_que_mudou,
        }
        await comportamento.send(criar(config.TRIAGEM, Perf.REQUEST, Tipo.CONTINGENCIA, dados))




class ComportamentoReceberMensagens(CyclicBehaviour):
    async def run(self):
        mensagem = await self.receive(timeout=1)
        if not mensagem:
            return
        performative, tipo, dados = ler(mensagem)
        if performative == Perf.INFORM and tipo == Tipo.ESTADO:
            self.guardar_estado(dados)
        elif performative == Perf.INFORM and tipo == Tipo.GREVE:
            await self.iniciar_servicos_minimos(dados["duracao"])
        elif performative in (Perf.PROPOSE, Perf.REFUSE) and tipo == Tipo.CEDER_MEDICO:
            await self.tratar_resposta_ao_pedido_de_medico(mensagem, performative, dados)
        else:
            registar("gestor", "nao_compreendida", detalhe=f"{performative.value}/{tipo.value}")

    def guardar_estado(self, dados: dict):
        if dados["origem"] == "exames":
            self.agent.estado_das_salas_de_exame = dados["salas"]
        else:
            self.agent.estado_por_consultorio[dados["origem"]] = dados

    async def iniciar_servicos_minimos(self, duracao_da_greve: float):
        gestor = self.agent
        registar("gestor", "greve", detalhe=f"duracao={duracao_da_greve}")
        if not gestor.pode_atuar:
            return
        # se chegar outra greve durante a primeira, conta a que acabar mais tarde
        gestor.minuto_fim_da_greve = max(gestor.minuto_fim_da_greve, config.agora() + duracao_da_greve)
        if MOTIVO_GREVE not in gestor.cores_por_motivo_ativo:
            await gestor.ligar_contingencia(self, MOTIVO_GREVE, CORES_A_REENCAMINHAR_EM_GREVE)
            gestor.add_behaviour(ComportamentoTerminarGreve())

    async def tratar_resposta_ao_pedido_de_medico(self, mensagem, performative: Perf, dados: dict):
        negociacao = self.agent.negociacao_em_curso
        if negociacao and mensagem.thread == negociacao.identificador:
            negociacao.guardar_resposta(mensagem.sender.local, performative, dados)
        elif performative == Perf.PROPOSE:
            # chegou depois do prazo: rejeita-se, para o consultório não ficar à espera
            resposta = mensagem.make_reply()
            resposta.set_metadata("performative", Perf.REJECT.value)
            await self.send(resposta)


class ComportamentoTerminarGreve(OneShotBehaviour):
    async def run(self):
        gestor = self.agent
        # é um ciclo porque a greve pode ser prolongada enquanto se espera
        while config.agora() < gestor.minuto_fim_da_greve:
            await config.esperar(gestor.minuto_fim_da_greve - config.agora())
        await gestor.desligar_contingencia(self, MOTIVO_GREVE)


class ComportamentoMonitorizarUrgencia(PeriodicBehaviour):
    async def run(self):
        gestor = self.agent
        if not gestor.estado_por_consultorio:
            return  # ainda nenhum consultório enviou o seu estado
        indicadores = calcular_indicadores(gestor.estado_por_consultorio, config.agora())
        self.registar_indicadores(indicadores)
        if gestor.pode_atuar:
            await self.atualizar_contingencia_por_sobrecarga(indicadores["saturacao_global"])
            self.pedir_medico_se_necessario(indicadores["saturacao_por_consultorio"])

    def registar_indicadores(self, indicadores: dict):
        esperas = ",".join(
            f"{cor.name}:{minutos:.0f}" for cor, minutos in indicadores["espera_media_por_cor"].items()
        )
        registar(
            "gestor",
            "indicadores",
            detalhe=f"ocupacao={indicadores['taxa_ocupacao']:.2f} "
            f"saturacao={indicadores['saturacao_global']:.2f} "
            f"fila={indicadores['numero_doentes_em_fila']} espera={esperas or '-'}",
        )
        for nome_consultorio, saturacao in indicadores["saturacao_por_consultorio"].items():
            registar("gestor", "saturacao_consultorio", detalhe=f"{nome_consultorio}={saturacao:.2f}")
        for nome_sala, sala in self.agent.estado_das_salas_de_exame.items():
            situacao = "avariada" if sala["avariada"] else "ocupada" if sala["ocupada"] else "livre"
            registar("gestor", "estado_sala_exame", detalhe=f"{nome_sala}={situacao} fila={sala['fila']}")

    async def atualizar_contingencia_por_sobrecarga(self, saturacao_global: float):
        gestor = self.agent
        ja_ligada = MOTIVO_SOBRECARGA in gestor.cores_por_motivo_ativo
        deve_estar_ligada = deve_haver_contingencia(saturacao_global, ja_ligada)
        if deve_estar_ligada and not ja_ligada:
            await gestor.ligar_contingencia(self, MOTIVO_SOBRECARGA, CORES_A_REENCAMINHAR_EM_SOBRECARGA)
        elif ja_ligada and not deve_estar_ligada:
            await gestor.desligar_contingencia(self, MOTIVO_SOBRECARGA)

    def pedir_medico_se_necessario(self, saturacao_por_consultorio: dict[str, float]):
        gestor = self.agent
        if gestor.negociacao_em_curso:
            return
        consultorio_a_reforcar = None
        maior_saturacao = 0
        for nome_consultorio, saturacao in saturacao_por_consultorio.items():
            if (
                saturacao >= SATURACAO_PARA_PEDIR_MEDICO
                and saturacao > maior_saturacao
                and not self.tem_reforco(nome_consultorio)
                and config.agora() >= gestor.minuto_do_proximo_pedido.get(nome_consultorio, 0)
            ):
                consultorio_a_reforcar = nome_consultorio
                maior_saturacao = saturacao
        # quem está a usar um médico emprestado não é convidado a ceder
        consultorios_convidados = [
            nome_consultorio
            for nome_consultorio in saturacao_por_consultorio
            if nome_consultorio != consultorio_a_reforcar and not self.tem_reforco(nome_consultorio)
        ]
        if not consultorio_a_reforcar or not consultorios_convidados:
            return
        gestor.numero_de_negociacoes += 1
        gestor.negociacao_em_curso = NegociacaoDeMedico(
            f"negociacao{gestor.numero_de_negociacoes}", consultorio_a_reforcar, consultorios_convidados
        )
        gestor.add_behaviour(ComportamentoNegociarCedenciaDeMedico(gestor.negociacao_em_curso))

    def tem_reforco(self, nome_consultorio: str) -> bool:
        return config.agora() < self.agent.minuto_fim_do_reforco.get(nome_consultorio, 0)


class ComportamentoNegociarCedenciaDeMedico(OneShotBehaviour):

    def __init__(self, negociacao: NegociacaoDeMedico):
        super().__init__()
        self.negociacao = negociacao

    async def run(self):
        await self.pedir_propostas()
        await self.esperar_por_propostas()
        await self.responder_aos_proponentes(self.decidir_quem_cede())

    async def pedir_propostas(self):
        convidados = self.negociacao.consultorios_convidados
        registar(
            "gestor",
            "pedido_de_medico",
            detalhe=f"para={self.negociacao.consultorio_a_reforcar} convidados={','.join(convidados)}",
        )
        for nome_consultorio in convidados:
            await self.enviar_ao_consultorio(nome_consultorio, Perf.CFP)

    async def esperar_por_propostas(self):
        """Espera até todos responderem ou até ao fim do prazo, o que acontecer primeiro."""
        prazo_em_segundos = PRAZO_PARA_RECEBER_PROPOSTAS * config.SEGUNDOS_POR_MINUTO
        try:
            await asyncio.wait_for(self.negociacao.todos_responderam.wait(), prazo_em_segundos)
        except asyncio.TimeoutError:
            pass  # decide-se com as propostas que chegaram
        self.agent.negociacao_em_curso = None  # uma proposta que chegue agora já vem fora do prazo

    def decidir_quem_cede(self) -> str | None:
        gestor = self.agent
        consultorio_a_reforcar = self.negociacao.consultorio_a_reforcar
        fila_de_quem_pede = len(gestor.estado_por_consultorio[consultorio_a_reforcar]["fila"])
        consultorio_que_cede = escolher_melhor_proposta(
            self.negociacao.custo_por_consultorio, fila_de_quem_pede
        )
        if consultorio_que_cede:
            gestor.minuto_fim_do_reforco[consultorio_a_reforcar] = config.agora() + DURACAO_DA_CEDENCIA
            registar("gestor", "medico_cedido", detalhe=f"de={consultorio_que_cede} para={consultorio_a_reforcar}")
        else:
            gestor.minuto_do_proximo_pedido[consultorio_a_reforcar] = config.agora() + MINUTOS_ATE_NOVO_PEDIDO
            registar("gestor", "nenhum_medico_cedido", detalhe=f"para={consultorio_a_reforcar}")
        return consultorio_que_cede

    async def responder_aos_proponentes(self, consultorio_que_cede: str | None):
        for nome_consultorio in self.negociacao.custo_por_consultorio:
            aceite = nome_consultorio == consultorio_que_cede
            await self.enviar_ao_consultorio(nome_consultorio, Perf.ACCEPT if aceite else Perf.REJECT)

    async def enviar_ao_consultorio(self, nome_consultorio: str, performative: Perf):
        dados = {"para": self.negociacao.consultorio_a_reforcar, "duracao": DURACAO_DA_CEDENCIA}
        identificador = self.negociacao.identificador
        await self.send(
            criar(config.jid(nome_consultorio), performative, Tipo.CEDER_MEDICO, dados, identificador)
        )
