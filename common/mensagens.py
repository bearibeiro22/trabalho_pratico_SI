"""mensagens.py: onde estão os tipos de mensagem que existem e as funções criar e ler"""

import jsonpickle
from enum import Enum
from spade.message import Message
from spade.template import Template

class Perf(str, Enum):
    REQUEST = "request"  # peço-te que faças X
    AGREE = "agree"  # aceito fazer X
    REFUSE = "refuse"  # não posso fazer X
    INFORM = "inform"  # informo-te de X
    CANCEL = "cancel"  # desisto do que pedi
    CFP = "cfp"  # call for proposals: quem consegue fazer X?
    PROPOSE = "propose"  # eu consigo, nestas condições
    ACCEPT = "accept-proposal"  # fico com a tua proposta
    REJECT = "reject-proposal"  # escolhi outra proposta


class Tipo(str, Enum):
    # percurso do doente
    TRIAGEM = "triagem"
    RETRIAGEM = "retriagem"
    ENTRADA_FILA = "entrada_fila"
    ATUALIZAR_PRIORIDADE = "atualizar_prioridade"
    CHAMADA = "chamada"
    EXAME = "exame"
    ALTA = "alta"
    DESISTENCIA = "desistencia"
    REENCAMINHADO = "reencaminhado"
    # coordenação
    ESTADO = "estado"
    CONTINGENCIA = "contingencia"
    CEDER_MEDICO = "ceder_medico"
    # incidentes
    AVARIA = "avaria"
    FALTA_MEDICO = "falta_medico"
    GREVE = "greve"


def criar(para: str, perf: Perf, tipo: Tipo, dados: dict, thread: str | None = None) -> Message:
    msg = Message(to=para, body=jsonpickle.encode(dados), thread=thread)
    msg.set_metadata("performative", perf.value)
    msg.set_metadata("tipo", tipo.value)
    return msg

def ler(msg: Message) -> tuple[Perf, Tipo, dict]:
    return (
        Perf(msg.get_metadata("performative")),
        Tipo(msg.get_metadata("tipo")),
        jsonpickle.decode(msg.body),
    )


def filtro(tipo: Tipo, perf: Perf | None = None, thread: str | None = None) -> Template:
    """Template para um behaviour receber só certas mensagens."""
    t = Template()
    t.set_metadata("tipo", tipo.value)
    if perf:
        t.set_metadata("performative", perf.value)
    if thread:
        t.thread = thread
    return t
