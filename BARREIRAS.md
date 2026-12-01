# Barreiras Encontradas

Registro cronológico de limites, erros de API e bloqueios observados durante o experimento.

## 1. Reserva excessiva de `max_tokens` e saldo baixo no smoke test (`HTTP 402`, 2026-11-30)

- **Data/hora (UTC):** `2026-12-01T00:46:12Z` (2026-11-30 21:46 BRT)
- **Onde ocorreu:** teste inicial da Condição C (`openai/gpt-4.1`) em `src/clients.py`.
- **Saldo reportado pela API no momento:** `key_is_free_tier=true`, `key_limit_usd=50`, `credits_total_usd=0`, `credits_usage_usd=0.054063288`.
- **Mensagem de erro:**
  ```text
  HTTP 402: This request requires more credits, or fewer max_tokens. You requested up to 65536 tokens, but can only afford 3648. (limit_source: openrouter_credits; remedy_hint: Add credits at https://openrouter.ai/settings/credits, or lower max_tokens / prompt size to fit your remaining balance.)
  ```
- **O que aconteceu depois:** sem `max_tokens` explícito, o OpenRouter tentou reservar o máximo de saída padrão do modelo (32.768 a 65.536 tokens). Ao limitar `max_tokens=64` (suficiente para o JSON de ~14 a 25 tokens), o teste inicial passou com HTTP 200 em B (`$0.0000784`) e C (`$0.0015680`).

## 2. Rate limit de 20 RPM em `openai/gpt-6-luna` (`HTTP 429`, 2026-11-30)

- **Data/hora (UTC):** `2026-12-01T01:00:18Z` (2026-11-30 22:00 BRT)
- **Onde ocorreu:** piloto de 10 itens (30 chamadas sequenciais) na Condição C após a troca para `openai/gpt-6-luna`.
- **Contagem:** 24 sucessos e 6 erros `HTTP 429` (chamadas 21 a 26 da sequência).
- **Mensagem de erro:**
  ```text
  HTTP 429: Rate limit exceeded: new-account-rpm/openai/gpt-6-luna-20260922. Rate limit reached: new accounts are limited to 20 requests per minute for this model. Please retry shortly.
  ```
- **Impacto:** `openai/gpt-6-luna` sofreu teto estrito de 20 requisições por minuto nesta conta (A e B não sofreram esse limite). Foi adicionado controle de ritmo (`18.5 RPM`) e espera pelo cabeçalho `X-RateLimit-Reset` em `src/run_experiment.py`, o que restringiu o throughput de C no modo concorrente (e elevaria o tempo total de 1.800 chamadas de C para cerca de 90 a 100 minutos).

## 3. Esgotamento dos créditos gratuitos da conta OpenRouter (`HTTP 402`, 2026-11-30)

- **Data/hora (UTC):** `2026-12-01T01:11:59Z` (2026-11-30 22:11 BRT)
- **Onde ocorreu:** execução em escala (`src/run_experiment.py`).
- **Mensagem de erro:**
  ```text
  HTTP 402: Insufficient credits. This account never purchased credits. Make sure your key is on the correct account or org, and if so, purchase more at https://openrouter.ai/settings/credits
  ```
- **Estado do saldo no bloqueio:** `key_usage_usd = $0.149157`, `key_is_free_tier = true`, `credits_total_usd = $0`, `credits_usage_usd = $0.203220` (teto do crédito gratuito inicial próximo de `$0,20` USD).
- **Cobertura alcançada antes do bloqueio (mantida em `results/raw/{A,B,C}.jsonl`):**
  - **Condição A (`typesafe/jev-1.13`):** 1.800 / 1.800 chamadas principais concluídas (200 itens x 3 primitivos x 3 repetições, 0 erros na base, `$0,0571` USD). Interrompida ao iniciar as variações (48 erros 402).
  - **Condição B (`openai/gpt-4.1-nano`):** 587 chamadas válidas (`$0,0402` USD), cobrindo toda a passada sequencial de 40 itens mais 464 chamadas concorrentes (193 a 196 itens na repetição 1) e 3 chamadas de variação; 61 erros 402.
  - **Condição C (`openai/gpt-6-luna`):** 160 chamadas válidas (`$0,0118` USD), cobrindo toda a passada sequencial de 40 itens mais 40 chamadas concorrentes (52 a 55 itens na repetição 1); 19 erros 402 e os 6 erros 429 anteriores do piloto (recuperados).
- **Custo estimado para completar o restante caso haja recarga:** cerca de `$0,22` USD (~`$0,005` para variações de A, ~`$0,085` para B e ~`$0,123` para C).
