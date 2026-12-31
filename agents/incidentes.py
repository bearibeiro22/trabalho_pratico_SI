import random

from spade.agent import Agent
from spade.behaviour import OneShotBehaviour

from common import config
from common.mensagens import Perf, Tipo, criar
from common.modelos import Especialidade, Exame
from common.registo import registar


HORAS_COM_SORTEIO = 4
PROBABILIDADE_POR_HORA = {Tipo.AVARIA: 0.15, Tipo.FALTA_MEDICO: 0.10, Tipo.GREVE: 0.03}
DURACAO_MINIMA_E_MAXIMA = {Tipo.AVARIA: (30, 90), Tipo.FALTA_MEDICO: (30, 90), Tipo.GREVE: (60, 120)}


def sortear_incidentes(gerador_aleatorio: random.Random, incidentes_ja_marcados: list[dict]) -> list[dict]:
    incidentes_sorteados = []
    for hora in range(HORAS_COM_SORTEIO):
        for tipo, probabilidade in PROBABILIDADE_POR_HORA.items():
            if gerador_aleatorio.random() >= probabilidade:
                continue
            novo_incidente = criar_incidente(gerador_aleatorio, tipo, hora)
            incidentes_existentes = incidentes_ja_marcados + incidentes_sorteados
            if not any(afetam_o_mesmo_ao_mesmo_tempo(novo_incidente, outro) for outro in incidentes_existentes):
                incidentes_sorteados.append(novo_incidente)
    return incidentes_sorteados


def criar_incidente(gerador_aleatorio: random.Random, tipo: Tipo, hora: int) -> dict:
    duracao_minima, duracao_maxima = DURACAO_MINIMA_E_MAXIMA[tipo]
    dados = {"duracao": gerador_aleatorio.randint(duracao_minima, duracao_maxima)}
    if tipo == Tipo.AVARIA:
        destinatario = config.EXAMES
        dados["exame"] = gerador_aleatorio.choice(list(Exame)).value
    elif tipo == Tipo.FALTA_MEDICO:
        destinatario = config.CONSULTORIOS[gerador_aleatorio.choice(list(Especialidade))]
    else:
        destinatario = config.GESTOR
    minuto = gerador_aleatorio.uniform(hora * 60, (hora + 1) * 60)
    return {"minuto": minuto, "tipo": tipo, "para": destinatario, "dados": dados}


def afetam_o_mesmo_ao_mesmo_tempo(primeiro: dict, segundo: dict) -> bool:
    mesmo_recurso = (
        primeiro["tipo"] == segundo["tipo"]
        and primeiro["para"] == segundo["para"]
        and primeiro["dados"].get("exame") == segundo["dados"].get("exame")
    )
    fim_do_primeiro = primeiro["minuto"] + primeiro["dados"]["duracao"]
    fim_do_segundo = segundo["minuto"] + segundo["dados"]["duracao"]
    return mesmo_recurso and primeiro["minuto"] < fim_do_segundo and segundo["minuto"] < fim_do_primeiro


class AgenteIncidentes(Agent):
    def __init__(self, incidentes: list[dict]):
        super().__init__(config.INCIDENTES, config.PASSWORD)
        self.incidentes = incidentes

    async def setup(self):
        for incidente in self.incidentes:
            self.add_behaviour(ComportamentoProvocarIncidente(incidente))


class ComportamentoProvocarIncidente(OneShotBehaviour):
    def __init__(self, incidente: dict):
        super().__init__()
        self.incidente = incidente

    async def run(self):
        tipo, dados = self.incidente["tipo"], self.incidente["dados"]
        await config.esperar(self.incidente["minuto"])
        registar("incidentes", tipo.value, detalhe=str(dados))
        await self.send(criar(self.incidente["para"], Perf.INFORM, tipo, dados))