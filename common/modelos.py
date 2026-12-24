""" modelos.py: onde estão as definições de cor, especialidade, exame e sinais vitais, e a ficha do doente, que viaja nas mensagens"""

from dataclasses import asdict, dataclass, field
from enum import Enum, IntEnum


class Cor(IntEnum):
    """Prioridade de Manchester. Número menor = mais urgente (dá para ordenar)."""

    VERMELHO = 1
    LARANJA = 2
    AMARELO = 3
    VERDE = 4
    AZUL = 5


class Especialidade(str, Enum):
    MEDICINA_INTERNA = "medicina_interna"
    ORTOPEDIA = "ortopedia"
    PEDIATRIA = "pediatria"


class Exame(str, Enum):
    RAIO_X = "raio_x"
    TAC = "tac"
    ANALISES = "analises"


@dataclass
class SinaisVitais:
    freq_cardiaca: int  # batimentos/min
    spo2: int  # saturação de oxigénio, %
    temperatura: float  # graus Celsius
    dor: int  # 0 a 10


@dataclass
class FichaDoente:
    """A informação de um doente que viaja dentro das mensagens."""

    id: str  # ex.: "doente1"
    idade: int
    sintoma: str  # ex.: "dor_toracica", "trauma", "febre"
    sinais: SinaisVitais
    hora_chegada: float  # minutos simulados
    cor: Cor | None = None  # preenchida pela Triagem
    senha: str | None = None  # preenchida pela Triagem, ex.: "LA003"
    especialidade: Especialidade | None = None  # preenchida pela Triagem
    exames_feitos: list[Exame] = field(default_factory=list)

    def para_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def de_dict(cls, d: dict) -> "FichaDoente":
        d = dict(d)
        d["sinais"] = SinaisVitais(**d["sinais"])
        if d["cor"] is not None:
            d["cor"] = Cor(d["cor"])
        if d["especialidade"] is not None:
            d["especialidade"] = Especialidade(d["especialidade"])
        d["exames_feitos"] = [Exame(e) for e in d["exames_feitos"]]
        return cls(**d)
