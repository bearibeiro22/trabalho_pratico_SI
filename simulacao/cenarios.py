""" Responsável: PESSOA A

Os 5 cenários e o gerador aleatório de doentes
TODO A7: perfis de doentes mais realistas (sintoma coerente com idade e sinais vitais).
"""

import random
from dataclasses import dataclass, field

from common import config
from common.mensagens import Tipo
from common.modelos import Especialidade, FichaDoente, SinaisVitais


@dataclass
class Cenario:
    n_doentes: int = 10
    intervalo_medio: float = 6  # minutos simulados entre chegadas
    incidentes: list[dict] = field(default_factory=list)


CENARIOS = {
    "normal": Cenario(),
    "pico": Cenario(n_doentes=30, intervalo_medio=2),
    "avaria": Cenario(
        incidentes=[
            {
                "minuto": 15,
                "tipo": Tipo.AVARIA,
                "para": config.EXAMES,
                "dados": {"exame": "analises", "duracao": 60},
            }
        ]
    ),
    "falta_medico": Cenario(
        incidentes=[
            {
                "minuto": 15,
                "tipo": Tipo.FALTA_MEDICO,
                "para": config.CONSULTORIOS[Especialidade.MEDICINA_INTERNA],
                "dados": {"duracao": 60},
            }
        ]
    ),
    # TESTE da A6: apagar quando o Gestor já enviar a contingência
    "teste_contingencia": Cenario(
        n_doentes=30,
        intervalo_medio=2,
        incidentes=[
            {
                "minuto": 20,
                "tipo": Tipo.CONTINGENCIA,
                "para": config.TRIAGEM,
                "dados": {"ativa": True, "cores": [4, 5], "motivo": "teste"},
            },
            {
                "minuto": 80,
                "tipo": Tipo.CONTINGENCIA,
                "para": config.TRIAGEM,
                "dados": {"ativa": False, "cores": [], "motivo": "teste"},
            },
        ],
    ),
    "greve": Cenario(
        incidentes=[
            {
                "minuto": 10,
                "tipo": Tipo.GREVE,
                "para": config.GESTOR,
                "dados": {"duracao": 90},
            }
        ]
    ),
}


def gerar_doentes(cenario: Cenario, rng: random.Random) -> list[tuple[float, FichaDoente]]:
    """Devolve (minutos a esperar antes da chegada, ficha)."""
    doentes = []
    for i in range(1, cenario.n_doentes + 1):
        ficha = FichaDoente(
            id=f"doente{i}",
            idade=rng.randint(1, 90),
            sintoma=rng.choice(["trauma", "febre", "dor_toracica", "dor_abdominal", "tosse"]),
            sinais=SinaisVitais(
                freq_cardiaca=rng.randint(60, 140),
                spo2=rng.choice([82, 90, 95, 97, 98, 99]),
                temperatura=round(rng.uniform(36, 40), 1),
                dor=rng.randint(0, 9),
            ),
            hora_chegada=0,
        )
        doentes.append((rng.expovariate(1 / cenario.intervalo_medio), ficha))
    return doentes
