# Critérios do Experimento

Regras de amostragem, derivação de gabarito, perguntas e âncoras fixadas antes da execução principal.

## 1. Fonte de dados e mapeamento de rótulos

- **Dataset:** `Yelp/yelp_review_full` (revisão `c1f9ee939b7d05667af864ee1cb066393154bf85`), split `test` (50.000 avaliações, 10.000 por nível de estrela).
- **Mapeamento de `label` (0 a 4) para estrelas (1 a 5):**
  `estrelas = int(label) + 1`
  - `0` -> 1 estrela
  - `1` -> 2 estrelas
  - `2` -> 3 estrelas
  - `3` -> 4 estrelas
  - `4` -> 5 estrelas

## 2. Filtragem e amostragem

- **Comprimento:** apenas avaliações com mais de 150 palavras (`len(texto.split()) > 150`), após conversão de escapes literais (`\\n` para quebra de linha e `\\"` para `"`).
- **Estratificação:** 40 avaliações sorteadas sem reposição por nível de estrela (1 a 5), totalizando `n = 200` itens, com `seed = 42`.
- **Identificadores e hash:** cada item recebe `id = yelp_test_<idx>`. O SHA-256 de `data/amostra.csv` está em `data/amostra.sha256` (`038ba300b77a570376646254a598eab11cf07b113b558d866c3b90b390b0c839`).

Observação sobre representatividade: como a amostra é estratificada (20% por estrela) e filtrada por comprimento (`> 150` palavras), a acurácia global medida aqui não representa a distribuição natural de avaliações no Yelp nem a distribuição sem filtro do dataset.

## 3. Regras de derivação do gabarito

O gabarito é derivado diretamente das estrelas dadas pelo autor e não muda em caso de reformulação das perguntas:

| Primitivo | Decisão | Regra a partir das estrelas (1-5) | Valores |
| :--- | :--- | :--- | :--- |
| **Score (5 níveis)** | Quantas estrelas o autor deu? | Valor exato de `estrelas` | `1`, `2`, `3`, `4`, `5` |
| **Score (3 níveis)** | Granularidade reduzida | `1-2` = `baixo`; `3` = `medio`; `4-5` = `alto` | `baixo`, `medio`, `alto` |
| **Choice** | Qual é o tom geral da avaliação? | `1-2` = `negativo`; `3` = `neutro`; `4-5` = `positivo` | `negativo`, `neutro`, `positivo` |
| **Noul** | O autor recomendaria este lugar/produto? | `4-5` = `sim`; `1-3` = `nao` | `sim`, `nao` |

Avaliações de 3 estrelas são tratadas como `nao` no `Noul` (apenas 4 e 5 contam como recomendação positiva).

## 4. Mini-gabarito cego

`data/mini_gabarito_cego.csv` reúne 30 itens sorteados sem reposição de `data/amostra.csv` (`seed = 42`), em ordem aleatória, contendo apenas `id`, `texto` e `estrelas_humano`. O preenchimento humano foi concluído antes de qualquer chamada aos modelos.

## 5. Perguntas, âncoras e extração das respostas

As perguntas abaixo estão definidas uma única vez em `src/config.py` e reutilizadas em A (`typesafe/jev-1.13`), B (`openai/gpt-4.1-nano`) e C (`openai/gpt-6-luna`), com uma chamada por primitivo.

### 5.1. Score (5 níveis)
- **Pergunta:** *"Com base exclusivamente no texto desta avaliação, quantas estrelas (de 1 a 5) o autor atribuiu ao estabelecimento/serviço?"*
- **Âncoras:**
  - Nível 1 (índice 0): *"1 estrela — Muito ruim: experiência péssima, reclamações graves e praticamente nada de positivo."*
  - Nível 2 (índice 1): *"2 estrelas — Ruim: experiência majoritariamente negativa, com problemas relevantes que superam eventuais pequenos elogios."*
  - Nível 3 (índice 2): *"3 estrelas — Regular/mista: elogios e críticas de peso parecido, ou experiência mediana sem entusiasmo nem rejeição forte."*
  - Nível 4 (índice 3): *"4 estrelas — Bom: experiência claramente positiva, com apenas ressalvas menores ou pontuais."*
  - Nível 5 (índice 4): *"5 estrelas — Excelente: experiência muito boa ou excepcional, sem ressalvas relevantes."*
- **Discretização no Jev:** `argmax(probabilities) + 1`, mantendo o valor contínuo `score` e as probabilidades em `resposta_bruta`.

### 5.2. Score (3 níveis, variante `score3`)
- **Pergunta:** *"Com base exclusivamente no texto desta avaliação, em qual nível geral (baixo, médio ou alto) se enquadra a nota atribuída pelo autor?"*
- **Âncoras:**
  - `baixo` (índice 0): *"Baixo (1–2 estrelas): avaliação claramente negativa, predominando críticas e insatisfação."*
  - `medio` (índice 1): *"Médio (3 estrelas): avaliação equilibrada ou mediana, com elogios e críticas de peso parecido."*
  - `alto` (índice 2): *"Alto (4–5 estrelas): avaliação claramente positiva, predominando satisfação e elogios."*

### 5.3. Choice
- **Pergunta:** *"Qual é o tom geral desta avaliação?"*
- **Opções:**
  - `negativo`: *"Predominam críticas, insatisfação ou frustração (correspondente a 1–2 estrelas)."*
  - `neutro`: *"Tom equilibrado, misto ou mediano, no qual elogios e críticas têm peso semelhante, sem inclinação clara para aprovação ou rejeição (correspondente a 3 estrelas)."*
  - `positivo`: *"Predominam elogios, satisfação ou aprovação geral, mesmo com ressalvas menores (correspondente a 4–5 estrelas)."*

### 5.4. Noul
- **Pergunta:** *"Com base exclusivamente no texto desta avaliação, o autor recomendaria este lugar/produto a outra pessoa?"*
- **Critérios:**
  - `true` (`sim`): *"O autor demonstra satisfação clara e recomendaria ou voltaria ao lugar/produto com confiança (correspondente a 4–5 estrelas)."*
  - `false` (`nao`): *"O autor desaconselha, reclama de problemas importantes ou demonstra postura apenas mediana/ambivalente, sem entusiasmo suficiente para recomendar (correspondente a 1–3 estrelas)."*
- **Extração no Jev:** `decisao = "sim" if p >= 0.5 else "nao"` e `confianca = abs(2 * p - 1)`, preservando `p` em `resposta_bruta`.

### 5.5. Formato JSON em B e C
- `response_format={"type": "json_schema", ...}` (`strict: true`), uma chamada por primitivo.
- Em B (`openai/gpt-4.1-nano`): `temperature=0`, `max_tokens=64`.
- Em C (`openai/gpt-6-luna`): `reasoning={"effort": "none"}`, `max_tokens=128` (`temperature` omitido por não ser suportado pelo modelo).
- Schemas: `{"opcao", "confianca"}` para `choice`, `{"nivel", "confianca"}` para `score`/`score3` e `{"bool", "confianca"}` para `noul`.
