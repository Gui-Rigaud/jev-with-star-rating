"""Montagem do arquivo `RELATORIO.md` a partir das tabelas e figuras em `results/`."""

from __future__ import annotations

import platform
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from src.config import (
    AMOSTRA_SHA256_PATH,
    MODELOS,
    ROOT_DIR,
    SEED,
    TABLES_DIR,
)
from src.metrics_cost_latency import fmt_sig

RELATORIO_PATH = ROOT_DIR / "RELATORIO.md"


def _ler_csv_opcional(nome: str) -> pd.DataFrame | None:
    p = TABLES_DIR / f"{nome}.csv"
    if not p.exists():
        return None
    return pd.read_csv(p)


def _ler_md_opcional(nome: str, motivo_ausencia: str = "Tabela não disponível.") -> str:
    p = TABLES_DIR / f"{nome}.md"
    if not p.exists():
        return f"({motivo_ausencia})"
    return p.read_text(encoding="utf-8").strip()


def _fmt_pct(val: float | None, sig: int = 3) -> str:
    if val is None or pd.isna(val):
        return "-"
    return f"{fmt_sig(float(val) * 100.0, sig=sig)}%"


def _fmt_usd(val: float | None, sig: int = 3) -> str:
    if val is None or pd.isna(val):
        return "-"
    return f"${fmt_sig(float(val), sig=sig)}"


