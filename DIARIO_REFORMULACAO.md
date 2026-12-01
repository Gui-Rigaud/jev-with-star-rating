# Diário de Reformulação

Registro das definições e ajustes de pergunta motivados pela estrutura tipada do Jev (`Choice`, `Score`, `Noul`). O gabarito, derivado das estrelas dadas pelo autor, permaneceu inalterado.

## Ajustes feitos antes da execução principal

### 1. `Score` (5 níveis): adição de âncoras ordenadas (`0..4`)
- **Pergunta antes:** *"Quantas estrelas o autor deu? (1 a 5)"*
- **Pergunta depois (`src/config.py`):** *"Com base exclusivamente no texto desta avaliação, quantas estrelas (de 1 a 5) o autor atribuiu ao estabelecimento/serviço?"* com cinco âncoras ordenadas no array `criteria` (de 1 estrela como experiência péssima sem aspectos positivos até 5 estrelas como excelente sem ressalvas relevantes, com 3 estrelas descrevendo elogios e críticas de peso parecido).
- **Motivo:** o primitivo `score` da Decisions API exige descrições ordenadas em `criteria` e não recebe rótulos numéricos externos. Sem âncoras definindo o peso entre elogios e críticas em cada nível, as fronteiras entre 2 vs. 3 e 4 vs. 5 ficam ambíguas para A, B e C.

### 2. `Choice` (3 opções): delimitação de `neutro`
- **Pergunta antes:** *"O tom geral é negativo, neutro ou positivo?"*
- **Pergunta depois (`src/config.py`):** *"Qual é o tom geral desta avaliação?"* com `criteria` explicitando que `neutro` corresponde a tom equilibrado, misto ou mediano (3 estrelas), no qual elogios e críticas têm peso semelhante.
- **Motivo:** em avaliações de restaurantes e serviços, `neutro` costuma ser interpretado como texto meramente informativo, enquanto no gabarito derivado de estrelas a classe representa avaliações mistas de 3 estrelas.

### 3. `Noul` (binário): definição da fronteira de recomendação (4-5 vs. 1-3 estrelas)
- **Pergunta antes:** *"O autor recomendaria este lugar/produto?"*
- **Pergunta depois (`src/config.py`):** *"Com base exclusivamente no texto desta avaliação, o autor recomendaria este lugar/produto a outra pessoa?"* com `criteria` separando `true` (satisfação clara, 4-5 estrelas) de `false` (críticas importantes ou postura mediana/ambivalente, 1-3 estrelas).
- **Motivo:** o `noul` avalia uma proposição binária sem faixa intermediária; sem `criteria`, avaliações de 3 estrelas geram dúvida sobre se "não desgostou" deveria contar como recomendação.

## Reexecução de variantes pós-coleta (`reformulada_vN`)

Não foi executada devido ao esgotamento dos créditos gratuitos da conta OpenRouter (`HTTP 402` em `2026-12-01T01:11:59Z`, detalhado em `BARREIRAS.md`). Como os três ajustes acima foram aplicados simultaneamente em A, B e C antes do piloto, não foi possível isolar em rodadas separadas quanto do desempenho veio da redação das perguntas frente às diferenças entre modelos.
