"""Consulta e registra snapshots de uso/saldo da conta OpenRouter."""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

from src.config import (
    OPENROUTER_CREDITS_URL,
    OPENROUTER_KEY_URL,
    ROOT_DIR,
    SALDO_SNAPSHOTS_PATH,
    TABLES_DIR,
)


def carregar_chave_openrouter() -> str:
    """Carrega OPENROUTER_API_KEY do .env sem jamais imprimi-la."""
    load_dotenv(ROOT_DIR / ".env", override=False)
    chave = os.getenv("OPENROUTER_API_KEY", "").strip()
    if not chave:
        raise RuntimeError(
            "Variável OPENROUTER_API_KEY ausente ou vazia no .env / ambiente."
        )
    return chave


def consultar_saldo_api() -> dict[str, Any]:
    """Consulta `/api/v1/key` e tenta `/api/v1/credits` na API do OpenRouter."""
    chave = carregar_chave_openrouter()
    headers = {"Authorization": f"Bearer {chave}"}
    resultado: dict[str, Any] = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "key_status_http": None,
        "key_usage_usd": None,
        "key_usage_daily_usd": None,
        "key_limit_usd": None,
        "key_limit_remaining_usd": None,
        "key_is_free_tier": None,
        "credits_status_http": None,
        "credits_total_usd": None,
        "credits_usage_usd": None,
        "credits_remaining_usd": None,
        "credits_nota": None,
    }

    resp_key = requests.get(OPENROUTER_KEY_URL, headers=headers, timeout=20)
    resultado["key_status_http"] = resp_key.status_code
    if resp_key.status_code == 200:
        data = resp_key.json().get("data", {})
        resultado["key_usage_usd"] = data.get("usage")
        resultado["key_usage_daily_usd"] = data.get("usage_daily")
        resultado["key_limit_usd"] = data.get("limit")
        resultado["key_limit_remaining_usd"] = data.get("limit_remaining")
        resultado["key_is_free_tier"] = data.get("is_free_tier")
    else:
        resultado["key_nota"] = f"HTTP {resp_key.status_code}"

    resp_cred = requests.get(OPENROUTER_CREDITS_URL, headers=headers, timeout=20)
    resultado["credits_status_http"] = resp_cred.status_code
    if resp_cred.status_code == 200:
        cdata = resp_cred.json().get("data", {})
        total_c = cdata.get("total_credits")
        total_u = cdata.get("total_usage")
        resultado["credits_total_usd"] = total_c
        resultado["credits_usage_usd"] = total_u
        if total_c is not None and total_u is not None:
            resultado["credits_remaining_usd"] = round(float(total_c) - float(total_u), 6)
    else:
        resultado["credits_nota"] = (
            f"HTTP {resp_cred.status_code} (endpoint /credits requer management key ou permissao extra)"
        )

    return resultado


def registrar_snapshot(
    etiqueta: str,
    painel_usd: float | None = None,
    caminho: Path = SALDO_SNAPSHOTS_PATH,
) -> dict[str, Any]:
    """Consulta a API e grava um snapshot append-only em JSONL."""
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    snap = consultar_saldo_api()
    snap["etiqueta"] = etiqueta
    if painel_usd is not None:
        snap["painel_saldo_usd"] = float(painel_usd)
    with caminho.open("a", encoding="utf-8") as f:
        f.write(json.dumps(snap, ensure_ascii=False) + "\n")
    return snap


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Registra snapshot de saldo/uso da chave OpenRouter."
    )
    parser.add_argument(
        "--etiqueta",
        required=True,
        help="Nome do momento (ex.: pre_smoke_test, pre_piloto, pos_piloto, pre_escala, pos_escala).",
    )
    parser.add_argument(
        "--painel-usd",
        type=float,
        default=None,
        help="Saldo opcional lido manualmente no painel do OpenRouter (USD).",
    )
    args = parser.parse_args()
    snap = registrar_snapshot(etiqueta=args.etiqueta, painel_usd=args.painel_usd)
    print(json.dumps(snap, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
