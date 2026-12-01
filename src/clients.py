"""Clientes das condições A (Jev via Decisions API), B e C (Chat Completions)."""

from __future__ import annotations

import argparse
import json
import os
import threading
import time
from datetime import datetime, timezone
from typing import Any

import pandas as pd
import requests
from dotenv import load_dotenv
from openai import APIStatusError, OpenAI

from src.config import (
    AMOSTRA_PATH,
    MINI_GABARITO_PATH,
    MODELOS,
    OPENROUTER_BASE_URL,
    OPENROUTER_DECISIONS_URL,
    OPENROUTER_GENERATION_URL,
    REQUEST_TIMEOUT_S,
    ROOT_DIR,
    SCORE3_LABELS,
    montar_pergunta_jev,
    montar_prompt_llm,
)

_THREAD_LOCAL = threading.local()


def _obter_chave_openrouter() -> str:
    load_dotenv(ROOT_DIR / ".env", override=False)
    chave = os.getenv("OPENROUTER_API_KEY", "").strip()
    if not chave:
        raise RuntimeError(
            "Variável OPENROUTER_API_KEY ausente ou vazia no .env / ambiente."
        )
    return chave


def _sanitizar_erro(msg: str) -> str:
    """Garante que o valor da chave nunca apareça em mensagens de erro."""
    chave = os.getenv("OPENROUTER_API_KEY", "").strip()
    if chave and chave in msg:
        msg = msg.replace(chave, "[REDACTED]")
    return msg


def _obter_requests_session() -> requests.Session:
    sess = getattr(_THREAD_LOCAL, "requests_session", None)
    if sess is None:
        sess = requests.Session()
        _THREAD_LOCAL.requests_session = sess
    return sess


def _obter_openai_client() -> OpenAI:
    client = getattr(_THREAD_LOCAL, "openai_client", None)
    if client is None:
        client = OpenAI(
            api_key=_obter_chave_openrouter(),
            base_url=OPENROUTER_BASE_URL,
            timeout=REQUEST_TIMEOUT_S,
            max_retries=0,  # retries gerenciados explicitamente pelo runner
        )
        _THREAD_LOCAL.openai_client = client
    return client


def _extrair_decisao_confianca_jev(
    primitivo: str,
    answer: dict[str, Any],
) -> tuple[int | str | None, float | None, str | None]:
    """Converte a resposta tipada do Jev em (decisao, confianca, erro)."""
    if not isinstance(answer, dict):
        return None, None, f"Resposta de pergunta inesperada: {type(answer).__name__}"

    ans_type = answer.get("type")
    if ans_type == "refusal":
        return None, None, "refusal"

    if primitivo == "choice":
        decisao = answer.get("choice")
        conf = answer.get("confidence")
        if decisao is None:
            return None, None, "Campo `choice` ausente na resposta do Jev"
        return str(decisao), (float(conf) if conf is not None else None), None

    if primitivo in ("score", "score3"):
        probs = answer.get("probabilities")
        conf = answer.get("confidence")
        if isinstance(probs, dict) and probs:
            # Discretização aprovada: nível mais provável (argmax(probabilities))
            melhor_idx = max(
                ((int(k), float(v)) for k, v in probs.items()),
                key=lambda kv: (kv[1], -kv[0]),
            )[0]
        elif answer.get("score") is not None:
            melhor_idx = int(round(float(answer["score"])))
        else:
            return None, None, "Campos `probabilities` e `score` ausentes na resposta do Jev"

        if primitivo == "score":
            estrela = max(1, min(5, melhor_idx + 1))
            return estrela, (float(conf) if conf is not None else None), None
        idx_clamped = max(0, min(len(SCORE3_LABELS) - 1, melhor_idx))
        return SCORE3_LABELS[idx_clamped], (float(conf) if conf is not None else None), None

    if primitivo == "noul":
        p = answer.get("noul")
        if p is None:
            return None, None, "Campo `noul` ausente na resposta do Jev"
        p_float = float(p)
        decisao = "sim" if p_float >= 0.5 else "nao"
        # Fórmula oficial unificada TypeSafe (docs.typesafe.ai/confidence.md): |2p - 1|
        conf = abs(2.0 * p_float - 1.0)
        return decisao, conf, None

    return None, None, f"Primitivo desconhecido: {primitivo!r}"


