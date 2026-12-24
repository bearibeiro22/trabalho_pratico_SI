"""registo.py: a função registar, que mostra cada evento no ecrã e o guarda para um CSV."""

import csv
from pathlib import Path

from common.config import agora

eventos: list[dict] = []


def registar(agente: str, evento: str, doente: str = "", detalhe: str = "") -> None:
    linha = {
        "minuto": round(agora(), 1),
        "agente": agente,
        "evento": evento,
        "doente": doente,
        "detalhe": detalhe,
    }
    eventos.append(linha)
    print(f"[{linha['minuto']:6.1f}] {agente:17} {evento:22} {doente:9} {detalhe}")


def guardar(caminho: str) -> None:
    Path(caminho).parent.mkdir(parents=True, exist_ok=True)
    with open(caminho, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["minuto", "agente", "evento", "doente", "detalhe"])
        w.writeheader()
        w.writerows(eventos)
