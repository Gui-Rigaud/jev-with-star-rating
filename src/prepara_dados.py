"""Preparação da amostra estratificada e do mini-gabarito cego.

Carrega o split `test` do dataset `Yelp/yelp_review_full`, normaliza escapes
literais (`\\n` e `\\"`), mapeia `label` (0..4) para `estrelas` (1..5),
filtra avaliações com mais de 150 palavras, sorteia `por_nivel` itens por
nível de estrela (padrão: 40 por estrela, 200 no total) com `seed=42`,
salva `data/amostra.csv` e `data/amostra.sha256`, e gera
`data/mini_gabarito_cego.csv` com 30 itens sorteados em ordem aleatória sem
incluir as estrelas do autor.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd
from datasets import load_dataset

DATASET_ID = "Yelp/yelp_review_full"
DATASET_SPLIT = "test"
SEED = 42
MIN_PALAVRAS_EXCLUSIVO = 150
DEFAULT_POR_NIVEL = 40
MINI_GABARITO_N = 30

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
AMOSTRA_PATH = DATA_DIR / "amostra.csv"
SHA256_PATH = DATA_DIR / "amostra.sha256"
MINI_GABARITO_PATH = DATA_DIR / "mini_gabarito_cego.csv"


def normalizar_texto(texto: str) -> str:
    """Converte escapes literais comuns do YelpReviewFull em texto legível."""
    return texto.replace("\\n", "\n").replace('\\"', '"').strip()


def contar_palavras(texto: str) -> int:
    """Conta palavras por separação em espaços em branco."""
    return len(texto.split())


def sha256_arquivo(caminho: Path) -> str:
    """Calcula o hash SHA-256 hexadecimal de um arquivo."""
    h = hashlib.sha256()
    with caminho.open("rb") as f:
        for bloco in iter(lambda: f.read(65536), b""):
            h.update(bloco)
    return h.hexdigest()


def preparar_dados(
    por_nivel: int = DEFAULT_POR_NIVEL,
    mini_n: int = MINI_GABARITO_N,
    seed: int = SEED,
) -> dict[str, object]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    ds = load_dataset(DATASET_ID, split=DATASET_SPLIT)

    # Valida explicitamente o mapeamento 0..4 -> 1..5
    label_names = ds.features["label"].names
    esperado = ["1 star", "2 star", "3 stars", "4 stars", "5 stars"]
    if label_names != esperado:
        raise ValueError(
            f"Mapeamento inesperado em `label`: {label_names!r} (esperado {esperado!r})"
        )

    registros = []
    for idx, row in enumerate(ds):
        texto = normalizar_texto(row["text"])
        n_palavras = contar_palavras(texto)
        if n_palavras > MIN_PALAVRAS_EXCLUSIVO:
            estrelas = int(row["label"]) + 1  # 0..4 -> 1..5
            registros.append(
                {
                    "id": f"yelp_test_{idx:05d}",
                    "texto": texto,
                    "estrelas": estrelas,
                    "n_palavras": n_palavras,
                }
            )

    df_elegiveis = pd.DataFrame(registros)
    rng = np.random.default_rng(seed)

    partes = []
    elegiveis_por_estrela: dict[int, int] = {}
    for estrela in range(1, 6):
        sub = df_elegiveis[df_elegiveis["estrelas"] == estrela].reset_index(drop=True)
        elegiveis_por_estrela[estrela] = len(sub)
        if len(sub) < por_nivel:
            raise ValueError(
                f"Itens insuficientes para {estrela} estrelas: {len(sub)} < {por_nivel}"
            )
        indices = rng.choice(len(sub), size=por_nivel, replace=False)
        indices_ordenados = np.sort(indices)
        partes.append(sub.iloc[indices_ordenados])

    df_amostra = pd.concat(partes, ignore_index=True)
    # Embaralha a ordem da amostra com seed fixa para evitar blocos ordenados por estrela
    ordem_amostra = rng.permutation(len(df_amostra))
    df_amostra = df_amostra.iloc[ordem_amostra].reset_index(drop=True)

    df_amostra.to_csv(
        AMOSTRA_PATH,
        index=False,
        encoding="utf-8",
        quoting=csv.QUOTE_ALL,
        lineterminator="\n",
    )

    digest = sha256_arquivo(AMOSTRA_PATH)
    SHA256_PATH.write_text(f"{digest}  amostra.csv\n", encoding="utf-8")

    # Mini-gabarito cego: 30 itens sorteados aleatoriamente sem reposição em ordem aleatória,
    # sem incluir a coluna `estrelas`.
    rng_mini = np.random.default_rng(seed)
    indices_mini = rng_mini.choice(len(df_amostra), size=mini_n, replace=False)
    df_mini = df_amostra.iloc[indices_mini][["id", "texto"]].copy()
    df_mini["estrelas_humano"] = ""

    df_mini.to_csv(
        MINI_GABARITO_PATH,
        index=False,
        encoding="utf-8",
        quoting=csv.QUOTE_ALL,
        lineterminator="\n",
    )

    return {
        "dataset_id": DATASET_ID,
        "split": DATASET_SPLIT,
        "total_split": len(ds),
        "total_elegiveis": len(df_elegiveis),
        "elegiveis_por_estrela": elegiveis_por_estrela,
        "n_amostra": len(df_amostra),
        "amostra_por_estrela": df_amostra["estrelas"].value_counts().sort_index().to_dict(),
        "min_palavras_amostra": int(df_amostra["n_palavras"].min()),
        "mediana_palavras_amostra": float(df_amostra["n_palavras"].median()),
        "max_palavras_amostra": int(df_amostra["n_palavras"].max()),
        "sha256": digest,
        "n_mini_gabarito": len(df_mini),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepara amostra e mini-gabarito cego.")
    parser.add_argument(
        "--por-nivel",
        type=int,
        default=DEFAULT_POR_NIVEL,
        help="Número de avaliações por nível de estrela (padrão: 40).",
    )
    parser.add_argument(
        "--mini-n",
        type=int,
        default=MINI_GABARITO_N,
        help="Número de itens no mini-gabarito cego (padrão: 30).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=SEED,
        help="Semente aleatória (padrão: 42).",
    )
    args = parser.parse_args()

    resumo = preparar_dados(por_nivel=args.por_nivel, mini_n=args.mini_n, seed=args.seed)
    print("Preparação concluída com sucesso:")
    for k, v in resumo.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
