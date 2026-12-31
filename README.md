# Serviço de Urgência Multiagente

Trabalho de grupo de Sistemas Inteligentes 2026/2027

**Ideia:** um SU resiliente, que continua a funcionar quando falham recursos (avaria de equipamentos, falta de médicos, greve).

Este esqueleto já corre do princípio ao fim: os doentes chegam, são triados, consultados, fazem exames e têm alta. Cada pessoa melhora os seus agentes e testa-os com a versão mínima dos outros.

## Instalar e correr

Python 3.11 a 3.14. O servidor XMPP vem com o SPADE e arranca sozinho.

```
python -m venv .venv
.venv\Scripts\activate            # Windows
source .venv/bin/activate         # Mac/Linux
pip install -r requirements.txt

python main.py --cenario normal   # normal, pico, avaria, falta_medico, greve
python main.py --cenario pico --sem-contingencia
python -m sim.metricas resultados/normal.csv
python -m pytest
```

Linhas `por_implementar` no output indicam mensagens que ainda ninguém trata.

### Servidor XMPP

O servidor é escolhido na variável `SERVIDOR`, em `common/config.py`:

- **Com o Openfire:** pôr o domínio XMPP do Openfire desse computador, em minúsculas. O Openfire tem de estar aberto e permitir o registo automático de contas.
- **Sem o Openfire:** pôr `"localhost"`. É usado o servidor incluído no SPADE, que arranca sozinho. O Openfire tem de estar fechado, porque ambos usam a porta 5222.

## Divisão do trabalho

As tarefas estão marcadas no código como `TODO A1`, `TODO B1`, etc. O peso é uma estimativa relativa do tempo (1 = curta, 3 = longa).

| Pessoa A: Doentes e resultados | Peso | Pessoa B: Atendimento | Peso | Pessoa C: Coordenação | Peso |
|---|---|---|---|---|---|
| A1 Doente como máquina de estados | 2 | B1 Que exame pedir | 1 | C1 Monitorização (ocupação, esperas) | 3 |
| A2 Agravamento dos sinais vitais | 2 | B2 Reordenar fila e desistências | 2 | C2 Contingência por sobrecarga | 2 |
| A3 Desistência | 1 | B3 Exame recusado: alternativa | 2 | C3 Contract Net: pedir médico | 3 |
| A4 Regras de triagem com fonte | 2 | B4 Falta de médico | 1 | C4 Greve | 2 |
| A5 Retriagem | 1 | B5 Contract Net: ceder médico | 3 | C5 Incidentes aleatórios | 1 |
| A6 Reencaminhar doentes | 1 | B6 Avaria de equipamento | 3 | C6 Integração e simulações finais | 2 |
| A7 Gerador de doentes realista | 1 | B7 Estado dos exames ao Gestor | 1 | | |
| A8 Métricas | 1 | | | | |
| A9 Gráficos comparativos | 2 | | | | |
| **Total** | **13** | **Total** | **13** | **Total** | **13** |

**Relatório (máx. 25 páginas):** cada um escreve sobre os seus agentes, mais uma parte comum.
A: domínio, objetivos e resultados. B: arquitetura e diagramas de classes. C: protocolos (diagramas de sequência) e melhorias futuras.

## Mensagens

Cada mensagem tem uma `performative` (a intenção), um `tipo` (o assunto) e dados em JSON. Criam-se com `criar(...)` e leem-se com `ler(...)`, de `common/mensagens.py`.

| De → Para | Performative | Tipo | Dados | Feito? |
|---|---|---|---|---|
| Doente → Triagem | request | triagem | ficha | sim |
| Triagem → Doente | inform | triagem | ficha com cor e senha | sim |
| Triagem → Consultório | request | entrada_fila | ficha | sim |
| Consultório → Doente | inform | chamada | | sim |
| Consultório → Exames | request | exame | doente, exame, cor | sim |
| Exames → Consultório | agree | exame | doente, exame, cor | sim |
| Exames → Consultório | inform | exame | doente, exame, resultado | sim |
| Consultório → Doente | inform | alta | | sim |
| Consultório → Gestor | inform | estado | origem, medicos, ocupados, fila | sim |
| Doente → Triagem | request | retriagem | ficha com novos sinais | A2, A5 |
| Triagem → Consultório | request | atualizar_prioridade | doente, cor | A5, B2 |
| Doente → Consultório | cancel | desistencia | doente | A3, B2 |
| Exames → Consultório | refuse | exame | doente, exame, motivo | B3, B6 |
| Exames → Gestor | inform | estado | origem, salas, filas | B7, C1 |
| Gestor → Triagem | request | contingencia | ativa, cores, motivo | C2, C4, A6 |
| Triagem → Doente | inform | reencaminhado | destino | A6 |
| Gestor → Consultórios | cfp | ceder_medico | para, duracao | C3, B5 |
| Consultório → Gestor | propose ou refuse | ceder_medico | custo (doentes em fila) | B5, C3 |
| Gestor → Consultório | accept-proposal ou reject-proposal | ceder_medico | para, duracao | C3, B5 |
| Consultório → Consultório | inform | ceder_medico | duracao (o médico vai a caminho) | B5 |
| Incidentes → Exames | inform | avaria | exame, duracao | envio sim, B6 |
| Incidentes → Consultório | inform | falta_medico | duracao | envio sim, B4 |
| Incidentes → Gestor | inform | greve | duracao | envio sim, C4 |
| Consultório → Doente | inform | exame | exame | B8, A1 |

## Regras do grupo

- `common/` só se altera com acordo dos 3, porque afeta o código de todos.
- Tempos sempre em minutos simulados, com `await esperar(minutos)`.
- Usar `registar(...)` em tudo o que interessa medir: os gráficos saem daí.
- Um branch por pessoa e pull request para `main`. Antes de juntar: `python main.py` tem de acabar sem doentes presos.
- Os limiares da triagem e os tempos em `config.py` são valores de exemplo. Têm de ser substituídos ou justificados no relatório.
- Anotar onde se usou IA, para a declaração obrigatória. Este esqueleto foi gerado com IA (Claude).
