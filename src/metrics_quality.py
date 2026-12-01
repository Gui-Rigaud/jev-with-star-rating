"""Métricas de concordância, calibração, estabilidade, variações e mini-gabarito."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import cohen_kappa_score, confusion_matrix, roc_auc_score

from src.config import (
    AMOSTRA_PATH,
    CHOICE_LABELS_BASE,
    FIGURES_DIR,
    MINI_GABARITO_PATH,
    MODELOS,
    PRIMITIVOS_PRINCIPAIS,
    RAW_DIR,
    SCORE3_LABELS,
    SCORE5_LABELS,
    TABLES_DIR,
    gabarito_para_primitivo,
)
from src.metrics_cost_latency import salvar_tabela

CONDICOES = ("A", "B", "C")


def carregar_dados_validos() -> pd.DataFrame:
    """Lê registros válidos sem erro de A, B e C, deduplicando por chave."""
    registros = []
    for cond in CONDICOES:
        p = RAW_DIR / f"{cond}.jsonl"
        if not p.exists():
            continue
        with p.open("r", encoding="utf-8") as f:
            for line in f:
                s = line.strip()
                if not s:
                    continue
                rec = json.loads(s)
                if rec.get("erro") is not None or rec.get("decisao") is None:
                    continue
                registros.append(rec)

    df_raw = pd.DataFrame(registros)
    # Em caso de retry manual bem-sucedido, mantém o último registro válido da chave
    df_raw = df_raw.drop_duplicates(
        subset=["condicao", "item_id", "primitivo", "repeticao", "variante"],
        keep="last",
    ).reset_index(drop=True)

    df_amostra = pd.read_csv(AMOSTRA_PATH)[["id", "estrelas", "n_palavras"]]
    df = df_raw.merge(df_amostra, left_on="item_id", right_on="id", how="left")

    # Gabarito e acerto por linha
    gabs = []
    acertos = []
    acertos_tol1 = []
    for _, row in df.iterrows():
        prim = str(row["primitivo"])
        est = int(row["estrelas"])
        gab = gabarito_para_primitivo(est, prim)
        dec = row["decisao"]
        if prim == "score":
            dec_norm = int(dec)
            ac = int(dec_norm == int(gab))
            tol1 = int(abs(dec_norm - int(gab)) <= 1)
        else:
            dec_norm = str(dec)
            ac = int(dec_norm == str(gab))
            tol1 = np.nan
        gabs.append(gab)
        acertos.append(ac)
        acertos_tol1.append(tol1)

    df["gabarito"] = gabs
    df["acerto"] = acertos
    df["acerto_erro_le_1"] = acertos_tol1
    return df


def agregar_voto_majoritario(df_base: pd.DataFrame) -> pd.DataFrame:
    """Agrega as 3 repetições por (condicao, item_id, primitivo) via voto majoritário.

    Em caso de empate (3 decisões distintas), desempata pela decisão associada à
    maior confiança entre as repetições (ou menor repetição em empate exato).
    """
    linhas = []
    for (cond, item_id, prim), grp in df_base.groupby(["condicao", "item_id", "primitivo"], sort=False):
        decs = grp["decisao"].tolist()
        confs = grp["confianca"].astype(float).tolist()
        cont = Counter(decs)
        max_votos = max(cont.values())
        candidatos = [d for d, v in cont.items() if v == max_votos]
        if len(candidatos) == 1:
            dec_maj = candidatos[0]
        else:
            # Desempate pela maior confiança observada para o candidato
            melhor_par = max(
                zip(decs, confs),
                key=lambda dc: dc[1],
            )
            dec_maj = melhor_par[0]

        est = int(grp["estrelas"].iloc[0])
        gab = gabarito_para_primitivo(est, str(prim))
        if prim == "score":
            ac = int(int(dec_maj) == int(gab))
            tol1 = int(abs(int(dec_maj) - int(gab)) <= 1)
        else:
            ac = int(str(dec_maj) == str(gab))
            tol1 = np.nan

        mudou = int(len(set(decs)) > 1)
        conf_media = float(np.mean(confs))
        conf_dp = float(np.std(confs, ddof=1)) if len(confs) > 1 else 0.0
        linhas.append(
            {
                "condicao": cond,
                "item_id": item_id,
                "primitivo": prim,
                "estrelas": est,
                "n_reps": len(decs),
                "decisao_maj": dec_maj,
                "gabarito": gab,
                "acerto_maj": ac,
                "acerto_erro_le_1_maj": tol1,
                "confianca_media": conf_media,
                "confianca_dp": conf_dp,
                "mudou_entre_reps": mudou,
            }
        )
    return pd.DataFrame(linhas)


def calcular_concordancia_e_confusao(df_base: pd.DataFrame, df_maj: pd.DataFrame) -> pd.DataFrame:
    """Item 1: concordância (média 3 reps + voto majoritário) e matrizes de confusão."""
    linhas = []
    for cond in CONDICOES:
        for prim in PRIMITIVOS_PRINCIPAIS:
            sub_r = df_base[(df_base["condicao"] == cond) & (df_base["primitivo"] == prim)]
            sub_m = df_maj[(df_maj["condicao"] == cond) & (df_maj["primitivo"] == prim)]
            acc_rep = float(sub_r["acerto"].mean()) if len(sub_r) else np.nan
            acc_maj = float(sub_m["acerto_maj"].mean()) if len(sub_m) else np.nan
            if prim == "score":
                tol1_rep = float(sub_r["acerto_erro_le_1"].mean()) if len(sub_r) else np.nan
                tol1_maj = float(sub_m["acerto_erro_le_1_maj"].mean()) if len(sub_m) else np.nan
                mae_maj = (
                    float(np.mean(np.abs(sub_m["decisao_maj"].astype(int) - sub_m["gabarito"].astype(int))))
                    if len(sub_m)
                    else np.nan
                )
            else:
                tol1_rep, tol1_maj, mae_maj = np.nan, np.nan, np.nan

            linhas.append(
                {
                    "condicao": cond,
                    "modelo": MODELOS[cond].modelo_id,
                    "primitivo": prim,
                    "n": int(len(sub_m)),
                    "n_chamadas": int(len(sub_r)),
                    "acuracia_media_3reps": acc_rep,
                    "acuracia_voto_maj": acc_maj,
                    "erro_le_1_media_3reps": tol1_rep,
                    "erro_le_1_voto_maj": tol1_maj,
                    "mae_score_maj": mae_maj,
                }
            )

    df_conc = pd.DataFrame(linhas)
    salvar_tabela(df_conc, "concordancia_gabarito")

    # Concordância pareada apenas nos itens concluídos por A, B e C simultaneamente
    linhas_par = []
    for prim in PRIMITIVOS_PRINCIPAIS:
        sets_ids = [
            set(df_maj[(df_maj["condicao"] == c) & (df_maj["primitivo"] == prim)]["item_id"])
            for c in CONDICOES
        ]
        comuns = set.intersection(*sets_ids) if sets_ids else set()
        if not comuns:
            continue
        for cond in CONDICOES:
            sub_m = df_maj[
                (df_maj["condicao"] == cond)
                & (df_maj["primitivo"] == prim)
                & (df_maj["item_id"].isin(comuns))
            ]
            tol1 = float(sub_m["acerto_erro_le_1_maj"].mean()) if prim == "score" else np.nan
            linhas_par.append(
                {
                    "condicao": cond,
                    "modelo": MODELOS[cond].modelo_id,
                    "primitivo": prim,
                    "n": int(len(sub_m)),
                    "acuracia_voto_maj": float(sub_m["acerto_maj"].mean()),
                    "erro_le_1_voto_maj": tol1,
                }
            )
    if linhas_par:
        salvar_tabela(pd.DataFrame(linhas_par), "concordancia_pareada_ABC")

    # Matrizes de confusão (Score 5×5 e Choice 3×3, usando voto majoritário)
    for cond in CONDICOES:
        sub_s = df_maj[(df_maj["condicao"] == cond) & (df_maj["primitivo"] == "score")]
        if len(sub_s):
            cm_s = confusion_matrix(
                sub_s["gabarito"].astype(int),
                sub_s["decisao_maj"].astype(int),
                labels=list(SCORE5_LABELS),
            )
            df_cm_s = pd.DataFrame(
                cm_s,
                columns=[f"pred_{i}" for i in SCORE5_LABELS],
            )
            df_cm_s.insert(0, "gabarito", [f"real_{i}" for i in SCORE5_LABELS])
            df_cm_s["n"] = cm_s.sum(axis=1)
            salvar_tabela(df_cm_s, f"confusao_score_{cond}")

        sub_c = df_maj[(df_maj["condicao"] == cond) & (df_maj["primitivo"] == "choice")]
        if len(sub_c):
            cm_c = confusion_matrix(
                sub_c["gabarito"].astype(str),
                sub_c["decisao_maj"].astype(str),
                labels=list(CHOICE_LABELS_BASE),
            )
            df_cm_c = pd.DataFrame(
                cm_c,
                columns=[f"pred_{lbl}" for lbl in CHOICE_LABELS_BASE],
            )
            df_cm_c.insert(0, "gabarito", [f"real_{lbl}" for lbl in CHOICE_LABELS_BASE])
            df_cm_c["n"] = cm_c.sum(axis=1)
            salvar_tabela(df_cm_c, f"confusao_choice_{cond}")

    return df_conc


def calcular_calibracao_e_auroc(df_base: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Itens 2, 3 e 4: tabela de calibração, AUROC e gráfico calibracao.png."""
    faixas = [
        ("<0,5", lambda s: s < 0.5),
        ("0,5–0,8", lambda s: (s >= 0.5) & (s <= 0.8)),
        (">0,8", lambda s: s > 0.8),
    ]
    linhas_cal = []
    for cond in CONDICOES:
        for prim in PRIMITIVOS_PRINCIPAIS:
            sub = df_base[(df_base["condicao"] == cond) & (df_base["primitivo"] == prim)]
            for nome_faixa, fn_mask in faixas:
                fsub = sub[fn_mask(sub["confianca"].astype(float))]
                n = len(fsub)
                acc = float(fsub["acerto"].mean()) if n > 0 else np.nan
                c_med = float(fsub["confianca"].mean()) if n > 0 else np.nan
                linhas_cal.append(
                    {
                        "condicao": cond,
                        "primitivo": prim,
                        "faixa_confianca": nome_faixa,
                        "n": int(n),
                        "confianca_media": c_med,
                        "taxa_acerto": acc,
                        "aviso_n_pequeno": "SIM (n<10)" if n < 10 else "",
                    }
                )
    df_cal = pd.DataFrame(linhas_cal)
    salvar_tabela(df_cal, "calibracao_faixas")

    # AUROC e diferença de confiança entre acertos e erros
    linhas_auc = []
    for cond in CONDICOES:
        for prim in list(PRIMITIVOS_PRINCIPAIS) + ["todos"]:
            sub = df_base[df_base["condicao"] == cond]
            if prim != "todos":
                sub = sub[sub["primitivo"] == prim]
            y = sub["acerto"].astype(int).to_numpy()
            scores = sub["confianca"].astype(float).to_numpy()
            n = len(y)
            n_ac = int((y == 1).sum())
            n_er = int((y == 0).sum())
            if n_ac == 0 or n_er == 0:
                auroc: Any = "indefinido"
            else:
                auroc = float(roc_auc_score(y, scores))
            c_ac = float(scores[y == 1].mean()) if n_ac > 0 else np.nan
            c_er = float(scores[y == 0].mean()) if n_er > 0 else np.nan
            delta = (c_ac - c_er) if (n_ac > 0 and n_er > 0) else np.nan
            linhas_auc.append(
                {
                    "condicao": cond,
                    "modelo": MODELOS[cond].modelo_id,
                    "primitivo": prim,
                    "n": int(n),
                    "n_acertos": n_ac,
                    "n_erros": n_er,
                    "auroc": auroc,
                    "conf_media_acerto": c_ac,
                    "conf_media_erro": c_er,
                    "delta_confianca": delta,
                }
            )
    df_auc = pd.DataFrame(linhas_auc)
    salvar_tabela(df_auc, "auroc_confianca")

    # Gráfico de calibração (3 subgráficos, 1 por primitivo, comparando A, B e C com n anotado)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.8), sharey=True)
    cores = {"A": "#1f77b4", "B": "#ff7f0e", "C": "#2ca02c"}
    marcadores = {"A": "o", "B": "s", "C": "^"}

    for ax, prim in zip(axes, PRIMITIVOS_PRINCIPAIS):
        ax.plot([0, 1], [0, 1], "--", color="gray", linewidth=1, label="Calibração perfeita")
        for cond in CONDICOES:
            sub_c = df_cal[(df_cal["condicao"] == cond) & (df_cal["primitivo"] == prim) & (df_cal["n"] > 0)]
            if sub_c.empty:
                continue
            xs = sub_c["confianca_media"].to_numpy()
            ys = sub_c["taxa_acerto"].to_numpy()
            ns = sub_c["n"].to_numpy()
            ax.plot(
                xs,
                ys,
                marker=marcadores[cond],
                color=cores[cond],
                linewidth=1.8,
                markersize=6,
                label=f"{cond}: {MODELOS[cond].modelo_id}",
            )
            for x, y_val, n_val in zip(xs, ys, ns):
                sufixo = "*" if n_val < 10 else ""
                ax.annotate(
                    f"n={n_val}{sufixo}",
                    xy=(x, y_val),
                    xytext=(4, 5 if cond != "B" else -12),
                    textcoords="offset points",
                    fontsize=7.5,
                    color=cores[cond],
                )
        ax.set_title(f"Primitivo: {prim}")
        ax.set_xlabel("Confiança média na faixa")
        ax.set_xlim(0.0, 1.05)
        ax.set_ylim(0.0, 1.05)
        ax.grid(alpha=0.3)
    axes[0].set_ylabel("Taxa de acerto observada")
    axes[0].legend(loc="lower right", fontsize=8)
    fig.suptitle("Curvas de calibração por condição e primitivo (* indica n < 10)", fontsize=11)
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "calibracao.png", dpi=150)
    plt.close(fig)

    return df_cal, df_auc