def _extrair_decisao_confianca_llm(
    primitivo: str,
    conteudo: str,
) -> tuple[int | str | None, float | None, str | None]:
    """Parseia o JSON estruturado retornado por B ou C."""
    try:
        obj = json.loads(conteudo)
    except json.JSONDecodeError as exc:
        return None, None, f"JSON inválido: {exc}"

    if not isinstance(obj, dict):
        return None, None, f"JSON não é objeto: {type(obj).__name__}"

    conf_raw = obj.get("confianca")
    try:
        conf = float(conf_raw)
        if not (0.0 <= conf <= 1.0):
            return None, None, f"Confiança fora de [0, 1]: {conf}"
    except (TypeError, ValueError):
        return None, None, f"Confiança inválida: {conf_raw!r}"

    if primitivo == "score":
        nivel = obj.get("nivel")
        if not isinstance(nivel, int) or isinstance(nivel, bool) or nivel not in (1, 2, 3, 4, 5):
            return None, None, f"Campo `nivel` inválido para score: {nivel!r}"
        return nivel, conf, None

    if primitivo == "score3":
        nivel = obj.get("nivel")
        if not isinstance(nivel, int) or isinstance(nivel, bool) or nivel not in (1, 2, 3):
            return None, None, f"Campo `nivel` inválido para score3: {nivel!r}"
        return SCORE3_LABELS[nivel - 1], conf, None

    if primitivo == "choice":
        opcao = obj.get("opcao")
        if opcao not in ("negativo", "neutro", "positivo"):
            return None, None, f"Campo `opcao` inválido para choice: {opcao!r}"
        return str(opcao), conf, None

    if primitivo == "noul":
        b = obj.get("bool")
        if not isinstance(b, bool):
            return None, None, f"Campo `bool` inválido para noul: {b!r}"
        return ("sim" if b else "nao"), conf, None

    return None, None, f"Primitivo desconhecido: {primitivo!r}"


