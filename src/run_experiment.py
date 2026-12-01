"""Execução do experimento (piloto, escala e variações) com gravação append-only em JSONL."""

from __future__ import annotations

import argparse
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.clients import chamar_condicao_a, chamar_condicao_b, chamar_condicao_c
from src.config import (
    ALIAS_LATEST_N_CHAMADAS,
    AMOSTRA_PATH,
    CHOICE_PERMUTACOES,
    MAX_RETRIES,
    MAX_WORKERS_CONCORRENTE,
    MODELOS,
    PILOTO_N_ITENS,
    PRIMITIVOS_PRINCIPAIS,
    RAW_DIR,
    REPETICOES_PADRAO,
    SEED,
    SEQUENCIAL_N_ITENS,
    TABLES_DIR,
    VARIACOES_N_ITENS,
    WARMUP_CHAMADAS_POR_CONDICAO,
)
from src.saldo import registrar_snapshot

PASSADAS_TEMPO_PATH = TABLES_DIR / "passadas_tempo.jsonl"

_CHAMADORES = {
    "A": chamar_condicao_a,
    "B": chamar_condicao_b,
    "C": chamar_condicao_c,
}

_FILE_LOCKS: dict[str, threading.Lock] = {
    "A": threading.Lock(),
    "B": threading.Lock(),
    "C": threading.Lock(),
}


class RateLimiter:
    """Rate limiter thread-safe por intervalo mínimo entre inícios de chamadas."""

    def __init__(self, rpm: float | None) -> None:
        self.min_interval_s = (60.0 / rpm) if (rpm and rpm > 0) else 0.0
        self._lock = threading.Lock()
        self._proximo_slot = 0.0

    def aguardar(self) -> None:
        if self.min_interval_s <= 0:
            return
        with self._lock:
            agora = time.monotonic()
            if agora < self._proximo_slot:
                espera = self._proximo_slot - agora
                self._proximo_slot += self.min_interval_s
            else:
                espera = 0.0
                self._proximo_slot = agora + self.min_interval_s
        if espera > 0:
            time.sleep(espera)


def raw_path(condicao: str) -> Path:
    return RAW_DIR / f"{condicao}.jsonl"