def calcular_confianca_por_estrela(df_base: pd.DataFrame) -> pd.DataFrame:
    """Item 5: confiança média e acurácia por estrela (1..5), mais figura."""
    linhas = []
    for cond in CONDICOES:
        for prim in list(PRIMITIVOS_PRINCIPAIS) + ["todos"]:
            sub_c = df_base[df_base["condicao"] == cond]
            if prim != "todos":
                sub_c = sub_c[sub_c["primitivo"] == prim]
            for est in SCORE5_LABELS:
                sub = sub_c[sub_c["estrelas"] == est]
                n = len(sub)
                linhas.append(
                    {
                        "condicao": cond,
                        "primitivo": prim,
                        "estrelas": est,
                        "n": int(n),
                        "confianca_media": float(sub["confianca"].mean()) if n else np.nan,
                        "confianca_dp": float(sub["confianca"].std(ddof=1)) if n > 1 else np.nan,
                        "acuracia": float(sub["acerto"].mean()) if n else np.nan,
                    }
                )
    df_est = pd.DataFrame(linhas)
    salvar_tabela(df_est, "confianca_por_estrela")

    # Gráfico: 2 painéis (confiança média por estrela e acurácia por estrela, todos os primitivos agregados + score)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8))
    cores = {"A": "#1f77b4", "B": "#ff7f0e", "C": "#2ca02c"}
    marcadores = {"A": "o", "B": "s", "C": "^"}

    sub_todos = df_est[df_est["primitivo"] == "todos"]
    for cond in CONDICOES:
        s = sub_todos[sub_todos["condicao"] == cond].sort_values("estrelas")
        axes[0].plot(
            s["estrelas"],
            s["confianca_media"],
            marker=marcadores[cond],
            color=cores[cond],
            linewidth=2,
            label=f"{cond}: {MODELOS[cond].modelo_id} (n/estrela={int(s['n'].iloc[0])})",
        )
        axes[1].plot(
            s["estrelas"],
            s["acuracia"],
            marker=marcadores[cond],
            color=cores[cond],
            linewidth=2,
            label=f"{cond}: {MODELOS[cond].modelo_id}",
        )

    axes[0].set_title("Confiança média por nível de estrela (3 primitivos)")
    axes[0].set_xlabel("Estrelas do autor")
    axes[0].set_ylabel("Confiança média")
    axes[0].set_xticks(list(SCORE5_LABELS))
    axes[0].set_ylim(0.0, 1.05)
    axes[0].grid(alpha=0.3)
    axes[0].legend(fontsize=8)

    axes[1].set_title("Acurácia média por nível de estrela (3 primitivos)")
    axes[1].set_xlabel("Estrelas do autor")
    axes[1].set_ylabel("Acurácia")
    axes[1].set_xticks(list(SCORE5_LABELS))
    axes[1].set_ylim(0.0, 1.05)
    axes[1].grid(alpha=0.3)
    axes[1].legend(fontsize=8)

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "confianca_por_estrela.png", dpi=150)
    plt.close(fig)

    return df_est


