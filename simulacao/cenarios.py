# 5 cenários e o gerador aleatório de doentes
# perfis de doentes mais realistas (sintoma coerente com idade e sinais vitais)


import random
from dataclasses import dataclass, field

from common import config
from common.mensagens import Tipo
from common.modelos import Cor, Especialidade, FichaDoente, SinaisVitais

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

# percentagens de doentes por gravidade
PERCENTAGENS = {
    Cor.VERMELHO: 0.3,
    Cor.LARANJA: 10.5,
    Cor.AMARELO: 46.9,
    Cor.VERDE: 38.1,
    Cor.AZUL: 1.6,
}

# sintomas possíveis em cada gravidade
SINTOMAS = {
    Cor.VERMELHO: ["trauma", "febre", "dor_toracica", "dor_abdominal", "tosse"],
    Cor.LARANJA: ["trauma", "febre", "dor_toracica", "dor_abdominal", "tosse"],
    Cor.AMARELO: ["trauma", "febre", "dor_abdominal", "tosse"],
    Cor.VERDE: ["trauma", "febre", "dor_abdominal", "tosse"],
    Cor.AZUL: ["tosse"],
}

# intervalos de cada sinal, de acordo com as regras da Triagem
DOR = {Cor.VERMELHO: (8, 10), Cor.LARANJA: (8, 10), Cor.AMARELO: (5, 7), Cor.VERDE: (1, 4)}
SPO2 = {Cor.VERMELHO: (78, 84), Cor.LARANJA: (85, 91), Cor.AMARELO: (92, 94)}

def gerar_sinais(sintoma: str, gravidade: Cor, idade: int, rng: random.Random) -> SinaisVitais:
    """Parte de um doente estável e altera os sinais que fazem sentido para o sintoma."""
    crianca = idade < 18
    fc = rng.randint(90, 130) if crianca else rng.randint(60, 100)
    s = SinaisVitais(fc, rng.randint(95, 99), round(rng.uniform(36, 37.4), 1), 0)

    if sintoma in ("trauma", "dor_abdominal"):
        s.dor = rng.randint(*DOR[gravidade])
    elif sintoma == "dor_toracica":
        s.dor = rng.randint(3, 10)
    elif sintoma == "febre":
        if gravidade <= Cor.LARANJA:
            s.temperatura = round(rng.uniform(38.5, 40.5), 1)
            if not crianca:  # num adulto, só a febre não chega para Laranja
                s.spo2 = rng.randint(*SPO2[Cor.LARANJA])
        elif gravidade == Cor.AMARELO and not crianca:
            s.temperatura = round(rng.uniform(38.5, 40.5), 1)
        else:
            s.temperatura = round(rng.uniform(37.5, 38.4), 1)
            if gravidade == Cor.AMARELO:  # criança: febre baixa com o coração acelerado
                s.freq_cardiaca = rng.randint(160, 175)
    elif gravidade <= Cor.AMARELO:  # tosse com falta de ar
        s.spo2 = rng.randint(*SPO2[gravidade])
    elif gravidade == Cor.VERDE:  # tosse com temperatura um pouco alta
        s.temperatura = round(rng.uniform(37.5, 38.4), 1)

    if gravidade == Cor.VERMELHO:  # em risco de vida, seja qual for o sintoma
        s.spo2 = rng.randint(*SPO2[Cor.VERMELHO])
        s.freq_cardiaca = rng.randint(130, 170)
    return s


def gerar_doentes(cenario: Cenario, rng: random.Random) -> list[tuple[float, FichaDoente]]:
    """Devolve (minutos a esperar antes da chegada, ficha)."""
    cores = list(PERCENTAGENS)
    pesos = list(PERCENTAGENS.values())
    doentes = []
    for i in range(1, cenario.n_doentes + 1):
        gravidade = rng.choices(cores, pesos)[0]
        sintoma = rng.choice(SINTOMAS[gravidade])
        idade = rng.randint(30, 90) if sintoma == "dor_toracica" else rng.randint(0, 90)
        sinais = gerar_sinais(sintoma, gravidade, idade, rng)
        ficha = FichaDoente(f"doente{i}", idade, sintoma, sinais, hora_chegada=0)
        doentes.append((rng.expovariate(1 / cenario.intervalo_medio), ficha))
    return doentes