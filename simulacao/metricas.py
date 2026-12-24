""" Responsável: PESSOA A

Já faz: espera média por cor, da chegada à primeira chamada.
TODO A8: desistências, ocupação dos médicos e das salas.
TODO A9: gráficos a comparar cenários, com e sem contingência.

Uso: python -m simulacao.metricas resultados/normal.csv
"""

import csv
import sys
from collections import defaultdict


def espera_por_cor(eventos: list[dict]) -> dict[str, float]:
    chegada, vistos, esperas = {}, set(), defaultdict(list)
    for e in eventos:
        if e["evento"] == "chegada":
            chegada[e["doente"]] = float(e["minuto"])
        elif e["evento"] == "chamada" and e["doente"] not in vistos:
            vistos.add(e["doente"])
            esperas[e["detalhe"]].append(float(e["minuto"]) - chegada[e["doente"]])
    return {cor: sum(v) / len(v) for cor, v in esperas.items()}


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as f:
        for cor, media in espera_por_cor(list(csv.DictReader(f))).items():
            print(f"{cor:10} {media:6.1f} min")
