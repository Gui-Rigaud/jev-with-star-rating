"""Configuração do experimento: modelos, preços, perguntas e schemas JSON."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Diretórios do projeto
ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
RESULTS_DIR = ROOT_DIR / "results"
RAW_DIR = RESULTS_DIR / "raw"
TABLES_DIR = RESULTS_DIR / "tables"
FIGURES_DIR = RESULTS_DIR / "figures"

AMOSTRA_PATH = DATA_DIR / "amostra.csv"
AMOSTRA_SHA256_PATH = DATA_DIR / "amostra.sha256"
MINI_GABARITO_PATH = DATA_DIR / "mini_gabarito_cego.csv"
AUDITORIA_CEGA_PATH = DATA_DIR / "auditoria_cega.csv"
AUDITORIA_MAPA_PATH = DATA_DIR / "auditoria_mapa.csv"
SALDO_SNAPSHOTS_PATH = TABLES_DIR / "saldo_snapshots.jsonl"
GENERATION_CACHE_PATH = TABLES_DIR / "generation_cost_cache.json"

# Reprodutibilidade e parâmetros experimentais
SEED = 42
REPETICOES_PADRAO = 3
WARMUP_CHAMADAS_POR_CONDICAO = 5
SEQUENCIAL_N_ITENS = 40
PILOTO_N_ITENS = 10
VARIACOES_N_ITENS = 40
ALIAS_LATEST_N_CHAMADAS = 10
MAX_WORKERS_CONCORRENTE = 4
MAX_RETRIES = 3
REQUEST_TIMEOUT_S = 60

# Endpoints oficiais do OpenRouter (verificados em 2026-11-30)
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
OPENROUTER_DECISIONS_URL = "https://openrouter.ai/api/alpha/decisions"
OPENROUTER_GENERATION_URL = "https://openrouter.ai/api/v1/generation"
OPENROUTER_KEY_URL = "https://openrouter.ai/api/v1/key"
OPENROUTER_CREDITS_URL = "https://openrouter.ai/api/v1/credits"

DATA_CONSULTA_PRECOS = "2026-11-30"


@dataclass(frozen=True)
class ModeloConfig:
    condicao: str
    modelo_id: str
    nome_exibicao: str
    tipo_api: str  # "decisions" ou "chat_completions"
    preco_entrada_por_1m_usd: float
    preco_saida_por_1m_usd: float
    data_consulta_preco: str = DATA_CONSULTA_PRECOS
    suporta_temperature: bool = True
    reasoning_effort: str | None = None
    max_tokens: int = 64


MODELOS: dict[str, ModeloConfig] = {
    "A": ModeloConfig(
        condicao="A",
        modelo_id="typesafe/jev-1.13",
        nome_exibicao="TypeSafe Jev 1.13 (System One)",
        tipo_api="decisions",
        preco_entrada_por_1m_usd=0.042,
        preco_saida_por_1m_usd=0.0,
        suporta_temperature=False,
    ),
    "A_latest": ModeloConfig(
        condicao="A_latest",
        modelo_id="~typesafe/jev-latest",
        nome_exibicao="TypeSafe Jev Latest (alias)",
        tipo_api="decisions",
        preco_entrada_por_1m_usd=0.042,
        preco_saida_por_1m_usd=0.0,
        suporta_temperature=False,
    ),
    "B": ModeloConfig(
        condicao="B",
        modelo_id="openai/gpt-4.1-nano",
        nome_exibicao="GPT-4.1 Nano (LLM pequeno/barato)",
        tipo_api="chat_completions",
        preco_entrada_por_1m_usd=0.100,
        preco_saida_por_1m_usd=0.400,
        suporta_temperature=True,
        reasoning_effort=None,
        max_tokens=64,
    ),
    "C": ModeloConfig(
        condicao="C",
        modelo_id="openai/gpt-6-luna",
        nome_exibicao="GPT-6 Luna (LLM maior)",
        tipo_api="chat_completions",
        preco_entrada_por_1m_usd=0.100,
        preco_saida_por_1m_usd=0.500,
        suporta_temperature=False,
        reasoning_effort="none",
        max_tokens=128,
    ),
}

PRIMITIVOS_PRINCIPAIS = ("score", "choice", "noul")

# Perguntas, definições e âncoras reutilizadas em A, B e C

SCORE5_LABELS = (1, 2, 3, 4, 5)
SCORE3_LABELS = ("baixo", "medio", "alto")
CHOICE_LABELS_BASE = ("negativo", "neutro", "positivo")

# 3 permutações fixas (distintas da ordem base) para testar viés de posição no Choice
CHOICE_PERMUTACOES: tuple[tuple[str, str, str], ...] = (
    ("positivo", "neutro", "negativo"),
    ("neutro", "positivo", "negativo"),
    ("positivo", "negativo", "neutro"),
)

PERGUNTAS: dict[str, dict[str, Any]] = {
    "score": {
        "tipo_jev": "score",
        "instrucao": (
            "Com base exclusivamente no texto desta avaliação, quantas estrelas "
            "(de 1 a 5) o autor atribuiu ao estabelecimento/serviço?"
        ),
        "criterios": [
            "1 estrela — Muito ruim: experiência péssima, reclamações graves e praticamente nada de positivo.",
            "2 estrelas — Ruim: experiência majoritariamente negativa, com problemas relevantes que superam eventuais pequenos elogios.",
            "3 estrelas — Regular/mista: elogios e críticas de peso parecido, ou experiência mediana sem entusiasmo nem rejeição forte.",
            "4 estrelas — Bom: experiência claramente positiva, com apenas ressalvas menores ou pontuais.",
            "5 estrelas — Excelente: experiência muito boa ou excepcional, sem ressalvas relevantes.",
        ],
    },
    "score3": {
        "tipo_jev": "score",
        "instrucao": (
            "Com base exclusivamente no texto desta avaliação, em qual nível geral "
            "(baixo, médio ou alto) se enquadra a nota atribuída pelo autor?"
        ),
        "criterios": [
            "Baixo (1–2 estrelas): avaliação claramente negativa, predominando críticas e insatisfação.",
            "Médio (3 estrelas): avaliação equilibrada ou mediana, com elogios e críticas de peso parecido.",
            "Alto (4–5 estrelas): avaliação claramente positiva, predominando satisfação e elogios.",
        ],
    },
    "choice": {
        "tipo_jev": "choice",
        "instrucao": "Qual é o tom geral desta avaliação?",
        "criterios": {
            "negativo": "Predominam críticas, insatisfação ou frustração (correspondente a 1–2 estrelas).",
            "neutro": (
                "Tom equilibrado, misto ou mediano, no qual elogios e críticas têm peso "
                "semelhante, sem inclinação clara para aprovação ou rejeição (correspondente a 3 estrelas)."
            ),
            "positivo": (
                "Predominam elogios, satisfação ou aprovação geral, mesmo com ressalvas "
                "menores (correspondente a 4–5 estrelas)."
            ),
        },
    },
    "noul": {
        "tipo_jev": "noul",
        "instrucao": (
            "Com base exclusivamente no texto desta avaliação, o autor recomendaria "
            "este lugar/produto a outra pessoa?"
        ),
        "criterios": {
            "true": (
                "O autor demonstra satisfação clara e recomendaria ou voltaria ao "
                "lugar/produto com confiança (correspondente a 4–5 estrelas)."
            ),
            "false": (
                "O autor desaconselha, reclama de problemas importantes ou demonstra "
                "postura apenas mediana/ambivalente, sem entusiasmo suficiente para "
                "recomendar (correspondente a 1–3 estrelas)."
            ),
        },
    },
}


# Derivação do gabarito a partir das estrelas (1..5)


def gabarito_para_primitivo(estrelas: int, primitivo: str) -> int | str:
    """Deriva o gabarito esperado de um item a partir das estrelas do autor."""
    s = int(estrelas)
    if s not in (1, 2, 3, 4, 5):
        raise ValueError(f"Estrelas inválidas: {estrelas!r}")
    if primitivo == "score":
        return s
    if primitivo == "score3":
        if s <= 2:
            return "baixo"
        if s == 3:
            return "medio"
        return "alto"
    if primitivo == "choice":
        if s <= 2:
            return "negativo"
        if s == 3:
            return "neutro"
        return "positivo"
    if primitivo == "noul":
        return "sim" if s >= 4 else "nao"
    raise ValueError(f"Primitivo desconhecido: {primitivo!r}")


# Construção dos payloads de A, B e C a partir de PERGUNTAS


def montar_pergunta_jev(
    primitivo: str,
    ordem_opcoes: tuple[str, ...] | None = None,
) -> dict[str, Any]:
    """Monta o objeto de pergunta para POST /api/alpha/decisions."""
    spec = PERGUNTAS[primitivo]
    if primitivo == "choice":
        chaves = ordem_opcoes if ordem_opcoes is not None else CHOICE_LABELS_BASE
        criterios = {k: spec["criterios"][k] for k in chaves}
    else:
        criterios = spec["criterios"]
    return {
        "type": spec["tipo_jev"],
        "instructions": spec["instrucao"],
        "criteria": criterios,
    }


def montar_prompt_llm(
    primitivo: str,
    texto_avaliacao: str,
    ordem_opcoes: tuple[str, ...] | None = None,
) -> tuple[str, str, dict[str, Any]]:
    """Monta (system_prompt, user_prompt, json_schema) reutilizando PERGUNTAS.

    Retorna o schema estrito para OpenRouter Structured Outputs (`response_format`),
    usando uma chamada por primitivo.
    """
    spec = PERGUNTAS[primitivo]
    system_prompt = (
        "Você é um classificador objetivo de avaliações de clientes. "
        "Responda exclusivamente no formato JSON especificado, usando apenas o texto da avaliação. "
        "O campo `confianca` deve ser um número entre 0 e 1 indicando seu grau de certeza na decisão "
        "(0 = pura dúvida/chute; 1 = certeza total)."
    )

    if primitivo == "score":
        linhas_ancoras = "\n".join(f"- {c}" for c in spec["criterios"])
        user_prompt = (
            f"Pergunta: {spec['instrucao']}\n\n"
            f"Critérios (âncoras de 1 a 5):\n{linhas_ancoras}\n\n"
            f"Avaliação:\n\"\"\"\n{texto_avaliacao}\n\"\"\""
        )
        schema = {
            "name": "decisao_score5",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {
                    "nivel": {
                        "type": "integer",
                        "enum": [1, 2, 3, 4, 5],
                        "description": "Número de estrelas atribuído pelo autor (1 a 5).",
                    },
                    "confianca": {
                        "type": "number",
                        "minimum": 0.0,
                        "maximum": 1.0,
                        "description": "Grau de confiança na decisão, entre 0 e 1.",
                    },
                },
                "required": ["nivel", "confianca"],
                "additionalProperties": False,
            },
        }
        return system_prompt, user_prompt, schema

    if primitivo == "score3":
        linhas_ancoras = "\n".join(
            f"- {i + 1} ({SCORE3_LABELS[i]}): {c}" for i, c in enumerate(spec["criterios"])
        )
        user_prompt = (
            f"Pergunta: {spec['instrucao']}\n\n"
            f"Critérios (nível 1 = baixo, 2 = medio, 3 = alto):\n{linhas_ancoras}\n\n"
            f"Avaliação:\n\"\"\"\n{texto_avaliacao}\n\"\"\""
        )
        schema = {
            "name": "decisao_score3",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {
                    "nivel": {
                        "type": "integer",
                        "enum": [1, 2, 3],
                        "description": "Nível da nota: 1 (baixo), 2 (medio) ou 3 (alto).",
                    },
                    "confianca": {
                        "type": "number",
                        "minimum": 0.0,
                        "maximum": 1.0,
                        "description": "Grau de confiança na decisão, entre 0 e 1.",
                    },
                },
                "required": ["nivel", "confianca"],
                "additionalProperties": False,
            },
        }
        return system_prompt, user_prompt, schema

    if primitivo == "choice":
        chaves = list(ordem_opcoes if ordem_opcoes is not None else CHOICE_LABELS_BASE)
        linhas_opcoes = "\n".join(f"- {k}: {spec['criterios'][k]}" for k in chaves)
        user_prompt = (
            f"Pergunta: {spec['instrucao']}\n\n"
            f"Opções:\n{linhas_opcoes}\n\n"
            f"Avaliação:\n\"\"\"\n{texto_avaliacao}\n\"\"\""
        )
        schema = {
            "name": "decisao_choice",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {
                    "opcao": {
                        "type": "string",
                        "enum": chaves,
                        "description": "Opção selecionada para o tom geral da avaliação.",
                    },
                    "confianca": {
                        "type": "number",
                        "minimum": 0.0,
                        "maximum": 1.0,
                        "description": "Grau de confiança na decisão, entre 0 e 1.",
                    },
                },
                "required": ["opcao", "confianca"],
                "additionalProperties": False,
            },
        }
        return system_prompt, user_prompt, schema

    if primitivo == "noul":
        criterios = spec["criterios"]
        user_prompt = (
            f"Pergunta: {spec['instrucao']}\n\n"
            f"Critérios:\n"
            f"- true (sim): {criterios['true']}\n"
            f"- false (nao): {criterios['false']}\n\n"
            f"Avaliação:\n\"\"\"\n{texto_avaliacao}\n\"\"\""
        )
        schema = {
            "name": "decisao_noul",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {
                    "bool": {
                        "type": "boolean",
                        "description": "true se o autor recomendaria; false caso contrário.",
                    },
                    "confianca": {
                        "type": "number",
                        "minimum": 0.0,
                        "maximum": 1.0,
                        "description": "Grau de confiança na decisão, entre 0 e 1.",
                    },
                },
                "required": ["bool", "confianca"],
                "additionalProperties": False,
            },
        }
        return system_prompt, user_prompt, schema

    raise ValueError(f"Primitivo desconhecido: {primitivo!r}")