def _chamar_decisions(
    condicao: str,
    modelo_id: str,
    texto_avaliacao: str,
    primitivo: str,
    ordem_opcoes: tuple[str, ...] | None = None,
) -> dict[str, Any]:
    """Executa uma chamada à OpenRouter Decisions API (`POST /api/alpha/decisions`)."""
    chave = _obter_chave_openrouter()
    question_id = f"q_{primitivo}"
    payload = {
        "model": modelo_id,
        "state": texto_avaliacao,
        "questions": {
            question_id: montar_pergunta_jev(primitivo, ordem_opcoes=ordem_opcoes),
        },
    }
    headers = {
        "Authorization": f"Bearer {chave}",
        "Content-Type": "application/json",
    }

    ts_utc = datetime.now(timezone.utc).isoformat()
    sess = _obter_requests_session()
    t0 = time.perf_counter()
    try:
        resp = sess.post(
            OPENROUTER_DECISIONS_URL,
            headers=headers,
            json=payload,
            timeout=REQUEST_TIMEOUT_S,
        )
        latencia_s = time.perf_counter() - t0
    except requests.RequestException as exc:
        latencia_s = time.perf_counter() - t0
        return {
            "timestamp_utc": ts_utc,
            "condicao": condicao,
            "modelo_solicitado": modelo_id,
            "modelo_retornado": None,
            "primitivo": primitivo,
            "prompt_enviado": payload,
            "resposta_bruta": None,
            "decisao": None,
            "confianca": None,
            "tokens_entrada": None,
            "tokens_saida": None,
            "custo_reportado_usd": None,
            "generation_id": None,
            "latencia_s": latencia_s,
            "status_http": None,
            "erro": _sanitizar_erro(f"{type(exc).__name__}: {exc}"),
        }

    status_http = resp.status_code
    try:
        body = resp.json()
    except ValueError:
        body = {"raw_text": resp.text}

    if status_http != 200:
        erro_msg = body.get("error", body) if isinstance(body, dict) else str(body)
        return {
            "timestamp_utc": ts_utc,
            "condicao": condicao,
            "modelo_solicitado": modelo_id,
            "modelo_retornado": body.get("model") if isinstance(body, dict) else None,
            "primitivo": primitivo,
            "prompt_enviado": payload,
            "resposta_bruta": body,
            "decisao": None,
            "confianca": None,
            "tokens_entrada": None,
            "tokens_saida": None,
            "custo_reportado_usd": None,
            "generation_id": body.get("id") if isinstance(body, dict) else None,
            "latencia_s": latencia_s,
            "status_http": status_http,
            "erro": _sanitizar_erro(f"HTTP {status_http}: {erro_msg}"),
        }

    answers = body.get("answers", {}) if isinstance(body, dict) else {}
    answer = answers.get(question_id)
    decisao, confianca, erro_parse = _extrair_decisao_confianca_jev(primitivo, answer)

    usage = body.get("usage", {}) if isinstance(body, dict) else {}
    return {
        "timestamp_utc": ts_utc,
        "condicao": condicao,
        "modelo_solicitado": modelo_id,
        "modelo_retornado": body.get("model"),
        "primitivo": primitivo,
        "prompt_enviado": payload,
        "resposta_bruta": body,
        "decisao": decisao,
        "confianca": confianca,
        "tokens_entrada": usage.get("input_tokens"),
        "tokens_saida": usage.get("output_tokens"),
        "custo_reportado_usd": usage.get("cost"),
        "generation_id": body.get("id"),
        "latencia_s": latencia_s,
        "status_http": status_http,
        "erro": erro_parse,
    }


