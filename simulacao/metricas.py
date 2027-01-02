# espera média por cor, da chegada à primeira chamada
# desistências, ocupação dos médicos e das salas
# gráficos a comparar cenários (com e sem contingência)

# python -m simulacao.metricas resultados/normal.csv

import csv
import sys

CORES = ["VERMELHO", "LARANJA", "AMARELO", "VERDE", "AZUL"]
CONSULTORIOS = ["medicina_interna", "ortopedia", "pediatria"]
SALAS = ["raio_x", "tac", "analises"]

# minutos entre a triagem e a primeira observação médica
TEMPO_ALVO = {"VERMELHO": 0, "LARANJA": 10, "AMARELO": 60, "VERDE": 120, "AZUL": 240}


def ler_eventos(caminho: str) -> list[dict]:
    with open(caminho, encoding="utf-8") as f:
        eventos = list(csv.DictReader(f))
    for e in eventos:
        e["minuto"] = float(e["minuto"])
    return eventos


def resumir_doentes(eventos: list[dict]) -> list[dict]:
    """Uma linha por doente triado: cor, espera e como saiu."""
    doentes = {}
    for e in eventos:
        d = doentes.get(e["doente"])
        if e["evento"] == "triado":
            cor = e["detalhe"].split()[0]
            doentes[e["doente"]] = {
                "cor": cor, "triado": e["minuto"], "espera": None, "piorou": False, "saida": ""
            }
        elif d is None:
            continue
        elif e["evento"] == "chamada" and d["espera"] is None:  # só conta a primeira chamada
            d["espera"] = e["minuto"] - d["triado"]
        elif e["evento"] == "retriado" and d["espera"] is None:
            d["piorou"] = True
        elif e["evento"] == "transferido":  # exame avariado: mandado para outro hospital
            d["saida"] = "transferido"
        elif e["evento"].startswith("saida_") and not d["saida"]:
            d["saida"] = e["evento"].removeprefix("saida_")
    return list(doentes.values())


def media(valores: list[float]) -> float | None:
    return sum(valores) / len(valores) if valores else None


def percentagem(parte: int, total: int) -> float | None:
    return 100 * parte / total if total else None


def metricas_por_cor(doentes: list[dict]) -> dict[str, dict]:
    """A cor é a da chegada. Quem subiu de cor à espera fica fora da espera e do tempo-alvo."""
    resultado = {}
    for cor in CORES:
        grupo = [d for d in doentes if d["cor"] == cor]
        esperas = [d["espera"] for d in grupo if d["espera"] is not None and not d["piorou"]]
        dentro = [t for t in esperas if t <= TEMPO_ALVO[cor] + 1]  # 1 minuto de tolerância
        resultado[cor] = {
            "doentes": len(grupo),
            "espera_media": media(esperas),
            "dentro_do_alvo": percentagem(len(dentro), len(esperas)),
            "desistiram": percentagem(sum(d["saida"] == "desistencia" for d in grupo), len(grupo)),
            "reencaminhados": sum(d["saida"] == "reencaminhado" for d in grupo),
            "transferidos": sum(d["saida"] == "transferido" for d in grupo),
            "pioraram": sum(d["piorou"] for d in grupo),
        }
    return resultado


def duracao(eventos: list[dict]) -> float:
    """Minutos entre a primeira chegada e a última saída."""
    inicio = min(e["minuto"] for e in eventos if e["evento"] == "chegada")
    fim = max(e["minuto"] for e in eventos if e["evento"].startswith("saida_"))
    return fim - inicio


def tempo_ocupado(eventos: list[dict], inicio: str, fim: str, chave) -> dict[str, float]:
    """Soma os minutos entre os eventos `inicio` e `fim` de cada doente, agrupados por `chave`."""
    abertos, total = {}, {}
    for e in eventos:
        if e["evento"] == inicio:
            abertos[e["doente"], chave(e)] = e["minuto"]
        elif e["evento"] == fim:
            comeco = abertos.pop((e["doente"], chave(e)))
            total[chave(e)] = total.get(chave(e), 0) + e["minuto"] - comeco
    return total


def tempo_de_medicos(eventos: list[dict], consultorio: str) -> float:
    """Minutos de médico disponíveis, a contar com faltas e reforços (eventos "medicos=N")."""
    instante = min(e["minuto"] for e in eventos if e["evento"] == "chegada")
    fim = instante + duracao(eventos)
    medicos, total = 2, 0
    for e in eventos:
        if e["agente"] == consultorio and e["detalhe"].startswith("medicos="):
            agora = min(max(e["minuto"], instante), fim)
            total += medicos * (agora - instante)
            instante, medicos = agora, int(e["detalhe"].split("=")[1])
    return total + medicos * (fim - instante)


def ocupacao(eventos: list[dict]) -> dict[str, float | None]:
    """Percentagem do tempo em que cada médico e cada sala estiveram ocupados."""
    consultas = tempo_ocupado(eventos, "chamada", "consulta_fim", lambda e: e["agente"])
    exames = tempo_ocupado(eventos, "exame_inicio", "exame_fim", lambda e: e["detalhe"])
    resultado = {}
    for c in CONSULTORIOS:
        resultado[c] = percentagem(consultas.get(c, 0), tempo_de_medicos(eventos, c))
    for s in SALAS:
        resultado[s] = percentagem(exames.get(s, 0), duracao(eventos))
    return resultado


def escrever(valor: float | None, unidade: str = "") -> str:
    return "-" if valor is None else f"{valor:.0f}{unidade}"


if __name__ == "__main__":
    eventos = ler_eventos(sys.argv[1])
    print(f"{'cor':10}{'doentes':>9}{'espera':>9}{'no alvo':>9}{'desist.':>9}{'reenc.':>8}{'transf.':>9}{'pioraram':>10}")
    for cor, m in metricas_por_cor(resumir_doentes(eventos)).items():
        print(
            f"{cor:10}{m['doentes']:>9}{escrever(m['espera_media'], ' min'):>9}"
            f"{escrever(m['dentro_do_alvo'], '%'):>9}{escrever(m['desistiram'], '%'):>9}"
            f"{m['reencaminhados']:>8}{m['transferidos']:>9}{m['pioraram']:>10}"
        )
    print("\nocupação")
    for nome, valor in ocupacao(eventos).items():
        print(f"{nome:18}{escrever(valor, '%'):>5}")