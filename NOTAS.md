# Notas Técnicas (Dataset e APIs)

Registro das especificações consultadas na documentação oficial do Hugging Face, da TypeSafe e do OpenRouter em 2026-11-30.

## 1. Dataset (`Yelp/yelp_review_full`)

- **Repositório no Hugging Face:** `Yelp/yelp_review_full` (`config_name`: `yelp_review_full`, revisão `sha`: `c1f9ee939b7d05667af864ee1cb066393154bf85`).
- **Acesso:** público (`gated: False`, `private: False`), sem necessidade de `HF_TOKEN`.
- **Idioma:** inglês (`en`).
- **Origem:** Yelp Dataset Challenge 2015, publicado em Xiang Zhang, Junbo Zhao e Yann LeCun (*Character-level Convolutional Networks for Text Classification*, NIPS 2015, arXiv:1509.01626).
- **Splits:** `train` (650.000 exemplos, 130.000 por estrela) e `test` (50.000 exemplos, 10.000 por estrela). O experimento utiliza o split `test`.
- **Schema e normalização:**
  - `text`: string. Nos dados originais, quebras de linha e aspas vêm escapadas literalmente como `\n` e `\"` (em 1.000 itens checados do split `test`, 528 tinham `\n` literal, 0 tinham quebra de linha real e 187 tinham `\"`). Em `src/prepara_dados.py`, aplicamos `text.replace("\\n", "\n").replace('\\"', '"')` antes de contar palavras (`len(texto.split())`).
  - `label`: `ClassLabel` com índices 0 a 4 (`0: "1 star"`, `1: "2 star"`, `2: "3 stars"`, `3: "4 stars"`, `4: "5 stars"`). Mapeado para estrelas de 1 a 5 por `estrelas = int(label) + 1`.
- **Licença e termos de uso:** `license: other` (`yelp-licence`), remetendo ao *Yelp Dataset Agreement* (`https://s3-media3.fl.yelpcdn.com/assets/srv0/engineering_pages/bea5c1e92bf3/assets/vendor/yelp-dataset-agreement.pdf`), restrito a uso acadêmico/educacional não comercial.

## 2. API do Jev (`typesafe/jev-1.13`) e OpenRouter

Consultado em `docs.typesafe.ai`, `openrouter.ai/docs` e `GET https://openrouter.ai/api/v1/models` em 2026-11-30.

### 2.1. Endpoint e versões do Jev no OpenRouter

- **Endpoint:** `POST https://openrouter.ai/api/alpha/decisions` (chamadas a modelos de decisão em `/api/v1/chat/completions` retornam HTTP 400).
- **Autenticação:** cabeçalho `Authorization: Bearer <OPENROUTER_API_KEY>`, sem necessidade de chave separada da TypeSafe.
- **Modelos listados em `GET /api/v1/models?output_modalities=decisions`:**
  - `typesafe/jev-1.13` (`canonical_slug`: `typesafe/jev-1.13-20260917`), usado nas medições principais (Condição A).
  - `typesafe/jev-1.14` (`canonical_slug`: `typesafe/jev-1.14-20261014`).
  - `~typesafe/jev-latest`, alias que redirecionava para `typesafe/jev-1.14` na data da consulta.
- **Preço de tabela (2026-11-30):** entrada `$0,042 / 1M tokens` (`0.000000042` USD/token) e saída `$0,000 / 1M tokens`.
- **Contexto:** 262.144 tokens (textos até cerca de 32 KB rodam no modo padrão; acima disso entram em long-context).

### 2.2. Formato de requisição (`POST /api/alpha/decisions`)

Corpo JSON plano na raiz com `model`, `state` e `questions`:

```json
{
  "model": "typesafe/jev-1.13",
  "state": "<texto da avaliação>",
  "questions": {
    "<question_id>": { ... }
  }
}
```

Declaração dos três primitivos:

1. **Choice:**
   ```json
   {
     "type": "choice",
     "instructions": "<pergunta>",
     "criteria": {
       "negativo": "<descrição>",
       "neutro": "<descrição>",
       "positivo": "<descrição>"
     }
   }
   ```