def carregar_chaves_existentes(
    condicao: str,
    incluir_erros: bool = True,
) -> tuple[set[tuple[str, str, str, int, str]], int]:
    """Retorna (conjunto de chaves já executadas, total de registros existentes)."""
    caminho = raw_path(condicao)
    chaves: set[tuple[str, str, str, int, str]] = set()
    total_linhas = 0
    if not caminho.exists():
        return chaves, 0
    with caminho.open("r", encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if not s:
                continue
            total_linhas += 1
            try:
                rec = json.loads(s)
            except json.JSONDecodeError:
                continue
            if not incluir_erros and rec.get("erro") is not None:
                continue
            chave = (
                str(rec.get("condicao")),
                str(rec.get("item_id")),
                str(rec.get("primitivo")),
                int(rec.get("repeticao", 0)),
                str(rec.get("variante", "base")),
            )
            chaves.add(chave)
    return chaves, total_linhas


def gravar_linha_jsonl(condicao: str, registro: dict[str, Any]) -> None:
    """Append thread-safe em results/raw/<condicao>.jsonl."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    caminho = raw_path(condicao)
    linha = json.dumps(registro, ensure_ascii=False) + "\n"
    with _FILE_LOCKS[condicao]:
        with caminho.open("a", encoding="utf-8") as f:
            f.write(linha)
            f.flush()


def registrar_tempo_passada(info: dict[str, Any]) -> None:
    """Registra tempo de parede e metadados de cada passada em JSONL."""
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    with PASSADAS_TEMPO_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(info, ensure_ascii=False) + "\n")


def selecionar_subconjunto_estratificado(
    df_amostra: pd.DataFrame,
    n_total: int,
    seed: int = SEED,
) -> pd.DataFrame:
    """Seleciona n_total itens estratificados igualmente pelos 5 níveis de estrela."""
    por_nivel = n_total // 5
    if por_nivel * 5 != n_total:
        raise ValueError(f"n_total={n_total} deve ser múltiplo de 5 para estratificação exata.")
    rng = np.random.default_rng(seed)
    partes = []
    for estrela in range(1, 6):
        sub = df_amostra[df_amostra["estrelas"] == estrela].reset_index(drop=True)
        idx = np.sort(rng.choice(len(sub), size=por_nivel, replace=False))
        partes.append(sub.iloc[idx])
    df_sub = pd.concat(partes, ignore_index=True)
    ordem = rng.permutation(len(df_sub))
    return df_sub.iloc[ordem].reset_index(drop=True)


def _erro_transitorio(res: dict[str, Any]) -> bool:
    """Decide se um erro merece retry com backoff exponencial."""
    if res.get("erro") is None:
        return False
    status = res.get("status_http")
    if status is None:
        return True
    if status == 429 or (500 <= status < 600):
        return True
    return False


def _calcular_espera_retry(res: dict[str, Any], tentativa: int) -> float:
    """Calcula espera de backoff exponencial, respeitando X-RateLimit-Reset em 429."""
    espera_padrao = min(2.0 ** tentativa, 16.0)
    if res.get("status_http") == 429:
        rb = res.get("resposta_bruta")
        if isinstance(rb, dict):
            headers = (
                rb.get("error", {})
                .get("metadata", {})
                .get("headers", {})
            )
            reset_raw = headers.get("X-RateLimit-Reset") if isinstance(headers, dict) else None
            if reset_raw is not None:
                try:
                    reset_s = float(reset_raw) / 1000.0
                    delta = reset_s - time.time() + 1.5
                    if 0.5 <= delta <= 70.0:
                        return delta
                except (TypeError, ValueError):
                    pass
        return max(espera_padrao, 10.0 * tentativa)
    return espera_padrao


def executar_chamada_com_retry(
    condicao: str,
    item_id: str,
    texto: str,
    primitivo: str,
    repeticao: int,
    variante: str,
    modo_execucao: str,
    aquecimento: bool,
    ordem_opcoes: tuple[str, ...] | None = None,
    modelo_id_override: str | None = None,
    limiter: RateLimiter | None = None,
) -> dict[str, Any]:
    """Executa uma chamada com até MAX_RETRIES tentativas e backoff exponencial."""
    fn = _CHAMADORES[condicao]
    ultimo_res: dict[str, Any] = {}
    for tentativa in range(1, MAX_RETRIES + 1):
        if limiter is not None:
            limiter.aguardar()
        res = fn(
            texto_avaliacao=texto,
            primitivo=primitivo,
            ordem_opcoes=ordem_opcoes,
            modelo_id=modelo_id_override,
        )
        ultimo_res = res
        if not _erro_transitorio(res):
            break
        if tentativa < MAX_RETRIES:
            espera = _calcular_espera_retry(res, tentativa)
            time.sleep(espera)

    registro = {
        "timestamp_utc": ultimo_res.get("timestamp_utc"),
        "condicao": condicao,
        "modelo_solicitado": ultimo_res.get("modelo_solicitado"),
        "modelo_retornado": ultimo_res.get("modelo_retornado"),
        "item_id": item_id,
        "primitivo": primitivo,
        "repeticao": repeticao,
        "variante": variante,
        "prompt_enviado": ultimo_res.get("prompt_enviado"),
        "resposta_bruta": ultimo_res.get("resposta_bruta"),
        "decisao": ultimo_res.get("decisao"),
        "confianca": ultimo_res.get("confianca"),
        "tokens_entrada": ultimo_res.get("tokens_entrada"),
        "tokens_saida": ultimo_res.get("tokens_saida"),
        "custo_reportado_usd": ultimo_res.get("custo_reportado_usd"),
        "generation_id": ultimo_res.get("generation_id"),
        "latencia_s": ultimo_res.get("latencia_s"),
        "status_http": ultimo_res.get("status_http"),
        "erro": ultimo_res.get("erro"),
        "modo_execucao": modo_execucao,
        "aquecimento": aquecimento,
    }
    gravar_linha_jsonl(condicao, registro)
    return registro


def _executar_lote_sequencial(
    condicao: str,
    tarefas: list[dict[str, Any]],
    etiqueta_passada: str,
    retry_erros: bool = False,
    rpm_limit: float | None = None,
) -> dict[str, Any]:
    """Executa uma lista de tarefas sequencialmente para uma condição."""
    chaves_existentes, total_anterior = carregar_chaves_existentes(
        condicao, incluir_erros=not retry_erros
    )
    pendentes = [
        t for t in tarefas
        if (condicao, t["item_id"], t["primitivo"], t["repeticao"], t["variante"])
        not in chaves_existentes
    ]

    limiter = RateLimiter(rpm_limit)
    contador_chamadas = total_anterior
    concluidas = 0
    erros = 0
    bloqueado_402 = False
    t0_parede = time.perf_counter()

    for idx, t in enumerate(pendentes, start=1):
        eh_aquecimento = contador_chamadas < WARMUP_CHAMADAS_POR_CONDICAO
        reg = executar_chamada_com_retry(
            condicao=condicao,
            item_id=t["item_id"],
            texto=t["texto"],
            primitivo=t["primitivo"],
            repeticao=t["repeticao"],
            variante=t["variante"],
            modo_execucao="sequencial",
            aquecimento=eh_aquecimento,
            ordem_opcoes=t.get("ordem_opcoes"),
            modelo_id_override=t.get("modelo_id_override"),
            limiter=limiter,
        )
        contador_chamadas += 1
        if reg["erro"] is not None:
            erros += 1
            if reg["status_http"] == 402:
                bloqueado_402 = True
                print(
                    f"[{condicao}] Interrompido por HTTP 402 após {concluidas} sucessos e {erros} erro(s).",
                    flush=True,
                )
                break
        else:
            concluidas += 1
        if idx % 30 == 0 or idx == len(pendentes):
            dt = time.perf_counter() - t0_parede
            print(
                f"[{condicao}][seq] {idx}/{len(pendentes)} (ok={concluidas}, err={erros}, dt={dt:.1f}s)",
                flush=True,
            )

    tempo_parede_s = time.perf_counter() - t0_parede
    resumo = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "etiqueta_passada": etiqueta_passada,
        "condicao": condicao,
        "modo_execucao": "sequencial",
        "workers": 1,
        "rpm_limit": rpm_limit,
        "total_planejado": len(tarefas),
        "ja_existentes": len(tarefas) - len(pendentes),
        "executadas_agora": concluidas + erros,
        "sucessos_agora": concluidas,
        "erros_agora": erros,
        "bloqueado_402": bloqueado_402,
        "tempo_parede_s": round(tempo_parede_s, 4),
    }
    if pendentes:
        registrar_tempo_passada(resumo)
    return resumo


def _executar_lote_concorrente(
    condicao: str,
    tarefas: list[dict[str, Any]],
    etiqueta_passada: str,
    max_workers: int = MAX_WORKERS_CONCORRENTE,
    retry_erros: bool = False,
    rpm_limit: float | None = None,
) -> dict[str, Any]:
    """Executa tarefas concorrentemente com redução automática em caso de 429."""
    chaves_existentes, total_anterior = carregar_chaves_existentes(
        condicao, incluir_erros=not retry_erros
    )
    pendentes = [
        t for t in tarefas
        if (condicao, t["item_id"], t["primitivo"], t["repeticao"], t["variante"])
        not in chaves_existentes
    ]
    if not pendentes:
        return {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "etiqueta_passada": etiqueta_passada,
            "condicao": condicao,
            "modo_execucao": "concorrente",
            "workers_inicial": max_workers,
            "workers_final": max_workers,
            "rpm_limit": rpm_limit,
            "total_planejado": len(tarefas),
            "ja_existentes": len(tarefas),
            "executadas_agora": 0,
            "sucessos_agora": 0,
            "erros_agora": 0,
            "rate_limits_429": 0,
            "bloqueado_402": False,
            "tempo_parede_s": 0.0,
        }

    limiter = RateLimiter(rpm_limit)
    concluidas = 0
    erros = 0
    rate_limits = 0
    bloqueado_402 = False
    workers_atuais = max_workers
    idx_fila = 0
    lock_contador = threading.Lock()
    contador_chamadas = total_anterior

    t0_parede = time.perf_counter()

    while idx_fila < len(pendentes) and not bloqueado_402:
        lote = pendentes[idx_fila : idx_fila + max(workers_atuais * 12, 24)]
        idx_fila += len(lote)
        reducao_necessaria = False

        def _worker(t: dict[str, Any]) -> dict[str, Any]:
            nonlocal contador_chamadas
            with lock_contador:
                eh_aq = contador_chamadas < WARMUP_CHAMADAS_POR_CONDICAO
                contador_chamadas += 1
            return executar_chamada_com_retry(
                condicao=condicao,
                item_id=t["item_id"],
                texto=t["texto"],
                primitivo=t["primitivo"],
                repeticao=t["repeticao"],
                variante=t["variante"],
                modo_execucao="concorrente",
                aquecimento=eh_aq,
                ordem_opcoes=t.get("ordem_opcoes"),
                modelo_id_override=t.get("modelo_id_override"),
                limiter=limiter,
            )

        with ThreadPoolExecutor(max_workers=workers_atuais) as pool:
            futs = [pool.submit(_worker, t) for t in lote]
            for fut in as_completed(futs):
                reg = fut.result()
                if reg["erro"] is not None:
                    erros += 1
                    if reg["status_http"] == 429:
                        rate_limits += 1
                        reducao_necessaria = True
                    elif reg["status_http"] == 402:
                        bloqueado_402 = True
                else:
                    concluidas += 1

        dt = time.perf_counter() - t0_parede
        feitos = concluidas + erros
        print(
            f"[{condicao}][conc] {feitos}/{len(pendentes)} "
            f"(ok={concluidas}, err={erros}, 429={rate_limits}, w={workers_atuais}, dt={dt:.1f}s)",
            flush=True,
        )

        if bloqueado_402:
            print(
                f"[{condicao}] Interrompido por HTTP 402 durante passada concorrente.",
                flush=True,
            )
            break
        if reducao_necessaria and workers_atuais > 1:
            workers_atuais = max(1, workers_atuais // 2)
            print(
                f"[{condicao}] Rate limit (HTTP 429) detectado; reduzindo workers para {workers_atuais}.",
                flush=True,
            )
            time.sleep(3.0)

    tempo_parede_s = time.perf_counter() - t0_parede
    resumo = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "etiqueta_passada": etiqueta_passada,
        "condicao": condicao,
        "modo_execucao": "concorrente",
        "workers_inicial": max_workers,
        "workers_final": workers_atuais,
        "rpm_limit": rpm_limit,
        "total_planejado": len(tarefas),
        "ja_existentes": len(tarefas) - len(pendentes),
        "executadas_agora": concluidas + erros,
        "sucessos_agora": concluidas,
        "erros_agora": erros,
        "rate_limits_429": rate_limits,
        "bloqueado_402": bloqueado_402,
        "tempo_parede_s": round(tempo_parede_s, 4),
    }
    registrar_tempo_passada(resumo)
    return resumo


def montar_estimativa_piloto(condicoes: list[str], n_amostra_total: int) -> dict[str, Any]:
    """Calcula tokens médios do piloto e projeta custo total do experimento em escala."""
    chamadas_principais_por_cond = n_amostra_total * len(PRIMITIVOS_PRINCIPAIS) * REPETICOES_PADRAO
    chamadas_var_base = VARIACOES_N_ITENS * (len(CHOICE_PERMUTACOES) + 1)

    estimativas: dict[str, Any] = {}
    custo_total_principal = 0.0
    custo_total_com_variacoes = 0.0

    for cond in condicoes:
        caminho = raw_path(cond)
        recs = []
        if caminho.exists():
            with caminho.open("r", encoding="utf-8") as f:
                for line in f:
                    if not line.strip():
                        continue
                    r = json.loads(line)
                    if r.get("erro") is None and r.get("variante") == "base":
                        recs.append(r)

        cfg = MODELOS[cond]
        n_ok = len(recs)
        if n_ok == 0:
            estimativas[cond] = {"n_piloto_ok": 0, "nota": "Sem chamadas válidas no piloto."}
            continue

        tok_in_med = float(np.mean([r["tokens_entrada"] for r in recs if r["tokens_entrada"] is not None]))
        tok_out_med = float(np.mean([r["tokens_saida"] for r in recs if r["tokens_saida"] is not None]))
        custo_med_reportado = float(
            np.mean([r["custo_reportado_usd"] for r in recs if r["custo_reportado_usd"] is not None])
        )
        custo_med_tabela = (
            tok_in_med * cfg.preco_entrada_por_1m_usd / 1e6
            + tok_out_med * cfg.preco_saida_por_1m_usd / 1e6
        )
        lat_mediana = float(np.median([r["latencia_s"] for r in recs if r["latencia_s"] is not None]))

        chamadas_var = chamadas_var_base + (ALIAS_LATEST_N_CHAMADAS if cond == "A" else 0)
        custo_proj_principal = chamadas_principais_por_cond * custo_med_tabela
        custo_proj_variacoes = chamadas_var * custo_med_tabela

        custo_total_principal += custo_proj_principal
        custo_total_com_variacoes += custo_proj_principal + custo_proj_variacoes

        estimativas[cond] = {
            "modelo_id": cfg.modelo_id,
            "n_piloto_ok": n_ok,
            "tokens_entrada_medio": round(tok_in_med, 1),
            "tokens_saida_medio": round(tok_out_med, 1),
            "latencia_mediana_s": round(lat_mediana, 3),
            "custo_medio_reportado_usd": custo_med_reportado,
            "custo_medio_tabela_usd": custo_med_tabela,
            "custo_por_1000_decisoes_usd": round(custo_med_tabela * 1000, 4),
            "chamadas_principal": chamadas_principais_por_cond,
            "custo_estimado_principal_usd": round(custo_proj_principal, 4),
            "chamadas_variacoes": chamadas_var,
            "custo_estimado_variacoes_usd": round(custo_proj_variacoes, 4),
            "custo_estimado_total_condicao_usd": round(custo_proj_principal + custo_proj_variacoes, 4),
        }

    return {
        "n_amostra_total": n_amostra_total,
        "chamadas_principal_total": chamadas_principais_por_cond * len(condicoes),
        "custo_estimado_principal_total_usd": round(custo_total_principal, 4),
        "custo_estimado_com_variacoes_total_usd": round(custo_total_com_variacoes, 4),
        "por_condicao": estimativas,
    }


def rodar_piloto(
    condicoes: list[str],
    retry_erros: bool = False,
    rpm_limit: float | None = None,
) -> None:
    df_amostra = pd.read_csv(AMOSTRA_PATH)
    df_seq40 = selecionar_subconjunto_estratificado(df_amostra, SEQUENCIAL_N_ITENS, seed=SEED)
    df_piloto = selecionar_subconjunto_estratificado(df_seq40, PILOTO_N_ITENS, seed=SEED)

    tarefas = [
        {
            "item_id": str(row["id"]),
            "texto": str(row["texto"]),
            "primitivo": prim,
            "repeticao": 1,
            "variante": "base",
        }
        for _, row in df_piloto.iterrows()
        for prim in PRIMITIVOS_PRINCIPAIS
    ]

    for cond in condicoes:
        print(f"=== Executando piloto (10 itens × 3 primitivos = 30 chamadas) na condição {cond} ===", flush=True)
        resumo = _executar_lote_sequencial(
            condicao=cond,
            tarefas=tarefas,
            etiqueta_passada="piloto_10_itens",
            retry_erros=retry_erros,
            rpm_limit=rpm_limit,
        )
        print(json.dumps(resumo, indent=2, ensure_ascii=False), flush=True)

    estimativa = montar_estimativa_piloto(condicoes, n_amostra_total=len(df_amostra))
    print("\n=== ESTIMATIVA DE CUSTO EM ESCALA (BASEADA NO PILOTO) ===", flush=True)
    print(json.dumps(estimativa, indent=2, ensure_ascii=False), flush=True)


def rodar_escala(
    condicoes: list[str],
    max_workers: int = MAX_WORKERS_CONCORRENTE,
    retry_erros: bool = False,
    rpm_limit: float | None = None,
    com_snapshot: bool = True,
) -> None:
    df_amostra = pd.read_csv(AMOSTRA_PATH)
    df_seq40 = selecionar_subconjunto_estratificado(df_amostra, SEQUENCIAL_N_ITENS, seed=SEED)
    ids_seq40 = set(df_seq40["id"])

    tarefas_seq = [
        {
            "item_id": str(row["id"]),
            "texto": str(row["texto"]),
            "primitivo": prim,
            "repeticao": 1,
            "variante": "base",
        }
        for _, row in df_seq40.iterrows()
        for prim in PRIMITIVOS_PRINCIPAIS
    ]

    tarefas_conc = []
    for rep in range(1, REPETICOES_PADRAO + 1):
        for _, row in df_amostra.iterrows():
            item_id = str(row["id"])
            if rep == 1 and item_id in ids_seq40:
                continue
            for prim in PRIMITIVOS_PRINCIPAIS:
                tarefas_conc.append(
                    {
                        "item_id": item_id,
                        "texto": str(row["texto"]),
                        "primitivo": prim,
                        "repeticao": rep,
                        "variante": "base",
                    }
                )

    if com_snapshot:
        registrar_snapshot("pre_escala")
    for cond in condicoes:
        # Pacing automático de 19 RPM para C (limite verificado de 20 RPM na conta), salvo override
        rpm_cond = rpm_limit if rpm_limit is not None else (19.0 if cond == "C" else None)
        workers_cond = min(max_workers, 2) if cond == "C" else max_workers
        print(
            f"=== [{cond}] Passada 1 (sequencial, 40 itens × 3 primitivos, rep 1, rpm={rpm_cond}) ===",
            flush=True,
        )
        r_seq = _executar_lote_sequencial(
            condicao=cond,
            tarefas=tarefas_seq,
            etiqueta_passada="escala_passada1_sequencial",
            retry_erros=retry_erros,
            rpm_limit=rpm_cond,
        )
        print(json.dumps(r_seq, indent=2, ensure_ascii=False), flush=True)
        if r_seq.get("bloqueado_402"):
            continue

        print(
            f"=== [{cond}] Passada 2 (concorrente, {len(tarefas_conc)} tarefas, "
            f"workers={workers_cond}, rpm={rpm_cond}) ===",
            flush=True,
        )
        r_conc = _executar_lote_concorrente(
            condicao=cond,
            tarefas=tarefas_conc,
            etiqueta_passada="escala_passada2_concorrente",
            max_workers=workers_cond,
            retry_erros=retry_erros,
            rpm_limit=rpm_cond,
        )
        print(json.dumps(r_conc, indent=2, ensure_ascii=False), flush=True)
    if com_snapshot:
        registrar_snapshot("pos_escala")


def rodar_variacoes(
    condicoes: list[str],
    max_workers: int = MAX_WORKERS_CONCORRENTE,
    retry_erros: bool = False,
    rpm_limit: float | None = None,
) -> None:
    df_amostra = pd.read_csv(AMOSTRA_PATH)
    df_var40 = selecionar_subconjunto_estratificado(df_amostra, VARIACOES_N_ITENS, seed=SEED)
    df_alias10 = selecionar_subconjunto_estratificado(df_var40, ALIAS_LATEST_N_CHAMADAS, seed=SEED)

    for cond in condicoes:
        rpm_cond = rpm_limit if rpm_limit is not None else (19.0 if cond == "C" else None)
        workers_cond = min(max_workers, 2) if cond == "C" else max_workers
        tarefas: list[dict[str, Any]] = []
        # 1. Viés de posição no Choice (3 permutações fixas)
        for p_idx, perm in enumerate(CHOICE_PERMUTACOES, start=1):
            for _, row in df_var40.iterrows():
                tarefas.append(
                    {
                        "item_id": str(row["id"]),
                        "texto": str(row["texto"]),
                        "primitivo": "choice",
                        "repeticao": 1,
                        "variante": f"ordem_embaralhada_p{p_idx}",
                        "ordem_opcoes": perm,
                    }
                )
        # 2. Granularidade do Score (3 níveis)
        for _, row in df_var40.iterrows():
            tarefas.append(
                {
                    "item_id": str(row["id"]),
                    "texto": str(row["texto"]),
                    "primitivo": "score3",
                    "repeticao": 1,
                    "variante": "score3",
                }
            )
        # 3. Checagem de alias (~typesafe/jev-latest, 10 chamadas apenas na condição A)
        if cond == "A":
            for i, (_, row) in enumerate(df_alias10.iterrows()):
                prim = PRIMITIVOS_PRINCIPAIS[i % len(PRIMITIVOS_PRINCIPAIS)]
                tarefas.append(
                    {
                        "item_id": str(row["id"]),
                        "texto": str(row["texto"]),
                        "primitivo": prim,
                        "repeticao": 1,
                        "variante": "alias_latest",
                        "modelo_id_override": MODELOS["A_latest"].modelo_id,
                    }
                )

        print(f"=== [{cond}] Variações ({len(tarefas)} tarefas, rpm={rpm_cond}) ===", flush=True)
        res = _executar_lote_concorrente(
            condicao=cond,
            tarefas=tarefas,
            etiqueta_passada="variacoes",
            max_workers=workers_cond,
            retry_erros=retry_erros,
            rpm_limit=rpm_cond,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Executa piloto, escala ou variações do experimento.")
    parser.add_argument(
        "--modo",
        required=True,
        choices=["piloto", "escala", "variacoes", "estimativa"],
        help="Etapa a executar.",
    )
    parser.add_argument(
        "--condicoes",
        nargs="+",
        default=["A", "B", "C"],
        choices=["A", "B", "C"],
        help="Condições a incluir (padrão: A B C).",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=MAX_WORKERS_CONCORRENTE,
        help="Número máximo de workers na passada concorrente (padrão: 4).",
    )
    parser.add_argument(
        "--rpm-limit",
        type=float,
        default=None,
        help="Limite máximo de requisições por minuto (padrão: 19 para C, ilimitado para A e B).",
    )
    parser.add_argument(
        "--retry-erros",
        action="store_true",
        help="Reexecuta chaves que anteriormente terminaram com erro.",
    )
    parser.add_argument(
        "--sem-snapshot",
        action="store_true",
        help="Não grava snapshots automáticos de saldo pre/pos_escala.",
    )
    args = parser.parse_args()

    if args.modo == "piloto":
        rodar_piloto(args.condicoes, retry_erros=args.retry_erros, rpm_limit=args.rpm_limit)
    elif args.modo == "escala":
        rodar_escala(
            args.condicoes,
            max_workers=args.workers,
            retry_erros=args.retry_erros,
            rpm_limit=args.rpm_limit,
            com_snapshot=not args.sem_snapshot,
        )
    elif args.modo == "variacoes":
        rodar_variacoes(
            args.condicoes,
            max_workers=args.workers,
            retry_erros=args.retry_erros,
            rpm_limit=args.rpm_limit,
        )
    elif args.modo == "estimativa":
        df_amostra = pd.read_csv(AMOSTRA_PATH)
        est = montar_estimativa_piloto(args.condicoes, n_amostra_total=len(df_amostra))
        print(json.dumps(est, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
