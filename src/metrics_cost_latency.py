"""Cálculo de métricas de custo, latência, throughput e conferência de saldo."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.clients import consultar_generation
from src.config import (
    FIGURES_DIR,
    GENERATION_CACHE_PATH,
    MODELOS,
    RAW_DIR,
    SALDO_SNAPSHOTS_PATH,
    TABLES_DIR,
)

CONDICOES = ("A", "B", "C")
PASSADAS_TEMPO_PATH = TABLES_DIR / "passadas_tempo.jsonl"


def fmt_sig(val: float | int | None, sig: int = 3) -> str:
    """Formata número com 2-3 algarismos significativos."""
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return "-"
    if isinstance(val, (int, np.integer)):
        return str(int(val))
    v = float(val)
    if v == 0.0:
        return "0"
    return f"{v:.{sig}g}"


def salvar_tabela(df: pd.DataFrame, nome_base: str) -> tuple[Path, Path]:
    """Grava DataFrame como CSV e Markdown em results/tables/."""
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = TABLES_DIR / f"{nome_base}.csv"
    md_path = TABLES_DIR / f"{nome_base}.md"
    df.to_csv(csv_path, index=False, encoding="utf-8")

    cols = list(df.columns)
    linhas = [
        "| " + " | ".join(cols) + " |",
        "| " + " | ".join("---" for _ in cols) + " |",
    ]
    for _, row in df.iterrows():
        cels = []
        for c in cols:
            v = row[c]
            if isinstance(v, (float, np.floating)):
                cels.append(fmt_sig(float(v), sig=3))
            elif pd.isna(v):
                cels.append("-")
            else:
                cels.append(str(v))
        linhas.append("| " + " | ".join(cels) + " |")
    md_path.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return csv_path, md_path


def _carregar_cache_generation() -> dict[str, Any]:
    if GENERATION_CACHE_PATH.exists():
        return json.loads(GENERATION_CACHE_PATH.read_text(encoding="utf-8"))
    return {}


def _salvar_cache_generation(cache: dict[str, Any]) -> None:
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    GENERATION_CACHE_PATH.write_text(
        json.dumps(cache, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def carregar_raw(incluir_fallback_generation: bool = True) -> pd.DataFrame:
    """Lê todos os registros JSONL de A, B e C e resolve custos faltantes via cache."""
    registros: list[dict[str, Any]] = []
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
                registros.append(rec)

    if not registros:
        raise FileNotFoundError("Nenhum registro encontrado em results/raw/{A,B,C}.jsonl")

    df = pd.DataFrame(registros)

    # Fallback de custo via GET /api/v1/generation?id=... (com cache em disco) se faltar custo_reportado_usd
    if incluir_fallback_generation:
        cache = _carregar_cache_generation()
        cache_alterado = False
        mask_faltante = (
            df["erro"].isna()
            & df["custo_reportado_usd"].isna()
            & df["generation_id"].notna()
        )
        for idx in df[mask_faltante].index:
            gid = str(df.at[idx, "generation_id"])
            if gid not in cache:
                resp = consultar_generation(gid)
                cache[gid] = resp
                cache_alterado = True
            entry = cache[gid]
            body = entry.get("body", {}) if isinstance(entry, dict) else {}
            data = body.get("data", {}) if isinstance(body, dict) else {}
            custo = data.get("total_cost")
            if custo is None:
                custo = data.get("usage")
            if custo is not None:
                df.at[idx, "custo_reportado_usd"] = float(custo)
        if cache_alterado:
            _salvar_cache_generation(cache)

    # Custo estimado por tokens × tabela (de config.py)
    custos_est = []
    for _, row in df.iterrows():
        cond = str(row["condicao"])
        cfg = MODELOS.get(cond)
        tin = row.get("tokens_entrada")
        tout = row.get("tokens_saida")
        if cfg is None or pd.isna(tin) or pd.isna(tout):
            custos_est.append(np.nan)
        else:
            c = (
                float(tin) * cfg.preco_entrada_por_1m_usd / 1e6
                + float(tout) * cfg.preco_saida_por_1m_usd / 1e6
            )
            custos_est.append(c)
    df["custo_estimado_usd"] = custos_est
    return df


def _stats_latencia(serie: pd.Series) -> dict[str, Any]:
    vals = serie.dropna().to_numpy(dtype=float)
    n = len(vals)
    if n == 0:
        return {
            "n": 0,
            "media_s": np.nan,
            "mediana_s": np.nan,
            "p95_s": np.nan,
            "p99_s": np.nan,
            "min_s": np.nan,
            "max_s": np.nan,
            "dp_s": np.nan,
        }
    return {
        "n": int(n),
        "media_s": float(np.mean(vals)),
        "mediana_s": float(np.median(vals)),
        "p95_s": float(np.percentile(vals, 95)),
        "p99_s": float(np.percentile(vals, 99)),
        "min_s": float(np.min(vals)),
        "max_s": float(np.max(vals)),
        "dp_s": float(np.std(vals, ddof=1)) if n > 1 else 0.0,
    }


def calcular_tabelas_latencia(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Calcula estatísticas de latência (excluindo aquecimento e erros) e throughput."""
    valido = df[(df["erro"].isna()) & (~df["aquecimento"].fillna(False).astype(bool))].copy()

    # 1. Por condição (geral, variante base)
    valido_base = valido[valido["variante"] == "base"]
    df_base = df[df["variante"] == "base"]

    linhas_cond = []
    for cond in CONDICOES:
        sub_v = valido_base[valido_base["condicao"] == cond]
        sub_all = df_base[df_base["condicao"] == cond]
        st = _stats_latencia(sub_v["latencia_s"])
        st["condicao"] = cond
        st["modelo"] = MODELOS[cond].modelo_id
        st["n_erros"] = int(sub_all["erro"].notna().sum())
        st["n_aquecimento"] = int(sub_all["aquecimento"].fillna(False).astype(bool).sum())
        linhas_cond.append(st)
    df_lat_cond = pd.DataFrame(linhas_cond)[
        ["condicao", "modelo", "n", "media_s", "mediana_s", "p95_s", "p99_s", "min_s", "max_s", "dp_s", "n_erros", "n_aquecimento"]
    ]

    # 2. Por condição × primitivo (variante base)
    linhas_prim = []
    for cond in CONDICOES:
        for prim in ("score", "choice", "noul"):
            sub_v = valido_base[(valido_base["condicao"] == cond) & (valido_base["primitivo"] == prim)]
            sub_all = df_base[(df_base["condicao"] == cond) & (df_base["primitivo"] == prim)]
            st = _stats_latencia(sub_v["latencia_s"])
            st["condicao"] = cond
            st["primitivo"] = prim
            st["n_erros"] = int(sub_all["erro"].notna().sum())
            linhas_prim.append(st)
    df_lat_prim = pd.DataFrame(linhas_prim)[
        ["condicao", "primitivo", "n", "media_s", "mediana_s", "p95_s", "p99_s", "min_s", "max_s", "dp_s", "n_erros"]
    ]

    # 3. Por condição × modo de execução (variante base)
    linhas_modo = []
    for cond in CONDICOES:
        for modo in ("sequencial", "concorrente"):
            sub_v = valido_base[(valido_base["condicao"] == cond) & (valido_base["modo_execucao"] == modo)]
            sub_all = df_base[(df_base["condicao"] == cond) & (df_base["modo_execucao"] == modo)]
            st = _stats_latencia(sub_v["latencia_s"])
            st["condicao"] = cond
            st["modo_execucao"] = modo
            st["n_erros"] = int(sub_all["erro"].notna().sum())
            linhas_modo.append(st)
    df_lat_modo = pd.DataFrame(linhas_modo)[
        ["condicao", "modo_execucao", "n", "media_s", "mediana_s", "p95_s", "p99_s", "min_s", "max_s", "dp_s", "n_erros"]
    ]

    # 4. Throughput no modo concorrente (a partir de passadas_tempo.jsonl)
    linhas_tp = []
    if PASSADAS_TEMPO_PATH.exists():
        passadas = [
            json.loads(line)
            for line in PASSADAS_TEMPO_PATH.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        df_p = pd.DataFrame(passadas)
        conc = df_p[
            (df_p["modo_execucao"] == "concorrente")
            & (df_p["etiqueta_passada"] == "escala_passada2_concorrente")
        ]
        for cond in CONDICOES:
            sub = conc[conc["condicao"] == cond]
            if sub.empty:
                continue
            n_ok = int(sub["sucessos_agora"].sum())
            n_err = int(sub["erros_agora"].sum())
            t_total = float(sub["tempo_parede_s"].sum())
            tp = (n_ok / t_total) if t_total > 0 else np.nan
            linhas_tp.append(
                {
                    "condicao": cond,
                    "modelo": MODELOS[cond].modelo_id,
                    "n": n_ok,
                    "n_erros": n_err,
                    "tempo_parede_s": t_total,
                    "throughput_chamadas_s": tp,
                    "throughput_chamadas_min": tp * 60.0 if not np.isnan(tp) else np.nan,
                    "workers_final": int(sub["workers_final"].iloc[-1]) if "workers_final" in sub else np.nan,
                    "rpm_limit": sub["rpm_limit"].iloc[-1] if "rpm_limit" in sub else None,
                }
            )
    df_tp = pd.DataFrame(linhas_tp)

    salvar_tabela(df_lat_cond, "latencia_por_condicao")
    salvar_tabela(df_lat_prim, "latencia_por_primitivo")
    salvar_tabela(df_lat_modo, "latencia_por_modo")
    if not df_tp.empty:
        salvar_tabela(df_tp, "throughput_concorrente")

    return {
        "latencia_por_condicao": df_lat_cond,
        "latencia_por_primitivo": df_lat_prim,
        "latencia_por_modo": df_lat_modo,
        "throughput_concorrente": df_tp,
    }


def calcular_tabelas_custo(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Calcula custo medido, custo estimado, divergência, custo/1000 e conferência de saldo."""
    ok = df[df["erro"].isna()].copy()
    ok_base = ok[ok["variante"] == "base"]

    # 1. Custo por condição (principal = base, e total incluindo variações)
    linhas_cond = []
    for cond in CONDICOES:
        cfg = MODELOS[cond]
        sub_b = ok_base[ok_base["condicao"] == cond]
        sub_all = ok[ok["condicao"] == cond]
        n_b = len(sub_b)
        n_all = len(sub_all)
        custo_med_b = float(sub_b["custo_reportado_usd"].sum())
        custo_est_b = float(sub_b["custo_estimado_usd"].sum())
        custo_med_all = float(sub_all["custo_reportado_usd"].sum())
        custo_est_all = float(sub_all["custo_estimado_usd"].sum())
        div_pct = (
            ((custo_med_all - custo_est_all) / custo_est_all) * 100.0
            if custo_est_all > 0
            else np.nan
        )
        custo_1000_med = (custo_med_b / n_b * 1000.0) if n_b > 0 else np.nan
        custo_1000_est = (custo_est_b / n_b * 1000.0) if n_b > 0 else np.nan
        linhas_cond.append(
            {
                "condicao": cond,
                "modelo": cfg.modelo_id,
                "data_preco": cfg.data_consulta_preco,
                "n": n_b,
                "n_total_com_variacoes": n_all,
                "tokens_in_medio": float(sub_b["tokens_entrada"].mean()) if n_b else np.nan,
                "tokens_out_medio": float(sub_b["tokens_saida"].mean()) if n_b else np.nan,
                "custo_1000_medido_usd": custo_1000_med,
                "custo_1000_estimado_usd": custo_1000_est,
                "custo_total_base_medido_usd": custo_med_b,
                "custo_total_experimento_medido_usd": custo_med_all,
                "custo_total_experimento_estimado_usd": custo_est_all,
                "divergencia_medido_vs_tabela_pct": div_pct,
            }
        )
    df_custo_cond = pd.DataFrame(linhas_cond)

    # 2. Custo por condição × primitivo (base)
    linhas_prim = []
    for cond in CONDICOES:
        for prim in ("score", "choice", "noul"):
            sub = ok_base[(ok_base["condicao"] == cond) & (ok_base["primitivo"] == prim)]
            n = len(sub)
            c_med = float(sub["custo_reportado_usd"].sum())
            c_est = float(sub["custo_estimado_usd"].sum())
            linhas_prim.append(
                {
                    "condicao": cond,
                    "primitivo": prim,
                    "n": n,
                    "tokens_in_medio": float(sub["tokens_entrada"].mean()) if n else np.nan,
                    "tokens_out_medio": float(sub["tokens_saida"].mean()) if n else np.nan,
                    "custo_1000_medido_usd": (c_med / n * 1000.0) if n else np.nan,
                    "custo_1000_estimado_usd": (c_est / n * 1000.0) if n else np.nan,
                    "custo_total_medido_usd": c_med,
                }
            )
    df_custo_prim = pd.DataFrame(linhas_prim)

    # 3. Conferência com saldo (snapshots + soma de todos os raw logs, inclusive arquivados)
    soma_raw_principal = float(ok["custo_reportado_usd"].sum())
    soma_arquivados = 0.0
    n_arquivados = 0
    for arq in sorted(RAW_DIR.glob("*arquivado*.jsonl")):
        with arq.open("r", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                r = json.loads(line)
                if r.get("custo_reportado_usd") is not None:
                    soma_arquivados += float(r["custo_reportado_usd"])
                    n_arquivados += 1

    linhas_saldo = []
    if SALDO_SNAPSHOTS_PATH.exists():
        snaps = [
            json.loads(line)
            for line in SALDO_SNAPSHOTS_PATH.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        if len(snaps) >= 2:
            primeiro = snaps[0]
            ultimo = snaps[-1]
            # Também checa delta desde pre_piloto (exclui smoke test) e desde pre_smoke_test (tudo)
            delta_key_total = (
                float(ultimo["key_usage_usd"]) - float(primeiro["key_usage_usd"])
                if ultimo.get("key_usage_usd") is not None and primeiro.get("key_usage_usd") is not None
                else np.nan
            )
            delta_credits_total = (
                float(ultimo["credits_usage_usd"]) - float(primeiro["credits_usage_usd"])
                if ultimo.get("credits_usage_usd") is not None and primeiro.get("credits_usage_usd") is not None
                else np.nan
            )
            soma_todos_jsonl = soma_raw_principal + soma_arquivados
            dif_usd = delta_key_total - soma_todos_jsonl if not np.isnan(delta_key_total) else np.nan
            dif_pct = (dif_usd / delta_key_total * 100.0) if (delta_key_total and not np.isnan(delta_key_total)) else np.nan
            linhas_saldo.append(
                {
                    "snapshot_inicial": primeiro.get("etiqueta"),
                    "snapshot_final": ultimo.get("etiqueta"),
                    "n": int(len(ok) + n_arquivados),
                    "soma_raw_ABC_usd": soma_raw_principal,
                    "soma_arquivados_usd": soma_arquivados,
                    "soma_jsonl_total_usd": soma_todos_jsonl,
                    "delta_key_usage_usd": delta_key_total,
                    "delta_credits_usage_usd": delta_credits_total,
                    "diferenca_saldo_vs_soma_usd": dif_usd,
                    "diferenca_pct": dif_pct,
                }
            )
    df_saldo = pd.DataFrame(linhas_saldo)

    salvar_tabela(df_custo_cond, "custo_por_condicao")
    salvar_tabela(df_custo_prim, "custo_por_primitivo")
    if not df_saldo.empty:
        salvar_tabela(df_saldo, "conferencia_saldo")

    return {
        "custo_por_condicao": df_custo_cond,
        "custo_por_primitivo": df_custo_prim,
        "conferencia_saldo": df_saldo,
    }


def gerar_figura_latencia(df: pd.DataFrame) -> Path:
    """Gera results/figures/latencia.png (boxplot + histograma por condição)."""
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    valido = df[
        (df["erro"].isna())
        & (~df["aquecimento"].fillna(False).astype(bool))
        & (df["variante"] == "base")
    ].copy()

    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    cores = {"A": "#1f77b4", "B": "#ff7f0e", "C": "#2ca02c"}
    rotulos = [
        f"{c}: {MODELOS[c].modelo_id}\n(n={len(valido[valido['condicao'] == c])})"
        for c in CONDICOES
    ]
    dados = [valido[valido["condicao"] == c]["latencia_s"].dropna().to_numpy() for c in CONDICOES]

    # Painel 1: Boxplot (sem outliers extremos distorcendo escala, mas anotando p95)
    bp = axes[0].boxplot(dados, tick_labels=rotulos, patch_artist=True, showfliers=False)
    for patch, c in zip(bp["boxes"], CONDICOES):
        patch.set_facecolor(cores[c])
        patch.set_alpha(0.65)
    for idx, vals in enumerate(dados, start=1):
        if len(vals) > 0:
            med = np.median(vals)
            p95 = np.percentile(vals, 95)
            axes[0].scatter([idx], [p95], color="red", zorder=5, s=28, label="p95" if idx == 1 else "")
            axes[0].annotate(
                f"med={med:.2f}s\np95={p95:.2f}s",
                xy=(idx, p95),
                xytext=(0, 6),
                textcoords="offset points",
                ha="center",
                fontsize=8,
            )
    axes[0].set_title("Latência por condição (sem aquecimento/erros)")
    axes[0].set_ylabel("Latência cliente (s)")
    axes[0].grid(axis="y", alpha=0.3)
    axes[0].legend(loc="upper left", fontsize=8)

    # Painel 2: Histograma truncado no p99 global para visualização clara
    todos = np.concatenate([d for d in dados if len(d) > 0])
    lim_sup = float(np.percentile(todos, 99)) if len(todos) > 0 else 5.0
    bins = np.linspace(0, max(lim_sup, 0.5), 35)
    for c, vals in zip(CONDICOES, dados):
        if len(vals) > 0:
            axes[1].hist(
                np.clip(vals, 0, lim_sup),
                bins=bins,
                alpha=0.45,
                color=cores[c],
                label=f"{c} ({MODELOS[c].modelo_id}, n={len(vals)})",
                density=True,
            )
    axes[1].set_title(f"Distribuição da latência (truncada em p99 = {lim_sup:.2f}s)")
    axes[1].set_xlabel("Latência cliente (s)")
    axes[1].set_ylabel("Densidade")
    axes[1].grid(alpha=0.3)
    axes[1].legend(fontsize=8)

    fig.tight_layout()
    out_path = FIGURES_DIR / "latencia.png"
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    return out_path


def main() -> None:
    df = carregar_raw(incluir_fallback_generation=True)
    t_lat = calcular_tabelas_latencia(df)
    t_custo = calcular_tabelas_custo(df)
    fig_path = gerar_figura_latencia(df)

    print("=== Latência por condição ===")
    print(t_lat["latencia_por_condicao"].to_string(index=False))
    print("\n=== Custo por condição ===")
    print(t_custo["custo_por_condicao"].to_string(index=False))
    if not t_custo["conferencia_saldo"].empty:
        print("\n=== Conferência com saldo ===")
        print(t_custo["conferencia_saldo"].to_string(index=False))
    print(f"\nFigura salva em: {fig_path}")


if __name__ == "__main__":
    main()
