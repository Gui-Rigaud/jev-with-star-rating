"""Geração e análise da auditoria cega das discordâncias do Jev."""

from __future__ import annotations

import argparse
import csv

import numpy as np
import pandas as pd

from src.config import (
    AMOSTRA_PATH,
    AUDITORIA_CEGA_PATH,
    AUDITORIA_MAPA_PATH,
    SEED,
)
from src.metrics_cost_latency import salvar_tabela
from src.metrics_quality import agregar_voto_majoritario, carregar_dados_validos

VEREDITOS_VALIDOS = ("modelo_errou", "rotulo_discutivel", "ambos_defensaveis")


def gerar_auditoria(n_por_grupo: int = 15, seed: int = SEED) -> dict[str, object]:
    df_all = carregar_dados_validos()
    df_base = df_all[(df_all["variante"] == "base") & (df_all["condicao"] == "A")].copy()
    df_maj = agregar_voto_majoritario(df_base)

    # Discordâncias do Jev no primitivo Score (comparação direta de estrelas 1..5)
    disc = df_maj[(df_maj["primitivo"] == "score") & (df_maj["acerto_maj"] == 0)].copy()
    df_amostra = pd.read_csv(AMOSTRA_PATH)[["id", "texto", "estrelas"]]
    disc = disc.merge(df_amostra, left_on="item_id", right_on="id", how="inner")

    if disc.empty:
        raise RuntimeError("Nenhuma discordância encontrada para o Jev no primitivo score.")

    # Separação em confiança alta (> mediana) e baixa (<= mediana, ou split ordenado na mediana)
    mediana_conf = float(disc["confianca_media"].median())
    alta_pool = disc[disc["confianca_media"] > mediana_conf].reset_index(drop=True)
    baixa_pool = disc[disc["confianca_media"] <= mediana_conf].reset_index(drop=True)

    # Se muitos empates exatos na mediana deixarem `alta_pool` menor que n_por_grupo,
    # particiona pela mediana de rank para manter os grupos de alta vs baixa bem definidos
    if len(alta_pool) < n_por_grupo and len(disc) >= 2 * n_por_grupo:
        ordenado = disc.sort_values(["confianca_media", "item_id"]).reset_index(drop=True)
        meio = len(ordenado) // 2
        baixa_pool = ordenado.iloc[:meio].reset_index(drop=True)
        alta_pool = ordenado.iloc[meio:].reset_index(drop=True)
        mediana_conf = float(baixa_pool["confianca_media"].max())

    rng = np.random.default_rng(seed)
    n_alta = min(n_por_grupo, len(alta_pool))
    n_baixa = min(n_por_grupo, len(baixa_pool))

    sel_alta = alta_pool.iloc[np.sort(rng.choice(len(alta_pool), size=n_alta, replace=False))].copy()
    sel_alta["grupo_confianca"] = "alta"
    sel_baixa = baixa_pool.iloc[np.sort(rng.choice(len(baixa_pool), size=n_baixa, replace=False))].copy()
    sel_baixa["grupo_confianca"] = "baixa"

    selecionados = pd.concat([sel_alta, sel_baixa], ignore_index=True)
    # Embaralha em ordem aleatória com seed fixa
    ordem = rng.permutation(len(selecionados))
    selecionados = selecionados.iloc[ordem].reset_index(drop=True)

    # Arquivo cego (sem confiança e sem grupo)
    df_cego = pd.DataFrame(
        {
            "id": selecionados["item_id"],
            "texto": selecionados["texto"],
            "decisao_jev": selecionados["decisao_maj"].astype(int),
            "gabarito_estrelas": selecionados["gabarito"].astype(int),
            "veredito": "",
        }
    )
    df_cego.to_csv(
        AUDITORIA_CEGA_PATH,
        index=False,
        encoding="utf-8",
        quoting=csv.QUOTE_ALL,
        lineterminator="\n",
    )

    # Mapa separado do arquivo cego
    df_mapa = pd.DataFrame(
        {
            "id": selecionados["item_id"],
            "grupo_confianca": selecionados["grupo_confianca"],
            "confianca_jev": selecionados["confianca_media"],
            "mediana_corte": mediana_conf,
        }
    )
    df_mapa.to_csv(
        AUDITORIA_MAPA_PATH,
        index=False,
        encoding="utf-8",
        quoting=csv.QUOTE_ALL,
        lineterminator="\n",
    )

    return {
        "total_discordancias_score_jev": int(len(disc)),
        "n_selecionados_total": int(len(selecionados)),
        "n_grupo_alta": int(n_alta),
        "n_grupo_baixa": int(n_baixa),
        "arquivo_cego": str(AUDITORIA_CEGA_PATH),
    }


def analisar_auditoria() -> pd.DataFrame:
    df_cego = pd.read_csv(AUDITORIA_CEGA_PATH, keep_default_na=False)
    df_mapa = pd.read_csv(AUDITORIA_MAPA_PATH)

    df_cego["veredito"] = df_cego["veredito"].astype(str).str.strip().str.lower()
    vazios = (df_cego["veredito"] == "").sum()
    if vazios > 0:
        raise ValueError(f"Ainda há {vazios} veredito(s) vazio(s) em {AUDITORIA_CEGA_PATH}.")

    invalidos = sorted(set(df_cego["veredito"]) - set(VEREDITOS_VALIDOS))
    if invalidos:
        raise ValueError(
            f"Veredito(s) inválido(s) encontrados: {invalidos}. Permitidos: {VEREDITOS_VALIDOS}"
        )

    m = df_cego.merge(df_mapa, on="id", how="inner")

    linhas = []
    for grupo in ("alta", "baixa", "todos"):
        sub = m if grupo == "todos" else m[m["grupo_confianca"] == grupo]
        n = len(sub)
        row: dict[str, object] = {
            "grupo_confianca": grupo,
            "n": int(n),
            "confianca_media_jev": float(sub["confianca_jev"].mean()) if n else np.nan,
        }
        for v in VEREDITOS_VALIDOS:
            cnt = int((sub["veredito"] == v).sum())
            row[f"n_{v}"] = cnt
            row[f"pct_{v}"] = float(cnt / n * 100.0) if n else np.nan
        linhas.append(row)

    df_res = pd.DataFrame(linhas)
    salvar_tabela(df_res, "auditoria_resultados")
    return df_res


def main() -> None:
    parser = argparse.ArgumentParser(description="Auditoria cega das discordâncias do Jev.")
    grupo = parser.add_mutually_exclusive_group(required=True)
    grupo.add_argument("--gerar", action="store_true", help="Gera data/auditoria_cega.csv e mapa oculto.")
    grupo.add_argument("--analisar", action="store_true", help="Analisa vereditos preenchidos.")
    args = parser.parse_args()

    if args.gerar:
        resumo = gerar_auditoria()
        print("Auditoria cega gerada (sem revelar grupos/confiança):")
        for k, v in resumo.items():
            print(f"  {k}: {v}")
    else:
        df_res = analisar_auditoria()
        print("Nota: esta auditoria é pós-hoc e mais sujeita a viés que o mini-gabarito cego.")
        print(df_res.to_string(index=False))


if __name__ == "__main__":
    main()
