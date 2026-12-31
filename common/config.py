"""config.py: onde estão os endereços dos agentes, a duração de cada coisa (consulta, exames...) e o relógio simulado, em que 1 minuto dura 0,1 segundos."""

"""Todos os tempos do projeto estão em minutos simulados, por isso nunca usar asyncio.sleep diretamente; usar 'await esperar(minutos)' """

import asyncio
import time

from common.modelos import Especialidade, Exame

SERVIDOR = "HP" # é o que usamos com conexão com o openfire
# SERVIDOR = "localhost" # é o que usamos sem conexão com o openfire
PASSWORD = "su-password"  # só serve para o servidor local da simulação


def jid(nome: str) -> str:
    return f"{nome}@{SERVIDOR}"


TRIAGEM = jid("triagem")
EXAMES = jid("exames")
GESTOR = jid("gestor")
INCIDENTES = jid("incidentes")
CONSULTORIOS = {e: jid(e.value) for e in Especialidade}

# --- tempos, em minutos simulados (valores de exemplo, a ajustar pelo grupo) ---
T_TRIAGEM = 3
T_DESLOCACAO = 2
T_CONSULTA = 12
T_EXAME = {Exame.RAIO_X: 10, Exame.TAC: 20, Exame.ANALISES: 15}
T_ENTRE_ESTADOS = 10  # de quanto em quanto tempo se envia o estado ao Gestor

# --- relógio ---
SEGUNDOS_POR_MINUTO = 0.1  # 1 minuto simulado = 0,1 s reais
_inicio = time.monotonic()


def iniciar_relogio() -> None:
    global _inicio
    _inicio = time.monotonic()


def agora() -> float:
    """Minutos simulados desde o início da simulação."""
    return (time.monotonic() - _inicio) / SEGUNDOS_POR_MINUTO


async def esperar(minutos: float) -> None:
    await asyncio.sleep(minutos * SEGUNDOS_POR_MINUTO)
