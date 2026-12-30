# receber o doente, atribuir cor, senha e especialidade
# substituir `atribuir_cor` por regras por sintoma
# tratar RETRIAGEM: recalcular a cor e enviar REQUEST/ATUALIZAR_PRIORIDADE ao consultório
# tratar CONTINGENCIA: enquanto ativa, responder REENCAMINHADO aos doentes das cores indicadas na mensagem


from spade.agent import Agent
from spade.behaviour import CyclicBehaviour

from common import config
from common.mensagens import Perf, Tipo, criar, ler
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

    # VERMELHO: risco de vida (pressuposto nosso: oxigénio abaixo de 85%)
    if s.spo2 < 85:
        return Cor.VERMELHO

    # LARANJA: oxigénio muito baixo, dor severa, dor no peito ou temperatura muito alta
    if s.spo2 < 92 or s.dor >= 8 or f.sintoma == "dor_toracica":
        return Cor.LARANJA
    if s.temperatura >= 41 or (crianca and s.temperatura >= 38.5):
        return Cor.LARANJA

    # AMARELO: oxigénio baixo, dor moderada, febre ou criança com o coração acelerado
    if s.spo2 < 95 or s.dor >= 5 or s.temperatura >= 38.5:
        return Cor.AMARELO
    if crianca and s.freq_cardiaca >= (160 if f.idade < 1 else 140):
        return Cor.AMARELO

    # VERDE: dor ligeira recente ou temperatura um pouco alta
    if s.dor >= 1 or s.temperatura >= 37.5:
        return Cor.VERDE

    return Cor.AZUL

def escolher_especialidade(f: FichaDoente) -> Especialidade:
    if f.idade < 18:
        return Especialidade.PEDIATRIA
    if f.sintoma == "trauma":
        return Especialidade.ORTOPEDIA
    return Especialidade.MEDICINA_INTERNA


class AgenteTriagem(Agent):
    def __init__(self):
        super().__init__(config.TRIAGEM, config.PASSWORD)
        self.contador = 0

    async def setup(self):
        self.add_behaviour(self.Receber())

    class Receber(CyclicBehaviour):
        async def run(self):
            msg = await self.receive(timeout=1)
            if not msg:
                return
            _, tipo, dados = ler(msg)
            if tipo == Tipo.TRIAGEM:
                await self.triar(FichaDoente.de_dict(dados))
            else:
                registar("triagem", "por_implementar", detalhe=tipo.value)

        async def triar(self, f: FichaDoente):
            await config.esperar(config.T_TRIAGEM)
            f.cor = atribuir_cor(f)
            f.especialidade = escolher_especialidade(f)
            self.agent.contador += 1
            f.senha = f"{PREFIXO[f.cor]}{self.agent.contador:03d}"
            registar("triagem", "triado", f.id, f"{f.cor.name} {f.senha} {f.especialidade.value}")
            consultorio = config.CONSULTORIOS[f.especialidade]
            await self.send(criar(config.jid(f.id), Perf.INFORM, Tipo.TRIAGEM, f.para_dict(), f.id))
            await self.send(criar(consultorio, Perf.REQUEST, Tipo.ENTRADA_FILA, f.para_dict(), f.id))
