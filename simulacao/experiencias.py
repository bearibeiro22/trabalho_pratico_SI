# corre vários cenários com várias sementes (com e sem contingência) e guarda um CSV de cada simulação

# python -m simulacao.experiencias (tudo, 5 sementes)
# python -m simulacao.experiencias --cenarios pico --sementes 3 (só um cenário)
# python -m simulacao.experiencias --repetir (corre outra vez o que já existe)

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

PASTA = Path("resultados/experiencias")
CENARIOS_RELATORIO = ["normal", "pico", "avaria", "falta_medico", "greve"]


def ficheiro(cenario: str, com_contingencia: bool, semente: int) -> Path:
    variante = "com" if com_contingencia else "sem"
    return PASTA / f"{cenario}-{variante}-{semente}.csv"


def correr(cenario: str, com_contingencia: bool, semente: int) -> None:
    comando = [sys.executable, "main.py", "--cenario", cenario, "--semente", str(semente)]
    if not com_contingencia:
        comando.append("--sem-contingencia")
    subprocess.run(comando, check=True, stdout=subprocess.DEVNULL)
    sufixo = "" if com_contingencia else "_sem_contingencia"
    shutil.move(f"resultados/{cenario}{sufixo}.csv", ficheiro(cenario, com_contingencia, semente))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cenarios", nargs="+", default=CENARIOS_RELATORIO)
    p.add_argument("--sementes", type=int, default=5, help="quantas sementes: 1, 2, 3...")
    p.add_argument("--repetir", action="store_true")
    args = p.parse_args()

    PASTA.mkdir(parents=True, exist_ok=True)
    lista = [
        (cenario, com, semente)
        for cenario in args.cenarios
        for com in (True, False)
        for semente in range(1, args.sementes + 1)
    ]
    for i, (cenario, com, semente) in enumerate(lista, 1):
        destino = ficheiro(cenario, com, semente)
        if destino.exists() and not args.repetir:
            print(f"[{i}/{len(lista)}] {destino.name} já existe")
            continue
        print(f"[{i}/{len(lista)}] a correr {destino.name}", flush=True)
        correr(cenario, com, semente)