2. **Score:**
   ```json
   {
     "type": "score",
     "instructions": "<pergunta>",
     "criteria": ["<descrição nível 0>", "<descrição nível 1>", "..."]
   }
   ```
   Os níveis são indexados de `0` a `len(criteria) - 1`.
3. **Noul:**
   ```json
   {
     "type": "noul",
     "instructions": "<pergunta sim/não>",
     "criteria": {
       "true": "<descrição para sim>",
       "false": "<descrição para não>"
     }
   }
   ```

### 2.3. Formato de resposta, confiança e `usage`

Campos retornados na raiz: `id` (`gen-dec-...`), `model` (slug canônico), `provider` (`"TypeSafe"`), `answers` e `usage`.

- **Choice:** retorna `choice`, `probabilities` (por opção) e `confidence`:
  $$\text{confidence} = \frac{p_{\max} - 1/n}{1 - 1/n} \in [0, 1]$$
- **Score:** retorna `score` (valor esperado $\sum_i i \cdot p_i$), `probabilities` (`{"0": ..., ...}`), `legend` e `confidence`:
  $$\text{confidence} = \max\left(0,\ 1 - \frac{\sum_i p_i |i - m|}{\text{MAD}_{\text{unif}}}\right), \quad m = \arg\max_i p_i, \quad \text{MAD}_{\text{unif}} = \frac{1}{n}\sum_i \left|i - \frac{n-1}{2}\right|$$
- **Noul:** retorna `noul` (probabilidade $p \in [0, 1]$ de "sim"), sem campo separado de `confidence`. Para comparar na mesma escala de Choice, a documentação da TypeSafe define:
  $$\text{confidence} = |2p - 1| \in [0, 1]$$
- **Recusa:** pode retornar `{"type": "refusal"}`.
- **`usage`:** traz `input_tokens`, `output_tokens`, `cost` (USD cobrado pelo OpenRouter) e campos opcionais (`cost_details`, `input_tokens_details`).

### 2.4. Modelos B e C (`/api/v1/chat/completions`) e preços de referência

Consultado em `GET https://openrouter.ai/api/v1/models` em 2026-11-30:

| Condição | Modelo ID | Entrada ($/1M tok) | Saída ($/1M tok) | Parâmetros verificados |
| :--- | :--- | :---: | :---: | :--- |
| **A** | `typesafe/jev-1.13` | $0,042 | $0,000 | Decisions API (`/api/alpha/decisions`) |
| **A (alias)** | `~typesafe/jev-latest` | $0,042 | $0,000 | Decisions API (aponta para `typesafe/jev-1.14`) |
| **B** | `openai/gpt-4.1-nano` | $0,100 | $0,400 | `temperature=0`, `structured_outputs`, `response_format` |
| **C** | `openai/gpt-6-luna` | $0,100 | $0,500 | `structured_outputs`, `response_format`, `reasoning.effort="none"` (`temperature` não suportado) |

Em B e C, usamos `POST https://openrouter.ai/api/v1/chat/completions` via SDK `openai` com `response_format={"type": "json_schema", ...}` (`strict: true`) e `extra_body={"usage": {"include": True}}`. Em B fixamos `temperature=0` e `max_tokens=64`. Em C (`openai/gpt-6-luna`), como `temperature` não consta em `supported_parameters`, fixamos `reasoning={"effort": "none"}` e `max_tokens=128` (`reasoning_tokens=0`). Um piloto anterior com `openai/gpt-4.1` foi arquivado em `results/raw/C_piloto_gpt41_arquivado.jsonl` após a opção por `openai/gpt-6-luna`.

### 2.5. Endpoints de auditoria de custo e saldo

- `GET https://openrouter.ai/api/v1/generation?id=<GENERATION_ID>`: consulta metadados e custo de uma geração específica.
- `GET https://openrouter.ai/api/v1/key`: retorna `usage`, `usage_daily`, `limit`, `limit_remaining` e `is_free_tier` da chave atual.
- `GET https://openrouter.ai/api/v1/credits`: retorna `total_credits` e `total_usage` da conta (pode exigir chave de gerenciamento em algumas contas).
