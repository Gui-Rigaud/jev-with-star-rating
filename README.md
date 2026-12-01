# Experimento: Jev em avaliações com estrelas

Experimento de Criatividade Computacional comparando o modelo System One **Jev** (`typesafe/jev-1.13`, via OpenRouter Decisions API) com dois LLMs com saída JSON estruturada, **B** (`openai/gpt-4.1-nano`) e **C** (`openai/gpt-6-luna`), em três primitivos de decisão (`Score`, `Choice` e `Noul`) sobre avaliações do dataset `Yelp/yelp_review_full` (`n = 200`, 40 itens por nível de estrela, > 150 palavras, `seed = 42`).

## Estrutura

- `data/`: amostra estratificada (`amostra.csv`, `amostra.sha256`), mini-gabarito cego (`mini_gabarito_cego.csv`) e auditoria cega (`auditoria_cega.csv`, `auditoria_mapa.csv`).
- `src/`: scripts do experimento (`config.py`, `prepara_dados.py`, `clients.py`, `run_experiment.py`, `saldo.py`, `metrics_cost_latency.py`, `metrics_quality.py`, `auditoria.py`, `cascata.py`, `report.py`).
- `results/raw/`: saídas brutas em JSONL por condição (append-only).
- `results/tables/`: tabelas em CSV e Markdown.
- `results/figures/`: gráficos (`latencia.png`, `calibracao.png`, `confianca_por_estrela.png`, `cascata.png`).
- `NOTAS.md`: formato das APIs e detalhes do dataset.
- `CRITERIOS.md`: regras de derivação do gabarito, perguntas e âncoras.
- `BARREIRAS.md`: erros e limites encontrados durante a execução.
- `DIARIO_REFORMULACAO.md`: alterações de pergunta e critérios.
- `RELATORIO.md`: relatório final consolidado por `src/report.py`.

## Como reproduzir

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python src/prepara_dados.py
# Preencher data/mini_gabarito_cego.csv antes de rodar os modelos
.venv/bin/python -m src.saldo --etiqueta pre_escala
.venv/bin/python -m src.run_experiment --modo escala --condicoes A B C
.venv/bin/python -m src.run_experiment --modo variacoes --condicoes A B C
.venv/bin/python -m src.saldo --etiqueta pos_escala
.venv/bin/python -m src.metrics_cost_latency
.venv/bin/python -m src.metrics_quality
.venv/bin/python -m src.auditoria --gerar
# Preencher data/auditoria_cega.csv manualmente
.venv/bin/python -m src.auditoria --analisar
.venv/bin/python -m src.cascata
.venv/bin/python -m src.report
```
