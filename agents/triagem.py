# receber o doente, atribuir cor, senha e especialidade
# substituir `atribuir_cor` por regras por sintoma
# tratar RETRIAGEM: recalcular a cor e enviar REQUEST/ATUALIZAR_PRIORIDADE ao consultório
# tratar CONTINGENCIA: enquanto ativa, responder REENCAMINHADO aos doentes das cores indicadas na mensagem


from spade.agent import Agent
from spade.behaviour import CyclicBehaviour

from common import config
from common.mensagens import Perf, Tipo, criar, filtro, ler
from common.modelos import Cor, Especialidade, FichaDoente
from common.registo import registar


PREFIXO = {
    Cor.VERMELHO: "VM",
    Cor.LARANJA: "LA",
    Cor.AMARELO: "AM",
    Cor.VERDE: "VD",
    Cor.AZUL: "AZ",
}

def atribuir_cor(f: FichaDoente) -> Cor:
    """Regras de Manchester adaptadas: testa da cor mais grave para a menos grave."""
    s = f.sinais
    crianca = f.idade < 18

    # vermelho = risco de vida
    if s.spo2 < 85:
        return Cor.VERMELHO

    # laranja = oxigénio muito baixo, dor severa, dor no peito ou temperatura muito alta
    if s.spo2 < 92 or s.dor >= 8 or f.sintoma == "dor_toracica":
        return Cor.LARANJA
    if s.temperatura >= 41 or (crianca and s.temperatura >= 38.5):
        return Cor.LARANJA

    # amarelo = oxigénio baixo, dor moderada, febre ou criança com elevada frequência cardíaca
    if s.spo2 < 95 or s.dor >= 5 or s.temperatura >= 38.5:
        return Cor.AMARELO
    if crianca and s.freq_cardiaca >= (160 if f.idade < 1 else 140):
        return Cor.AMARELO

    # verde = dor ligeira ou temperatura um pouco alta
    if s.dor >= 1 or s.temperatura >= 37.5:
        return Cor.VERDE

    return Cor.AZUL

def escolher_especialidade(f: FichaDoente) -> Especialidade:
    if f.idade < 18:
        return Especialidade.PEDIATRIA
    if f.sintoma == "trauma":
        return Especialidade.ORTOPEDIA
    return Especialidade.MEDICINA_INTERNA

DESTINO = {
    Cor.VERDE: "cuidados_primarios",
    Cor.AZUL: "teleconsulta",
}

def pode_reencaminhar(f: FichaDoente) -> bool:
    if f.cor not in DESTINO:
        return False
    return 1 <= f.idade < 70 and f.sintoma not in ("trauma", "dor_toracica")

class AgenteTriagem(Agent):
    def __init__(self):
        super().__init__(config.TRIAGEM, config.PASSWORD)
        self.contador = 0
        self.cores_reencaminhar = []

    async def setup(self):
        self.add_behaviour(self.Receber())
        self.add_behaviour(self.Contingencia(), filtro(Tipo.CONTINGENCIA))

    class Contingencia(CyclicBehaviour):
        async def run(self):
            msg = await self.receive(timeout=1)
            if not msg:
                return
            _, _, dados = ler(msg)
            self.agent.cores_reencaminhar = dados["cores"] if dados["ativa"] else []
            estado = "contingencia_ativa" if dados["ativa"] else "contingencia_fim"
            registar("triagem", estado, detalhe=dados.get("motivo", ""))

    class Receber(CyclicBehaviour):
        async def run(self):
            msg = await self.receive(timeout=1)
            if not msg:
                return
            perf, tipo, dados = ler(msg)
            if perf == Perf.REQUEST and tipo == Tipo.TRIAGEM:
                await self.triar(FichaDoente.de_dict(dados))
            elif perf == Perf.REQUEST and tipo == Tipo.RETRIAGEM:
                await self.retriar(FichaDoente.de_dict(dados))
            elif tipo != Tipo.CONTINGENCIA:
                registar("triagem", "nao_compreendida", detalhe=f"{perf.value}/{tipo.value}")

        async def triar(self, f: FichaDoente):
            await config.esperar(config.T_TRIAGEM)
            f.cor = atribuir_cor(f)
            f.especialidade = escolher_especialidade(f)
            self.agent.contador += 1
            f.senha = f"{PREFIXO[f.cor]}{self.agent.contador:03d}"
            registar("triagem", "triado", f.id, f"{f.cor.name} {f.senha} {f.especialidade.value}")
            if f.cor in self.agent.cores_reencaminhar and pode_reencaminhar(f):
                destino = DESTINO[f.cor]
                registar("triagem", "reencaminhado", f.id, f"{f.cor.name} {destino}")
                dados = {"destino": destino}
                await self.send(criar(config.jid(f.id), Perf.INFORM, Tipo.REENCAMINHADO, dados, f.id))
                return
            consultorio = config.CONSULTORIOS[f.especialidade]
            await self.send(criar(config.jid(f.id), Perf.INFORM, Tipo.TRIAGEM, f.para_dict(), f.id))
            await self.send(criar(consultorio, Perf.REQUEST, Tipo.ENTRADA_FILA, f.para_dict(), f.id))

        async def retriar(self, f: FichaDoente):
            await config.esperar(config.T_TRIAGEM)
            cor_antiga = f.cor
            f.cor = min(cor_antiga, atribuir_cor(f))  # a prioridade pode subir, mas nunca desce (o número menor é o mais urgente)
            if f.cor == cor_antiga:
                registar("triagem", "retriado_igual", f.id, f.cor.name)
                return
            f.senha = PREFIXO[f.cor] + f.senha[2:]  # mantém o número e muda as letras da cor
            registar("triagem", "retriado", f.id, f"{cor_antiga.name} > {f.cor.name} {f.senha}")
            consultorio = config.CONSULTORIOS[f.especialidade]
            dados = {"doente": f.id, "cor": f.cor}
            await self.send(criar(config.jid(f.id), Perf.INFORM, Tipo.TRIAGEM, f.para_dict(), f.id))
            await self.send(criar(consultorio, Perf.REQUEST, Tipo.ATUALIZAR_PRIORIDADE, dados, f.id))