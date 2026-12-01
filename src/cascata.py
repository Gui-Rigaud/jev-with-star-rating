"""Simulação offline de cascata A -> C comparada ao escalonamento aleatório."""

from __future__ import annotations

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.config import FIGURES_DIR, MODELOS, PRIMITIVOS_PRINCIPAIS, SEED
from src.metrics_cost_latency import carregar_raw, salvar_tabela
from src.metrics_quality import agregar_voto_majoritario, carregar_dados_validos

LIMIARES_TABELA = (0.5, 0.6, 0.7, 0.8, 0.9)
N_SORTEIOS_ALEATORIO = 200


def simular_cascata() -> pd.DataFrame:
    df_all = carregar_dados_validos()
    df_base = df_all[df_all["variante"] == "base"].copy()
    df_maj = agregar_voto_majoritario(df_base)

    # Custo e latência medidos a partir dos logs (excluindo aquecimento e erros)
    df_raw = carregar_raw(incluir_fallback_generation=False)
    df_ok = df_raw[
        (df_raw["erro"].isna())
        & (~df_raw["aquecimento"].fillna(False).astype(bool))
        & (df_raw["variante"] == "base")
    ]
    custo_1000 = {
        c: float(df_ok[df_ok["condicao"] == c]["custo_reportado_usd"].mean() * 1000.0)
        for c in ("A", "C")
    }
    lat_mediana = {
        c: float(df_ok[df_ok["condicao"] == c]["latencia_s"].median())
        for c in ("A", "C")
    }
    lat_media = {
        c: float(df_ok[df_ok["condicao"] == c]["latencia_s"].mean())
        for c in ("A", "C")
    }

    a_maj = df_maj[df_maj["condicao"] == "A"][
        ["item_id", "primitivo", "acerto_maj", "confianca_media"]
    ].rename(columns={"acerto_maj": "acerto_A", "confianca_media": "conf_A"})
    c_maj = df_maj[df_maj["condicao"] == "C"][
        ["item_id", "primitivo", "acerto_maj"]
    ].rename(columns={"acerto_maj": "acerto_C"})

    pareado = a_maj.merge(c_maj, on=["item_id", "primitivo"], how="inner")

    rng = np.random.default_rng(SEED)
    linhas = []

    for prim in list(PRIMITIVOS_PRINCIPAIS) + ["todos"]:
        sub = pareado if prim == "todos" else pareado[pareado["primitivo"] == prim]
        n = len(sub)
        if n == 0:
            continue
        ac_a = sub["acerto_A"].to_numpy(dtype=float)
        ac_c = sub["acerto_C"].to_numpy(dtype=float)
        conf_a = sub["conf_A"].to_numpy(dtype=float)

        for limiar in (0.0, *LIMIARES_TABELA, 1.01):
            mask_esc = conf_a < limiar
            k_esc = int(mask_esc.sum())
            frac = k_esc / n
            ac_casc = float(np.where(mask_esc, ac_c, ac_a).mean())

            # Baseline aleatório: 200 sorteios escalando exatamente k_esc itens
            if k_esc == 0:
                ac_rand_med, ac_rand_dp = float(ac_a.mean()), 0.0
            elif k_esc == n:
                ac_rand_med, ac_rand_dp = float(ac_c.mean()), 0.0
            else:
                amostras = np.empty(N_SORTEIOS_ALEATORIO, dtype=float)
                for s_i in range(N_SORTEIOS_ALEATORIO):
                    idx_r = rng.choice(n, size=k_esc, replace=False)
                    m_r = np.zeros(n, dtype=bool)
                    m_r[idx_r] = True
                    amostras[s_i] = np.where(m_r, ac_c, ac_a).mean()
                ac_rand_med = float(amostras.mean())
                ac_rand_dp = float(amostras.std(ddof=1))

            custo_esp_1000 = custo_1000["A"] + frac * custo_1000["C"]
            lat_esp_mediana = lat_mediana["A"] + frac * lat_mediana["C"]
            lat_esp_media = lat_media["A"] + frac * lat_media["C"]

            etiqueta_limiar = "0.0 (só A)" if limiar == 0.0 else ("1.0+ (A+C)" if limiar > 1.0 else f"{limiar:.1f}")
            linhas.append(
                {
                    "primitivo": prim,
                    "limiar": etiqueta_limiar,
                    "limiar_num": limiar,
                    "n": int(n),
                    "n_escalados": k_esc,
                    "fracao_escalada": frac,
                    "acuracia_cascata": ac_casc,
                    "acuracia_aleatorio_media": ac_rand_med,
                    "acuracia_aleatorio_dp": ac_rand_dp,
                    "ganho_vs_aleatorio_pp": (ac_casc - ac_rand_med) * 100.0,
                    "custo_1000_esperado_usd": custo_esp_1000,
                    "latencia_mediana_esperada_s": lat_esp_mediana,
                    "latencia_media_esperada_s": lat_esp_media,
                }
            )

    df_casc = pd.DataFrame(linhas)
    # Tabela principal (limiares 0.5..0.9 + extremos de referência)
    salvar_tabela(
        df_casc.drop(columns=["limiar_num"]),
        "cascata",
    )

    # Gráfico: acurácia vs fração escalada (cascata por confiança vs baseline aleatório)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.6), sharey=False)
    for ax, prim in zip(axes, PRIMITIVOS_PRINCIPAIS):
        s = df_casc[df_casc["primitivo"] == prim].sort_values("fracao_escalada")
        xs = s["fracao_escalada"].to_numpy() * 100.0
        yc = s["acuracia_cascata"].to_numpy()
        yr = s["acuracia_aleatorio_media"].to_numpy()
        yr_dp = s["acuracia_aleatorio_dp"].to_numpy()

        ax.plot(xs, yc, marker="o", linewidth=2, color="#1f77b4", label="Cascata por confiança (A -> C)")
        ax.plot(xs, yr, marker="s", linestyle="--", linewidth=1.6, color="#d62728", label="Escalonamento aleatório (200x)")
        ax.fill_between(xs, yr - yr_dp, yr + yr_dp, color="#d62728", alpha=0.15)
        for x, y_val, lim in zip(xs, yc, s["limiar"]):
            if lim in ("0.5", "0.7", "0.9"):
                ax.annotate(f"lim={lim}", xy=(x, y_val), xytext=(4, 5), textcoords="offset points", fontsize=8)
        ax.set_title(f"Primitivo: {prim} (n={int(s['n'].iloc[0])})")
        ax.set_xlabel("Fração escalada para C (%)")
        ax.set_ylabel("Acurácia")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8, loc="lower right")

    fig.suptitle(
        f"Cascata offline {MODELOS['A'].modelo_id} -> {MODELOS['C'].modelo_id} vs. baseline aleatório",
        fontsize=11,
    )
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "cascata.png", dpi=150)
    plt.close(fig)

    return df_casc


def main() -> None:
    df_casc = simular_cascata()
    print("=== Cascata offline (todos os primitivos) ===")
    print(
        df_casc[df_casc["primitivo"] == "todos"]
        .drop(columns=["limiar_num"])
        .to_string(index=False)
    )


if __name__ == "__main__":
    main()
