# faz os gráficos e a tabela do relatório a partir das simulações de experiencias.py

# python -m simulacao.graficos (gráficos por cor e ocupação do cenário pico)
# python -m simulacao.graficos avaria (os mesmos, mas para outro cenário)

import csv
import sys
from pathlib import Path
from statistics import mean, stdev

import matplotlib

matplotlib.use("Agg")  # grava em ficheiro sem abrir janelas
import matplotlib.pyplot as plt

from simulacao.experiencias import CENARIOS_RELATORIO, PASTA
from simulacao.metricas import (
    CONSULTORIOS,
    CORES,
    SALAS,
    ler_eventos,
    media,
    metricas_por_cor,
    ocupacao,
    percentagem,
    resumir_doentes,
)

SAIDA = Path("graficos")
VARIANTES = [("com", "Com contingência", "#257de0"), ("sem", "Sem contingência", "#f47230")]
CINZENTO = "#52514e"

# percentagem atendida dentro do tempo-alvo
ERS_ALVO = {"LARANJA": 44.2, "AMARELO": 65.0, "VERDE": 77.0, "AZUL": 79.8}

NOMES = {
    "normal": "Normal",
    "pico": "Pico",
    "avaria": "Avaria",
    "falta_medico": "Falta de médico",
    "greve": "Greve",
    "medicina_interna": "Medicina\nInterna",
    "ortopedia": "Ortopedia",
    "pediatria": "Pediatria",
    "raio_x": "Raio-X",
    "tac": "TAC",
    "analises": "Análises",
}


def ler_simulacoes(cenario: str, variante: str) -> list[dict]:
    """Um dicionário por semente, com tudo o que os gráficos precisam."""
    simulacoes = []
    for caminho in sorted(PASTA.glob(f"{cenario}-{variante}-*.csv")):
        eventos = ler_eventos(caminho)
        doentes = resumir_doentes(eventos)
        esperas = [d["espera"] for d in doentes if d["espera"] is not None]
        desistencias = sum(d["saida"] == "desistencia" for d in doentes)
        simulacoes.append(
            {
                "cores": metricas_por_cor(doentes),
                "ocupacao": ocupacao(eventos),
                "espera": media(esperas),
                "desistiram": percentagem(desistencias, len(doentes)),
            }
        )
    return simulacoes


def media_desvio(valores: list[float | None]) -> tuple[float, float]:
    """Média e desvio padrão entre sementes. Ignora as sementes sem valor."""
    valores = [v for v in valores if v is not None]
    if not valores:
        return float("nan"), 0
    return mean(valores), stdev(valores) if len(valores) > 1 else 0


def barras(ax, nomes: list[str], series: dict[str, list[tuple[float, float]]], unidade: str):
    """Duas barras por grupo (com e sem contingência) e o desvio padrão a preto."""
    largura = 0.36
    for i, (variante, legenda, cor) in enumerate(VARIANTES):
        posicoes = [x + (i - 0.5) * (largura + 0.03) for x in range(len(nomes))]
        alturas = [m for m, _ in series[variante]]
        baixo = [min(m, d) for m, d in series[variante]]
        ax.bar(posicoes, alturas, largura, color=cor, label=legenda)
        cima = [min(d, 100 - m) if "%" in unidade else d for m, d in series[variante]]
        ax.errorbar(posicoes, alturas, [baixo, cima], fmt="none", ecolor=CINZENTO, elinewidth=1, capsize=3)
        for x, m, d in zip(posicoes, alturas, cima):
            if m == m:
                ax.annotate(f"{m:.0f}", (x, m + d), (0, 3), textcoords="offset points",
                            ha="center", fontsize=8, color=CINZENTO)
    ax.set_xticks(range(len(nomes)), nomes)
    ax.set_ylabel(unidade)
    ax.set_xlim(-0.6, len(nomes) - 0.4)
    ax.set_ylim(0, max(ax.get_ylim()[1] * 1.08, 1))
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#e1e0d9", linewidth=0.8)
    ax.set_axisbelow(True)