def _chamar_chat_json(
    condicao: str,
    modelo_id: str,
    texto_avaliacao: str,
    primitivo: str,
    ordem_opcoes: tuple[str, ...] | None = None,
) -> dict[str, Any]:
    """Executa uma chamada LLM com Structured Outputs via SDK OpenAI no OpenRouter."""
    cfg = MODELOS[condicao]
    system_prompt, user_prompt, json_schema = montar_prompt_llm(
        primitivo=primitivo,
        texto_avaliacao=texto_avaliacao,
        ordem_opcoes=ordem_opcoes,
    )
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    response_format = {
        "type": "json_schema",
        "json_schema": json_schema,
    }
    extra_body: dict[str, Any] = {"usage": {"include": True}}
    if cfg.reasoning_effort is not None:
        extra_body["reasoning"] = {"effort": cfg.reasoning_effort}

    kwargs_create: dict[str, Any] = {
        "model": modelo_id,
        "max_tokens": cfg.max_tokens,
        "messages": messages,
        "response_format": response_format,
        "extra_body": extra_body,
    }
    if cfg.suporta_temperature:
        kwargs_create["temperature"] = 0

    prompt_registrado = {
        "model": modelo_id,
        "temperature": 0 if cfg.suporta_temperature else None,
        "reasoning_effort": cfg.reasoning_effort,
        "max_tokens": cfg.max_tokens,
        "messages": messages,
        "response_format": response_format,
    }

    ts_utc = datetime.now(timezone.utc).isoformat()
    client = _obter_openai_client()
    t0 = time.perf_counter()
    try:
        raw_resp = client.chat.completions.with_raw_response.create(**kwargs_create)
        latencia_s = time.perf_counter() - t0
        status_http = raw_resp.status_code
        body = raw_resp.http_response.json()
    except APIStatusError as exc:
        latencia_s = time.perf_counter() - t0
        try:
            body_err = exc.response.json()
        except Exception:
            body_err = {"raw_text": str(exc)}
        return {
            "timestamp_utc": ts_utc,
            "condicao": condicao,
            "modelo_solicitado": modelo_id,
            "modelo_retornado": None,
            "primitivo": primitivo,
            "prompt_enviado": prompt_registrado,
            "resposta_bruta": body_err,
            "decisao": None,
            "confianca": None,
            "tokens_entrada": None,
            "tokens_saida": None,
            "custo_reportado_usd": None,
            "generation_id": None,
            "latencia_s": latencia_s,
            "status_http": exc.status_code,
            "erro": _sanitizar_erro(f"HTTP {exc.status_code}: {body_err}"),
        }
    except Exception as exc:
        latencia_s = time.perf_counter() - t0
        return {
            "timestamp_utc": ts_utc,
            "condicao": condicao,
            "modelo_solicitado": modelo_id,
            "modelo_retornado": None,
            "primitivo": primitivo,
            "prompt_enviado": prompt_registrado,
            "resposta_bruta": None,
            "decisao": None,
            "confianca": None,
            "tokens_entrada": None,
            "tokens_saida": None,
            "custo_reportado_usd": None,
            "generation_id": None,
            "latencia_s": latencia_s,
            "status_http": None,
            "erro": _sanitizar_erro(f"{type(exc).__name__}: {exc}"),
        }

    # OpenRouter ocasionalmente pode devolver erro dentro de HTTP 200
    if isinstance(body, dict) and "error" in body and not body.get("choices"):
        return {
            "timestamp_utc": ts_utc,
            "condicao": condicao,
            "modelo_solicitado": modelo_id,
            "modelo_retornado": body.get("model"),
            "primitivo": primitivo,
            "prompt_enviado": prompt_registrado,
            "resposta_bruta": body,
            "decisao": None,
            "confianca": None,
            "tokens_entrada": None,
            "tokens_saida": None,
            "custo_reportado_usd": None,
            "generation_id": body.get("id"),
            "latencia_s": latencia_s,
            "status_http": status_http,
            "erro": _sanitizar_erro(f"Provider error: {body['error']}"),
        }

    choices = body.get("choices", []) if isinstance(body, dict) else []
    conteudo = ""
    if choices:
        msg = choices[0].get("message", {}) or {}
        conteudo = msg.get("content") or ""
    if not conteudo:
        decisao, confianca, erro_parse = None, None, "Conteúdo vazio na resposta do modelo"
    else:
        decisao, confianca, erro_parse = _extrair_decisao_confianca_llm(primitivo, conteudo)

    usage = body.get("usage", {}) if isinstance(body, dict) else {}
    return {
        "timestamp_utc": ts_utc,
        "condicao": condicao,
        "modelo_solicitado": modelo_id,
        "modelo_retornado": body.get("model"),
        "primitivo": primitivo,
        "prompt_enviado": prompt_registrado,
        "resposta_bruta": body,
        "decisao": decisao,
        "confianca": confianca,
        "tokens_entrada": usage.get("prompt_tokens"),
        "tokens_saida": usage.get("completion_tokens"),
        "custo_reportado_usd": usage.get("cost"),
        "generation_id": body.get("id"),
        "latencia_s": latencia_s,
        "status_http": status_http,
        "erro": erro_parse,
    }


# Funções públicas por condição


def chamar_condicao_a(
    texto_avaliacao: str,
    primitivo: str,
    ordem_opcoes: tuple[str, ...] | None = None,
    modelo_id: str | None = None,
) -> dict[str, Any]:
    """Condição A: TypeSafe Jev (`typesafe/jev-1.13` por padrão)."""
    cfg = MODELOS["A"]
    return _chamar_decisions(
        condicao="A",
        modelo_id=modelo_id or cfg.modelo_id,
        texto_avaliacao=texto_avaliacao,
        primitivo=primitivo,
        ordem_opcoes=ordem_opcoes,
    )