def calcular_estabilidade(df_maj: pd.DataFrame) -> pd.DataFrame:
    """Item 6: estabilidade entre as 3 repetições."""
    linhas = []
    for cond in CONDICOES:
        for prim in PRIMITIVOS_PRINCIPAIS:
            sub = df_maj[(df_maj["condicao"] == cond) & (df_maj["primitivo"] == prim) & (df_maj["n_reps"] >= 2)]
            n = len(sub)
            linhas.append(
                {
                    "condicao": cond,
                    "modelo": MODELOS[cond].modelo_id,
                    "primitivo": prim,
                    "n": int(n),
                    "fracao_itens_mudou": float(sub["mudou_entre_reps"].mean()) if n else np.nan,
                    "n_itens_mudou": int(sub["mudou_entre_reps"].sum()) if n else 0,
                    "dp_confianca_medio": float(sub["confianca_dp"].mean()) if n else np.nan,
                    "dp_confianca_max": float(sub["confianca_dp"].max()) if n else np.nan,
                }
            )
    df_stab = pd.DataFrame(linhas)
    salvar_tabela(df_stab, "estabilidade_repeticoes")
    return df_stab


def calcular_variacoes(df_all: pd.DataFrame, df_base: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Item 7: viés de posição Choice, curva Noul, Score 3 vs 5 níveis e alias latest."""
    # 7a. Viés de posição no Choice
    linhas_pos = []
    for cond in CONDICOES:
        sub_perm = df_all[
            (df_all["condicao"] == cond)
            & (df_all["primitivo"] == "choice")
            & (df_all["variante"].str.startswith("ordem_embaralhada_p"))
        ]
        if sub_perm.empty:
            continue
        sub_b1 = df_base[
            (df_base["condicao"] == cond)
            & (df_base["primitivo"] == "choice")
            & (df_base["repeticao"] == 1)
        ][["item_id", "decisao", "confianca"]].rename(
            columns={"decisao": "decisao_base", "confianca": "confianca_base"}
        )
        m = sub_perm.merge(sub_b1, on="item_id", how="inner")
        m["mudou"] = (m["decisao"].astype(str) != m["decisao_base"].astype(str)).astype(int)
        por_item = m.groupby("item_id")["mudou"].max()
        mudou_mask = m["mudou"] == 1
        linhas_pos.append(
            {
                "condicao": cond,
                "modelo": MODELOS[cond].modelo_id,
                "n": int(por_item.shape[0]),
                "n_comparacoes": int(len(m)),
                "pct_itens_mudou_alguma_perm": float(por_item.mean() * 100.0),
                "pct_comparacoes_mudou": float(m["mudou"].mean() * 100.0),
                "conf_media_quando_igual": float(m.loc[~mudou_mask, "confianca"].mean()) if (~mudou_mask).any() else np.nan,
                "conf_media_quando_mudou": float(m.loc[mudou_mask, "confianca"].mean()) if mudou_mask.any() else np.nan,
            }
        )
    df_pos = pd.DataFrame(linhas_pos)
    if not df_pos.empty:
        salvar_tabela(df_pos, "variacao_choice_posicao")

    # 7b. Curva acertos × descartes do Noul para cortes 0.5 / 0.6 / 0.7 / 0.8 / 0.9
    linhas_noul = []
    for cond in CONDICOES:
        sub = df_base[(df_base["condicao"] == cond) & (df_base["primitivo"] == "noul")]
        n_total = len(sub)
        if n_total == 0:
            continue
        for corte in (0.5, 0.6, 0.7, 0.8, 0.9):
            ret = sub[sub["confianca"].astype(float) >= corte]
            n_ret = len(ret)
            n_desc = n_total - n_ret
            linhas_noul.append(
                {
                    "condicao": cond,
                    "corte_confianca": corte,
                    "n": int(n_total),
                    "n_retidos": int(n_ret),
                    "pct_descartados": float(n_desc / n_total * 100.0),
                    "acuracia_retidos": float(ret["acerto"].mean()) if n_ret > 0 else np.nan,
                }
            )
    df_noul = pd.DataFrame(linhas_noul)
    if not df_noul.empty:
        salvar_tabela(df_noul, "curva_noul_cortes")

    # 7c. Score 3 vs 5 níveis nos 40 itens da variação score3
    linhas_s3 = []
    for cond in CONDICOES:
        sub_s3 = df_all[(df_all["condicao"] == cond) & (df_all["variante"] == "score3")]
        if sub_s3.empty:
            continue
        ids_s3 = set(sub_s3["item_id"])
        sub_s5 = df_base[
            (df_base["condicao"] == cond)
            & (df_base["primitivo"] == "score")
            & (df_base["repeticao"] == 1)
            & (df_base["item_id"].isin(ids_s3))
        ].copy()
        # Mapeia decisão de score5 para 3 níveis para comparação justa na mesma escala
        sub_s5["dec_s5_como_3"] = sub_s5["decisao"].astype(int).map(
            lambda s: "baixo" if s <= 2 else ("medio" if s == 3 else "alto")
        )
        sub_s5["gab_3"] = sub_s5["estrelas"].astype(int).map(
            lambda s: "baixo" if s <= 2 else ("medio" if s == 3 else "alto")
        )
        acc_s5_como_3 = float((sub_s5["dec_s5_como_3"] == sub_s5["gab_3"]).mean()) if len(sub_s5) else np.nan
        linhas_s3.append(
            {
                "condicao": cond,
                "modelo": MODELOS[cond].modelo_id,
                "n": int(len(sub_s3)),
                "acuracia_score3": float(sub_s3["acerto"].mean()),
                "confianca_media_score3": float(sub_s3["confianca"].mean()),
                "acuracia_score5_exata": float(sub_s5["acerto"].mean()) if len(sub_s5) else np.nan,
                "acuracia_score5_mapeado_3": acc_s5_como_3,
                "confianca_media_score5": float(sub_s5["confianca"].mean()) if len(sub_s5) else np.nan,
            }
        )
    df_s3 = pd.DataFrame(linhas_s3)
    if not df_s3.empty:
        salvar_tabela(df_s3, "variacao_score3_vs_score5")

    # 7d. Checagem de alias (~typesafe/jev-latest vs typesafe/jev-1.13)
    sub_alias = df_all[(df_all["condicao"] == "A") & (df_all["variante"] == "alias_latest")]
    linhas_alias = []
    if not sub_alias.empty:
        sub_a1 = df_base[(df_base["condicao"] == "A") & (df_base["repeticao"] == 1)][
            ["item_id", "primitivo", "modelo_retornado", "decisao", "confianca", "acerto"]
        ].rename(
            columns={
                "modelo_retornado": "modelo_jev113",
                "decisao": "decisao_jev113",
                "confianca": "confianca_jev113",
                "acerto": "acerto_jev113",
            }
        )
        ma = sub_alias.merge(sub_a1, on=["item_id", "primitivo"], how="inner")
        modelos_latest = sorted(ma["modelo_retornado"].dropna().unique().tolist())
        modelos_fixo = sorted(ma["modelo_jev113"].dropna().unique().tolist())
        concord = (ma["decisao"].astype(str) == ma["decisao_jev113"].astype(str)).mean()
        linhas_alias.append(
            {
                "n": int(len(ma)),
                "modelo_solicitado_alias": "~typesafe/jev-latest",
                "modelo_retornado_alias": ", ".join(modelos_latest),
                "modelo_retornado_fixo": ", ".join(modelos_fixo),
                "taxa_concordancia_decisao": float(concord),
                "acuracia_alias": float(ma["acerto"].mean()),
                "acuracia_jev113": float(ma["acerto_jev113"].mean()),
                "confianca_media_alias": float(ma["confianca"].mean()),
                "confianca_media_jev113": float(ma["confianca_jev113"].mean()),
            }
        )
    df_alias = pd.DataFrame(linhas_alias)
    if not df_alias.empty:
        salvar_tabela(df_alias, "variacao_alias_latest")

    return {
        "variacao_choice_posicao": df_pos,
        "curva_noul_cortes": df_noul,
        "variacao_score3_vs_score5": df_s3,
        "variacao_alias_latest": df_alias,
    }


def calcular_mini_gabarito(df_maj: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Item 8: compara humano vs autor e A/B/C vs humano e vs autor nos 30 itens."""
    df_mini = pd.read_csv(MINI_GABARITO_PATH)[["id", "estrelas_humano"]].copy()
    df_mini["estrelas_humano"] = df_mini["estrelas_humano"].astype(int)
    df_amostra = pd.read_csv(AMOSTRA_PATH)[["id", "estrelas"]]
    df_ha = df_mini.merge(df_amostra, on="id", how="inner")

    # 1. Humano vs Autor por primitivo
    linhas_ha = []
    for prim in PRIMITIVOS_PRINCIPAIS:
        y_aut = [gabarito_para_primitivo(int(s), prim) for s in df_ha["estrelas"]]
        y_hum = [gabarito_para_primitivo(int(s), prim) for s in df_ha["estrelas_humano"]]
        acordo = float(np.mean([a == h for a, h in zip(y_aut, y_hum)]))
        kappa = float(cohen_kappa_score(y_aut, y_hum))
        if prim == "score":
            acordo_tol1 = float(np.mean([abs(int(a) - int(h)) <= 1 for a, h in zip(y_aut, y_hum)]))
            kappa_quad = float(cohen_kappa_score(y_aut, y_hum, weights="quadratic"))
        else:
            acordo_tol1 = np.nan
            kappa_quad = np.nan
        linhas_ha.append(
            {
                "primitivo": prim,
                "n": int(len(df_ha)),
                "acordo_simples": acordo,
                "acordo_erro_le_1": acordo_tol1,
                "kappa_cohen": kappa,
                "kappa_cohen_quadratico": kappa_quad,
            }
        )
    df_ha_res = pd.DataFrame(linhas_ha)
    salvar_tabela(df_ha_res, "mini_gabarito_humano_vs_autor")

    # 2. Modelos (A, B, C) vs Humano e vs Autor nos 30 itens
    ids_30 = set(df_ha["id"])
    df_m30 = df_maj[df_maj["item_id"].isin(ids_30)].merge(
        df_mini, left_on="item_id", right_on="id", how="inner"
    )

    linhas_mod = []
    for cond in CONDICOES:
        for prim in PRIMITIVOS_PRINCIPAIS:
            sub = df_m30[(df_m30["condicao"] == cond) & (df_m30["primitivo"] == prim)]
            n = len(sub)
            if n == 0:
                continue
            gab_hum = [gabarito_para_primitivo(int(s), prim) for s in sub["estrelas_humano"]]
            gab_aut = [gabarito_para_primitivo(int(s), prim) for s in sub["estrelas"]]
            decs = sub["decisao_maj"].tolist()
            if prim == "score":
                decs_cmp = [int(d) for d in decs]
                acc_hum = float(np.mean([d == h for d, h in zip(decs_cmp, gab_hum)]))
                acc_aut = float(np.mean([d == a for d, a in zip(decs_cmp, gab_aut)]))
                tol1_hum = float(np.mean([abs(d - int(h)) <= 1 for d, h in zip(decs_cmp, gab_hum)]))
                tol1_aut = float(np.mean([abs(d - int(a)) <= 1 for d, a in zip(decs_cmp, gab_aut)]))
            else:
                decs_cmp = [str(d) for d in decs]
                acc_hum = float(np.mean([d == str(h) for d, h in zip(decs_cmp, gab_hum)]))
                acc_aut = float(np.mean([d == str(a) for d, a in zip(decs_cmp, gab_aut)]))
                tol1_hum = np.nan
                tol1_aut = np.nan

            linhas_mod.append(
                {
                    "condicao": cond,
                    "modelo": MODELOS[cond].modelo_id,
                    "primitivo": prim,
                    "n": int(n),
                    "acuracia_vs_autor": acc_aut,
                    "acuracia_vs_humano": acc_hum,
                    "erro_le_1_vs_autor": tol1_aut,
                    "erro_le_1_vs_humano": tol1_hum,
                }
            )
    df_mod_res = pd.DataFrame(linhas_mod)
    salvar_tabela(df_mod_res, "mini_gabarito_modelos")
    return df_ha_res, df_mod_res


def main() -> None:
    df_all = carregar_dados_validos()
    df_base = df_all[df_all["variante"] == "base"].copy()
    df_maj = agregar_voto_majoritario(df_base)

    df_conc = calcular_concordancia_e_confusao(df_base, df_maj)
    _, df_auc = calcular_calibracao_e_auroc(df_base)
    calcular_confianca_por_estrela(df_base)
    df_stab = calcular_estabilidade(df_maj)
    calcular_variacoes(df_all, df_base)
    df_ha, df_mod30 = calcular_mini_gabarito(df_maj)

    print("=== Concordância com o gabarito ===")
    print(df_conc.to_string(index=False))
    print("\n=== AUROC da confiança ===")
    print(df_auc.to_string(index=False))
    print("\n=== Estabilidade entre repetições ===")
    print(df_stab.to_string(index=False))
    print("\n=== Mini-gabarito cego: Humano vs Autor ===")
    print(df_ha.to_string(index=False))
    print("\n=== Mini-gabarito cego: Modelos (n=30) ===")
    print(df_mod30.to_string(index=False))


if __name__ == "__main__":
    main()