def gravar(fig, nome: str) -> None:
    eixos = fig.axes
    marcas, legendas = eixos[0].get_legend_handles_labels()
    fig.legend(marcas, legendas, loc="outside upper center", ncols=3, frameon=False)
    fig.savefig(SAIDA / f"{nome}.png", dpi=300)
    plt.close(fig)
    print(f"graficos/{nome}.png")


def graficos_por_cor(cenario: str, dados: dict[str, list[dict]]) -> None:
    n = {c: sum(s["cores"][c]["doentes"] for s in dados["com"]) for c in CORES}
    cores = [c for c in CORES if n[c] > 0]  # só as cores que apareceram
    nomes = [f"{c.capitalize()}\n(n={n[c]})" for c in cores]
    for metrica, unidade in [("espera_media", "Espera média (min)"), ("dentro_do_alvo", "Dentro do tempo-alvo (%)")]:
        series = {
            v: [media_desvio([s["cores"][c][metrica] for s in dados[v]]) for c in cores] for v in dados
        }
        fig, ax = plt.subplots(figsize=(7, 4), layout="constrained")
        barras(ax, nomes, series, unidade)
        if metrica == "dentro_do_alvo":
            reais = [c for c in cores if c in ERS_ALVO]
            ax.scatter([cores.index(c) for c in reais], [ERS_ALVO[c] for c in reais], marker="D", s=45, color="#0b0b0b", edgecolor="white",
                       zorder=5, label="Portugal (ERS, 2024)")
        gravar(fig, f"{cenario}_{metrica}")


def grafico_ocupacao(cenario: str, dados: dict[str, list[dict]]) -> None:
    recursos = CONSULTORIOS + SALAS
    series = {v: [media_desvio([s["ocupacao"][r] for s in dados[v]]) for r in recursos] for v in dados}
    fig, ax = plt.subplots(figsize=(7, 4), layout="constrained")
    barras(ax, [NOMES[r] for r in recursos], series, "Ocupação (%)")
    gravar(fig, f"{cenario}_ocupacao")


def grafico_cenarios(todos: dict[str, dict[str, list[dict]]]) -> None:
    fig, eixos = plt.subplots(2, 1, figsize=(7, 6), layout="constrained")
    for ax, metrica, unidade in zip(eixos, ["espera", "desistiram"], ["Espera média (min)", "Desistências (%)"]):
        series = {v: [media_desvio([s[metrica] for s in todos[c][v]]) for c in todos] for v in ("com", "sem")}
        barras(ax, [NOMES.get(c, c) for c in todos], series, unidade)
    gravar(fig, "cenarios")


def tabela(todos: dict[str, dict[str, list[dict]]]) -> None:
    with open(SAIDA / "tabela.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["cenario", "contingencia", "simulacoes", "espera", "desvio", "desistiram_%", "desvio_%"])
        for cenario, dados in todos.items():
            for v, simulacoes in dados.items():
                valores = [*media_desvio([s["espera"] for s in simulacoes]),
                           *media_desvio([s["desistiram"] for s in simulacoes])]
                w.writerow([cenario, v, len(simulacoes), *[f"{x:.1f}" for x in valores]])
    print("graficos/tabela.csv")


if __name__ == "__main__":
    escolhido = sys.argv[1] if len(sys.argv) > 1 else "pico"
    todos = {}
    for cenario in dict.fromkeys([*CENARIOS_RELATORIO, escolhido]):
        dados = {v: ler_simulacoes(cenario, v) for v, _, _ in VARIANTES}
        if dados["com"] and dados["sem"]:
            todos[cenario] = dados
    if escolhido not in todos:
        sys.exit(f"Faltam simulações: corre primeiro python -m simulacao.experiencias --cenarios {escolhido}")

    SAIDA.mkdir(exist_ok=True)
    graficos_por_cor(escolhido, todos[escolhido])
    grafico_ocupacao(escolhido, todos[escolhido])
    grafico_cenarios(todos)
    tabela(todos)