def chamar_condicao_b(
    texto_avaliacao: str,
    primitivo: str,
    ordem_opcoes: tuple[str, ...] | None = None,
    modelo_id: str | None = None,
) -> dict[str, Any]:
    """Condição B: LLM pequeno/barato com Structured Outputs (`openai/gpt-4.1-nano`)."""
    cfg = MODELOS["B"]
    return _chamar_chat_json(
        condicao="B",
        modelo_id=modelo_id or cfg.modelo_id,
        texto_avaliacao=texto_avaliacao,
        primitivo=primitivo,
        ordem_opcoes=ordem_opcoes,
    )


def chamar_condicao_c(
    texto_avaliacao: str,
    primitivo: str,
    ordem_opcoes: tuple[str, ...] | None = None,
    modelo_id: str | None = None,
) -> dict[str, Any]:
    """Condição C: LLM maior com Structured Outputs (`openai/gpt-6-luna`)."""
    cfg = MODELOS["C"]
    return _chamar_chat_json(
        condicao="C",
        modelo_id=modelo_id or cfg.modelo_id,
        texto_avaliacao=texto_avaliacao,
        primitivo=primitivo,
        ordem_opcoes=ordem_opcoes,
    )


def consultar_generation(generation_id: str) -> dict[str, Any]:
    """Consulta GET /api/v1/generation?id=<generation_id> para auditoria de custo."""
    chave = _obter_chave_openrouter()
    sess = _obter_requests_session()
    resp = sess.get(
        OPENROUTER_GENERATION_URL,
        headers={"Authorization": f"Bearer {chave}"},
        params={"id": generation_id},
        timeout=20,
    )
    return {
        "status_http": resp.status_code,
        "body": resp.json() if resp.headers.get("content-type", "").startswith("application/json") else resp.text,
    }


def executar_smoke_test(primitivo: str = "score") -> list[dict[str, Any]]:
    """Faz exatamente 1 chamada de teste em cada condição (A, B, C)."""
    df_amostra = pd.read_csv(AMOSTRA_PATH)
    ids_mini = set(pd.read_csv(MINI_GABARITO_PATH)["id"])
    # Escolhe 1 item fora do mini-gabarito para inspeção limpa
    item = df_amostra[~df_amostra["id"].isin(ids_mini)].iloc[0]
    texto = str(item["texto"])
    item_id = str(item["id"])
    estrelas = int(item["estrelas"])

    chamadores = [
        ("A", chamar_condicao_a),
        ("B", chamar_condicao_b),
        ("C", chamar_condicao_c),
    ]
    resultados = []
    for cond, fn in chamadores:
        res = fn(texto_avaliacao=texto, primitivo=primitivo)
        resumo = {
            "condicao": cond,
            "item_id": item_id,
            "estrelas_autor": estrelas,
            "primitivo": primitivo,
            "modelo_solicitado": res["modelo_solicitado"],
            "modelo_retornado": res["modelo_retornado"],
            "status_http": res["status_http"],
            "erro": res["erro"],
            "decisao": res["decisao"],
            "confianca": res["confianca"],
            "tokens_entrada": res["tokens_entrada"],
            "tokens_saida": res["tokens_saida"],
            "custo_reportado_usd": res["custo_reportado_usd"],
            "generation_id": res["generation_id"],
            "latencia_s": round(res["latencia_s"], 3) if res["latencia_s"] is not None else None,
            "campos_resposta_raiz": (
                sorted(res["resposta_bruta"].keys())
                if isinstance(res["resposta_bruta"], dict)
                else None
            ),
        }
        resultados.append(resumo)
    return resultados


def main() -> None:
    parser = argparse.ArgumentParser(description="Clientes do experimento e smoke test.")
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Executa 1 chamada de teste em cada condição (A, B, C).",
    )
    parser.add_argument(
        "--primitivo",
        default="score",
        choices=["score", "choice", "noul", "score3"],
        help="Primitivo usado no smoke test (padrão: score).",
    )
    args = parser.parse_args()
    if args.smoke_test:
        resultados = executar_smoke_test(primitivo=args.primitivo)
        print(json.dumps(resultados, indent=2, ensure_ascii=False))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