def _montar_tabela_unica(
    df_lat: pd.DataFrame,
    df_custo: pd.DataFrame,
    df_conc: pd.DataFrame,
) -> str:
    linhas = [
        "| Condição | Modelo | n (latência) | Latência mediana (s) | Latência p95 (s) | Custo / 1.000 decisões (USD) | Score exato (n) | Score erro <= 1 (n) | Choice (n) | Noul (n) |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for cond in ("A", "B", "C"):
        r_lat = df_lat[df_lat["condicao"] == cond]
        r_cus = df_custo[df_custo["condicao"] == cond]
        if r_lat.empty or r_cus.empty:
            continue
        rl = r_lat.iloc[0]
        rc = r_cus.iloc[0]

        def _acc(prim: str, col: str = "acuracia_voto_maj") -> str:
            sub = df_conc[(df_conc["condicao"] == cond) & (df_conc["primitivo"] == prim)]
            if sub.empty:
                return "-"
            n_val = int(sub.iloc[0]["n"])
            return f"{_fmt_pct(sub.iloc[0][col], sig=3)} (n={n_val})"

        linhas.append(
            f"| **{cond}** | `{MODELOS[cond].modelo_id}` | {int(rl['n'])} | "
            f"{fmt_sig(rl['mediana_s'], 3)} | {fmt_sig(rl['p95_s'], 3)} | "
            f"{_fmt_usd(rc['custo_1000_medido_usd'], 3)} | "
            f"{_acc('score', 'acuracia_voto_maj')} | {_acc('score', 'erro_le_1_voto_maj')} | "
            f"{_acc('choice')} | {_acc('noul')} |"
        )
    return "\n".join(linhas)


def _paragrafo_confianca(
    df_auc: pd.DataFrame | None,
    df_est: pd.DataFrame | None,
    df_aud: pd.DataFrame | None,
    df_casc: pd.DataFrame | None,
) -> str:
    partes: list[str] = []

    if df_auc is not None:
        sub_t = df_auc[df_auc["primitivo"] == "todos"].set_index("condicao")
        itens_auc = []
        for c in ("A", "B", "C"):
            if c in sub_t.index:
                row = sub_t.loc[c]
                auc_v = row["auroc"]
                auc_txt = fmt_sig(float(auc_v), 3) if str(auc_v) != "indefinido" else "indefinido"
                itens_auc.append(
                    f"{c} (`{MODELOS[c].modelo_id}`, n={int(row['n'])}): AUROC = {auc_txt}, "
                    f"diferença média (acertos - erros) = {fmt_sig(row['delta_confianca'], 2)}"
                )
        partes.append(
            "Na separação entre acertos e erros agregando os três primitivos, os valores de AUROC "
            "e diferença de confiança média foram: " + "; ".join(itens_auc) + "."
        )

    if df_est is not None:
        sub_e = df_est[df_est["primitivo"] == "todos"]
        resumos_e = []
        for c in ("A", "B", "C"):
            sc = sub_e[sub_e["condicao"] == c]
            if sc.empty:
                continue
            extremos = sc[sc["estrelas"].isin([1, 5])]["confianca_media"].mean()
            meio = sc[sc["estrelas"].isin([2, 3, 4])]["confianca_media"].mean()
            queda = extremos - meio
            resumos_e.append(
                f"{c}: {fmt_sig(extremos, 3)} em 1 e 5 estrelas contra {fmt_sig(meio, 3)} em 2 a 4 estrelas "
                f"(queda de {fmt_sig(queda, 2)})"
            )
        partes.append(
            "Por nível de estrela, a confiança média caiu nas avaliações intermediárias (2 a 4 estrelas) "
            "em comparação às extremas (1 e 5 estrelas): " + "; ".join(resumos_e) + "."
        )

    if df_aud is not None and not df_aud.empty:
        alta = df_aud[df_aud["grupo_confianca"] == "alta"]
        baixa = df_aud[df_aud["grupo_confianca"] == "baixa"]
        if not alta.empty and not baixa.empty:
            ra, rb = alta.iloc[0], baixa.iloc[0]
            partes.append(
                f"Na auditoria cega pós-hoc das discordâncias do Jev (alta confiança: n={int(ra['n'])}, "
                f"baixa confiança: n={int(rb['n'])}), `modelo_errou` ocorreu em "
                f"{fmt_sig(ra['pct_modelo_errou'], 3)}% no grupo alta contra {fmt_sig(rb['pct_modelo_errou'], 3)}% "
                f"no grupo baixa; `rotulo_discutivel` e `ambos_defensaveis` somaram "
                f"{fmt_sig(ra['pct_rotulo_discutivel'] + ra['pct_ambos_defensaveis'], 3)}% (alta) contra "
                f"{fmt_sig(rb['pct_rotulo_discutivel'] + rb['pct_ambos_defensaveis'], 3)}% (baixa)."
            )
    else:
        partes.append("A auditoria cega das discordâncias do Jev ainda não foi preenchida.")

    if df_casc is not None and not df_casc.empty:
        ct = df_casc[(df_casc["primitivo"] == "todos") & (df_casc["limiar"].isin(["0.5", "0.6", "0.7", "0.8", "0.9"]))]
        if not ct.empty:
            melhor = ct.loc[ct["ganho_vs_aleatorio_pp"].idxmax()]
            pior = ct.loc[ct["ganho_vs_aleatorio_pp"].idxmin()]
            sinal = (
                "ganho consistente acima do acaso"
                if float(ct["ganho_vs_aleatorio_pp"].min()) > 0.5
                else (
                    "sinal modesto ou misto em relação ao acaso"
                    if float(melhor["ganho_vs_aleatorio_pp"]) > 0.5
                    else "diferença pequena ou inconclusiva frente ao acaso"
                )
            )
            partes.append(
                f"Na cascata offline A para C (n={int(melhor['n'])} decisões pareadas), o ganho sobre o "
                f"escalonamento aleatório de mesma fração variou de "
                f"{fmt_sig(pior['ganho_vs_aleatorio_pp'], 2)} p.p. (limiar {pior['limiar']}) a "
                f"{fmt_sig(melhor['ganho_vs_aleatorio_pp'], 2)} p.p. (limiar {melhor['limiar']}, "
                f"fração escalada de {_fmt_pct(melhor['fracao_escalada'], 3)}), indicando {sinal}."
            )

    return " ".join(partes)


def _incluir_doc_sem_h1(caminho: Path, fallback: str) -> str:
    if not caminho.exists():
        return fallback
    linhas = []
    for line in caminho.read_text(encoding="utf-8").splitlines():
        if line.startswith("# "):
            continue
        if line.startswith("## "):
            linhas.append("### " + line[3:])
        elif line.startswith("### "):
            linhas.append("#### " + line[4:])
        else:
            linhas.append(line)
    return "\n".join(linhas).strip()


def _versoes_principais() -> str:
    req = ROOT_DIR / "requirements.txt"
    alvo = {
        "requests",
        "openai",
        "python-dotenv",
        "datasets",
        "pandas",
        "numpy",
        "matplotlib",
        "scikit-learn",
        "scipy",
    }
    linhas = []
    if req.exists():
        for line in req.read_text(encoding="utf-8").splitlines():
            if "==" in line:
                pkg = line.split("==", 1)[0].strip().lower()
                if pkg in alvo:
                    linhas.append(f"`{line.strip()}`")
    return ", ".join(sorted(linhas)) if linhas else "ver `requirements.txt`"


def gerar_relatorio() -> Path:
    df_lat = _ler_csv_opcional("latencia_por_condicao")
    df_custo = _ler_csv_opcional("custo_por_condicao")
    df_conc = _ler_csv_opcional("concordancia_gabarito")
    df_auc = _ler_csv_opcional("auroc_confianca")
    df_est = _ler_csv_opcional("confianca_por_estrela")
    df_aud = _ler_csv_opcional("auditoria_resultados")
    df_casc = _ler_csv_opcional("cascata")

    if df_lat is None or df_custo is None or df_conc is None:
        raise FileNotFoundError(
            "Execute `src/metrics_cost_latency.py` e `src/metrics_quality.py` antes de `src/report.py`."
        )

    sha256_amostra = (
        AMOSTRA_SHA256_PATH.read_text(encoding="utf-8").strip()
        if AMOSTRA_SHA256_PATH.exists()
        else "não encontrado"
    )
    data_geracao = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    tabela_unica = _montar_tabela_unica(df_lat, df_custo, df_conc)
    texto_confianca = _paragrafo_confianca(df_auc, df_est, df_aud, df_casc)
    texto_reformulacoes = _incluir_doc_sem_h1(
        ROOT_DIR / "DIARIO_REFORMULACAO.md", "Nenhuma reformulação registrada."
    )
    texto_barreiras = _incluir_doc_sem_h1(
        ROOT_DIR / "BARREIRAS.md", "Nenhuma barreira registrada."
    )

    md = f"""# Relatório do Experimento: Jev em Avaliações com Estrelas

Data de compilação dos resultados: {data_geracao} (via `src/report.py`).

## 1. Resumo Comparativo (Tabela Única)

Concordância calculada por voto majoritário sobre a amostra estratificada (`n = 200`, 40 itens por estrela). A latência exclui os 5 pedidos iniciais de aquecimento por condição e registros com erro.

{tabela_unica}

### Concordância no subconjunto pareado comum (itens concluídos em A, B e C)
{_ler_md_opcional("concordancia_pareada_ABC")}

### Detalhamento de custo, latência, estabilidade e mini-gabarito

#### Throughput no modo concorrente
{_ler_md_opcional("throughput_concorrente")}

#### Conferência de custo com o saldo da chave OpenRouter
{_ler_md_opcional("conferencia_saldo")}

#### Estabilidade entre as 3 repetições
{_ler_md_opcional("estabilidade_repeticoes")}

#### Mini-gabarito cego (ruído do rótulo, `n = 30`)
{_ler_md_opcional("mini_gabarito_humano_vs_autor")}

{_ler_md_opcional("mini_gabarito_modelos")}

#### Variações (posição no Choice, Score 3 vs. 5 níveis, curva do Noul e alias `latest`)

As variações extras (`ordem_embaralhada`, `score3` e `alias_latest`) foram interrompidas pelo esgotamento dos créditos gratuitos da conta OpenRouter (`HTTP 402`, ver Seção 5). Abaixo estão os dados disponíveis, incluindo a curva de cortes do `Noul` sobre a coleta principal.

Viés de posição no Choice (parcial, interrompido por HTTP 402):
{_ler_md_opcional("variacao_choice_posicao", "Não executada devido ao bloqueio HTTP 402.")}

Score 3 vs. 5 níveis:
{_ler_md_opcional("variacao_score3_vs_score5", "Não executada devido ao bloqueio HTTP 402.")}

Checagem de alias (`~typesafe/jev-latest`):
{_ler_md_opcional("variacao_alias_latest", "Não executada via Decisions API devido ao bloqueio HTTP 402; no catálogo `GET /api/v1/models?output_modalities=decisions` em 2026-11-30, `~typesafe/jev-latest` já redirecionava para `typesafe/jev-1.14`, diferente de `typesafe/jev-1.13`.")}

Curva acertos x descartes do Noul (dados principais):
{_ler_md_opcional("curva_noul_cortes")}

## 2. Calibração e Confiança por Nível de Estrela

![Latência por condição](results/figures/latencia.png)

![Curvas de calibração por condição e primitivo](results/figures/calibracao.png)

### Tabela de calibração por faixa de confiança (`<0,5`, `0,5-0,8`, `>0,8`)
{_ler_md_opcional("calibracao_faixas")}

![Confiança e acurácia por nível de estrela](results/figures/confianca_por_estrela.png)

### AUROC da confiança (acertos vs. erros)
{_ler_md_opcional("auroc_confianca")}

### Cascata offline (`A -> C`) vs. escalonamento aleatório
![Cascata offline A para C](results/figures/cascata.png)

{_ler_md_opcional("cascata")}

## 3. A confiança significa alguma coisa?

{texto_confianca}

### Resultados da auditoria cega das discordâncias do Jev
Esta auditoria é pós-hoc (condicionada a casos em que o modelo divergiu do autor) e está mais sujeita a viés de julgamento do que o mini-gabarito cego.

{_ler_md_opcional("auditoria_resultados")}

## 4. Reformulações de pergunta mais instrutivas

A tipagem exigida pelo Jev (`score`, `choice`, `noul`) motivou três definições explícitas nas perguntas (aplicadas igualmente em A, B e C em `src/config.py`): (1) no **Score**, detalhar cinco âncoras ordenadas indicando o peso entre elogios e críticas em cada degrau, porque o primitivo avalia descrições ordenadas sem receber números externos; (2) no **Choice**, definir `neutro` como avaliação mista/equilibrada (3 estrelas) e não como texto sem emoção; e (3) no **Noul**, especificar `criteria` binários deixando claro que apenas 4-5 estrelas contam como recomendação (`true`), enquanto 3 estrelas ficam em `false`. Com o bloqueio de créditos (`HTTP 402`), não foi possível rodar variantes `reformulada_vN` depois da coleta para medir separadamente o efeito da redação em B e C.

{texto_reformulacoes}

## 5. Barreiras encontradas

{texto_barreiras}

## 6. Limites do experimento

1. **Rótulo ruidoso:** as estrelas do `Yelp/yelp_review_full` refletem a avaliação subjetiva de cada autor, como medido no mini-gabarito cego (`n = 30`).
2. **Possível contaminação do dataset:** `yelp_review_full` é um benchmark público de 2015 e modelos recentes podem já ter visto parte desses textos durante o treinamento.
3. **Tarefa específica de sentimento:** classificar avaliações com estrelas é uma tarefa comum e relativamente direta; os resultados não se estendem automaticamente a tarefas abertas ou mais complexas.
4. **Amostra estratificada e filtrada:** foram sorteadas exatamente 40 avaliações por nível de estrela (1 a 5) com mais de 150 palavras, o que difere da distribuição natural de notas e comprimentos no Yelp.
5. **Auditoria pós-hoc:** a revisão das 30 discordâncias do Jev ocorre depois de conhecido o desacordo com o autor, sendo mais propensa a viés do que o mini-gabarito cego prévio.
6. **Tamanho de amostra (`n` pequeno):** `n = 200` na amostra principal (e menor em B e C após o bloqueio de créditos), `n = 30` no mini-gabarito e `n = 30` na auditoria geram incerteza estatística relevante, sobretudo em faixas com `n < 10`.
7. **Overhead de rede e roteamento:** a latência medida no cliente (`time.perf_counter()`) inclui rede, TLS e roteamento do OpenRouter até os provedores, não apenas o tempo de inferência. O limite de 20 RPM em `openai/gpt-6-luna` também restringiu o throughput de C.
8. **Deriva do alias `latest`:** no catálogo do OpenRouter, `~typesafe/jev-latest` já aponta para `typesafe/jev-1.14`, diferente da versão fixa `typesafe/jev-1.13`.

## 7. Reprodutibilidade

- **Data:** {data_geracao}
- **Python:** `{platform.python_version()}` ({platform.platform()})
- **Pacotes principais (`requirements.txt`):** {_versoes_principais()}
- **Seed:** `{SEED}`
- **Dataset:** `Yelp/yelp_review_full`, split `test`, revisão `c1f9ee939b7d05667af864ee1cb066393154bf85`
- **SHA-256 de `data/amostra.csv`:** `{sha256_amostra}`
- **Modelos:**
  - Condição A: `{MODELOS['A'].modelo_id}` (preços consultados em `{MODELOS['A'].data_consulta_preco}`)
  - Condição A (alias): `{MODELOS['A_latest'].modelo_id}`
  - Condição B: `{MODELOS['B'].modelo_id}` (preços consultados em `{MODELOS['B'].data_consulta_preco}`)
  - Condição C: `{MODELOS['C'].modelo_id}` (preços consultados em `{MODELOS['C'].data_consulta_preco}`)

### Comandos para reproduzir do zero

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python src/prepara_dados.py
# Preencher data/mini_gabarito_cego.csv manualmente antes das chamadas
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
"""

    RELATORIO_PATH.write_text(md, encoding="utf-8")
    return RELATORIO_PATH


def main() -> None:
    out = gerar_relatorio()
    print(f"Relatório gerado em: {out}")


if __name__ == "__main__":
    main()
