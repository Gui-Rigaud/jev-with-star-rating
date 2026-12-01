# Relatório do Experimento: Jev em Avaliações com Estrelas

Data de compilação dos resultados: 2026-12-01 01:28 UTC (via `src/report.py`).

## 1. Resumo Comparativo (Tabela Única)

Concordância calculada por voto majoritário sobre a amostra estratificada (`n = 200`, 40 itens por estrela). A latência exclui os 5 pedidos iniciais de aquecimento por condição e registros com erro.

| Condição | Modelo | n (latência) | Latência mediana (s) | Latência p95 (s) | Custo / 1.000 decisões (USD) | Score exato (n) | Score erro <= 1 (n) | Choice (n) | Noul (n) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A** | `typesafe/jev-1.13` | 1795 | 0.39 | 0.817 | $0.0317 | 74.5% (n=200) | 100% (n=200) | 89% (n=200) | 94.5% (n=200) |
| **B** | `openai/gpt-4.1-nano` | 579 | 0.864 | 1.69 | $0.0685 | 71.3% (n=195) | 99.5% (n=195) | 86.2% (n=196) | 92.7% (n=193) |
| **C** | `openai/gpt-6-luna` | 155 | 1.12 | 2.3 | $0.0737 | 69.1% (n=55) | 100% (n=55) | 83% (n=53) | 90.4% (n=52) |

### Concordância no subconjunto pareado comum (itens concluídos em A, B e C)
| condicao | modelo | primitivo | n | acuracia_voto_maj | erro_le_1_voto_maj |
| --- | --- | --- | --- | --- | --- |
| A | typesafe/jev-1.13 | score | 55 | 0.673 | 1 |
| B | openai/gpt-4.1-nano | score | 55 | 0.636 | 0.982 |
| C | openai/gpt-6-luna | score | 55 | 0.691 | 1 |
| A | typesafe/jev-1.13 | choice | 53 | 0.849 | - |
| B | openai/gpt-4.1-nano | choice | 53 | 0.83 | - |
| C | openai/gpt-6-luna | choice | 53 | 0.83 | - |
| A | typesafe/jev-1.13 | noul | 52 | 0.885 | - |
| B | openai/gpt-4.1-nano | noul | 52 | 0.904 | - |
| C | openai/gpt-6-luna | noul | 52 | 0.904 | - |

### Detalhamento de custo, latência, estabilidade e mini-gabarito

#### Throughput no modo concorrente
| condicao | modelo | n | n_erros | tempo_parede_s | throughput_chamadas_s | throughput_chamadas_min | workers_final | rpm_limit |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | typesafe/jev-1.13 | 1680 | 0 | 199 | 8.46 | 508 | 4 | - |
| B | openai/gpt-4.1-nano | 464 | 16 | 124 | 3.74 | 225 | 4 | - |
| C | openai/gpt-6-luna | 40 | 8 | 153 | 0.262 | 15.7 | 2 | 18.5 |

#### Conferência de custo com o saldo da chave OpenRouter
| snapshot_inicial | snapshot_final | n | soma_raw_ABC_usd | soma_arquivados_usd | soma_jsonl_total_usd | delta_key_usage_usd | delta_credits_usage_usd | diferenca_saldo_vs_soma_usd | diferenca_pct |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| pre_smoke_test | bloqueio_402 | 2577 | 0.109 | 0.0383 | 0.147 | 0.149 | 0.149 | 0.00185 | 1.24 |

#### Estabilidade entre as 3 repetições
| condicao | modelo | primitivo | n | fracao_itens_mudou | n_itens_mudou | dp_confianca_medio | dp_confianca_max |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | typesafe/jev-1.13 | score | 200 | 0.035 | 7 | 0.00767 | 0.0462 |
| A | typesafe/jev-1.13 | choice | 200 | 0.01 | 2 | 0.00931 | 0.103 |
| A | typesafe/jev-1.13 | noul | 200 | 0 | 0 | 0.0071 | 0.0346 |
| B | openai/gpt-4.1-nano | score | 0 | - | 0 | - | - |
| B | openai/gpt-4.1-nano | choice | 0 | - | 0 | - | - |
| B | openai/gpt-4.1-nano | noul | 0 | - | 0 | - | - |
| C | openai/gpt-6-luna | score | 0 | - | 0 | - | - |
| C | openai/gpt-6-luna | choice | 0 | - | 0 | - | - |
| C | openai/gpt-6-luna | noul | 0 | - | 0 | - | - |

#### Mini-gabarito cego (ruído do rótulo, `n = 30`)
| primitivo | n | acordo_simples | acordo_erro_le_1 | kappa_cohen | kappa_cohen_quadratico |
| --- | --- | --- | --- | --- | --- |
| score | 30 | 0.7 | 1 | 0.618 | 0.942 |
| choice | 30 | 0.9 | - | 0.832 | - |
| noul | 30 | 0.933 | - | 0.864 | - |

| condicao | modelo | primitivo | n | acuracia_vs_autor | acuracia_vs_humano | erro_le_1_vs_autor | erro_le_1_vs_humano |
| --- | --- | --- | --- | --- | --- | --- | --- |
| A | typesafe/jev-1.13 | score | 30 | 0.733 | 0.767 | 1 | 1 |
| A | typesafe/jev-1.13 | choice | 30 | 0.9 | 0.933 | - | - |
| A | typesafe/jev-1.13 | noul | 30 | 0.967 | 0.967 | - | - |
| B | openai/gpt-4.1-nano | score | 29 | 0.724 | 0.862 | 1 | 1 |
| B | openai/gpt-4.1-nano | choice | 29 | 0.862 | 0.966 | - | - |
| B | openai/gpt-4.1-nano | noul | 29 | 0.931 | 1 | - | - |
| C | openai/gpt-6-luna | score | 6 | 0.667 | 1 | 1 | 1 |
| C | openai/gpt-6-luna | choice | 5 | 1 | 1 | - | - |
| C | openai/gpt-6-luna | noul | 5 | 1 | 1 | - | - |

#### Variações (posição no Choice, Score 3 vs. 5 níveis, curva do Noul e alias `latest`)

As variações extras (`ordem_embaralhada`, `score3` e `alias_latest`) foram interrompidas pelo esgotamento dos créditos gratuitos da conta OpenRouter (`HTTP 402`, ver Seção 5). Abaixo estão os dados disponíveis, incluindo a curva de cortes do `Noul` sobre a coleta principal.

Viés de posição no Choice (parcial, interrompido por HTTP 402):
| condicao | modelo | n | n_comparacoes | pct_itens_mudou_alguma_perm | pct_comparacoes_mudou | conf_media_quando_igual | conf_media_quando_mudou |
| --- | --- | --- | --- | --- | --- | --- | --- |
| B | openai/gpt-4.1-nano | 3 | 3 | 0 | 0 | 0.833 | - |

Score 3 vs. 5 níveis:
(Não executada devido ao bloqueio HTTP 402.)

Checagem de alias (`~typesafe/jev-latest`):
(Não executada via Decisions API devido ao bloqueio HTTP 402; no catálogo `GET /api/v1/models?output_modalities=decisions` em 2026-11-30, `~typesafe/jev-latest` já redirecionava para `typesafe/jev-1.14`, diferente de `typesafe/jev-1.13`.)

Curva acertos x descartes do Noul (dados principais):
| condicao | corte_confianca | n | n_retidos | pct_descartados | acuracia_retidos |
| --- | --- | --- | --- | --- | --- |
| A | 0.5 | 600 | 496 | 17.3 | 0.976 |
| A | 0.6 | 600 | 426 | 29 | 0.979 |
| A | 0.7 | 600 | 393 | 34.5 | 0.985 |
| A | 0.8 | 600 | 344 | 42.7 | 0.991 |
| A | 0.9 | 600 | 237 | 60.5 | 1 |
| B | 0.5 | 193 | 177 | 8.29 | 0.927 |
| B | 0.6 | 193 | 177 | 8.29 | 0.927 |
| B | 0.7 | 193 | 159 | 17.6 | 0.937 |
| B | 0.8 | 193 | 150 | 22.3 | 0.953 |
| B | 0.9 | 193 | 94 | 51.3 | 0.989 |
| C | 0.5 | 52 | 52 | 0 | 0.904 |
| C | 0.6 | 52 | 52 | 0 | 0.904 |
| C | 0.7 | 52 | 52 | 0 | 0.904 |
| C | 0.8 | 52 | 52 | 0 | 0.904 |
| C | 0.9 | 52 | 48 | 7.69 | 0.917 |

## 2. Calibração e Confiança por Nível de Estrela

![Latência por condição](results/figures/latencia.png)

![Curvas de calibração por condição e primitivo](results/figures/calibracao.png)

### Tabela de calibração por faixa de confiança (`<0,5`, `0,5-0,8`, `>0,8`)
| condicao | primitivo | faixa_confianca | n | confianca_media | taxa_acerto | aviso_n_pequeno |
| --- | --- | --- | --- | --- | --- | --- |
| A | score | <0,5 | 0 | - | - | SIM (n<10) |
| A | score | 0,5–0,8 | 148 | 0.687 | 0.628 |  |
| A | score | >0,8 | 452 | 0.945 | 0.785 |  |
| A | choice | <0,5 | 47 | 0.367 | 0.596 |  |
| A | choice | 0,5–0,8 | 81 | 0.673 | 0.667 |  |
| A | choice | >0,8 | 472 | 0.989 | 0.962 |  |
| A | noul | <0,5 | 104 | 0.31 | 0.798 |  |
| A | noul | 0,5–0,8 | 161 | 0.637 | 0.944 |  |
| A | noul | >0,8 | 335 | 0.923 | 0.991 |  |
| B | score | <0,5 | 0 | - | - | SIM (n<10) |
| B | score | 0,5–0,8 | 87 | 0.786 | 0.609 |  |
| B | score | >0,8 | 108 | 0.925 | 0.796 |  |
| B | choice | <0,5 | 0 | - | - | SIM (n<10) |
| B | choice | 0,5–0,8 | 69 | 0.759 | 0.681 |  |
| B | choice | >0,8 | 127 | 0.902 | 0.961 |  |
| B | noul | <0,5 | 16 | 0.263 | 0.938 |  |
| B | noul | 0,5–0,8 | 83 | 0.746 | 0.855 |  |
| B | noul | >0,8 | 94 | 0.9 | 0.989 |  |
| C | score | <0,5 | 0 | - | - | SIM (n<10) |
| C | score | 0,5–0,8 | 8 | 0.722 | 0.625 | SIM (n<10) |
| C | score | >0,8 | 47 | 0.939 | 0.702 |  |
| C | choice | <0,5 | 0 | - | - | SIM (n<10) |
| C | choice | 0,5–0,8 | 2 | 0.79 | 0.5 | SIM (n<10) |
| C | choice | >0,8 | 51 | 0.958 | 0.843 |  |
| C | noul | <0,5 | 0 | - | - | SIM (n<10) |
| C | noul | 0,5–0,8 | 0 | - | - | SIM (n<10) |
| C | noul | >0,8 | 52 | 0.972 | 0.904 |  |

![Confiança e acurácia por nível de estrela](results/figures/confianca_por_estrela.png)

### AUROC da confiança (acertos vs. erros)
| condicao | modelo | primitivo | n | n_acertos | n_erros | auroc | conf_media_acerto | conf_media_erro | delta_confianca |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | typesafe/jev-1.13 | score | 600 | 448 | 152 | 0.64 | 0.894 | 0.846 | 0.0478 |
| A | typesafe/jev-1.13 | choice | 600 | 536 | 64 | 0.83 | 0.926 | 0.659 | 0.267 |
| A | typesafe/jev-1.13 | noul | 600 | 567 | 33 | 0.876 | 0.764 | 0.325 | 0.439 |
| A | typesafe/jev-1.13 | todos | 1800 | 1551 | 249 | 0.685 | 0.857 | 0.729 | 0.129 |
| B | openai/gpt-4.1-nano | score | 195 | 139 | 56 | 0.628 | 0.873 | 0.838 | 0.0355 |
| B | openai/gpt-4.1-nano | choice | 196 | 169 | 27 | 0.799 | 0.864 | 0.774 | 0.0898 |
| B | openai/gpt-4.1-nano | noul | 193 | 179 | 14 | 0.73 | 0.787 | 0.707 | 0.0794 |
| B | openai/gpt-4.1-nano | todos | 584 | 487 | 97 | 0.662 | 0.838 | 0.801 | 0.0371 |
| C | openai/gpt-6-luna | score | 55 | 38 | 17 | 0.657 | 0.922 | 0.874 | 0.0483 |
| C | openai/gpt-6-luna | choice | 53 | 44 | 9 | 0.842 | 0.965 | 0.888 | 0.0772 |
| C | openai/gpt-6-luna | noul | 52 | 47 | 5 | 0.817 | 0.976 | 0.93 | 0.0462 |
| C | openai/gpt-6-luna | todos | 160 | 129 | 31 | 0.789 | 0.957 | 0.887 | 0.0694 |

### Cascata offline (`A -> C`) vs. escalonamento aleatório
![Cascata offline A para C](results/figures/cascata.png)

| primitivo | limiar | n | n_escalados | fracao_escalada | acuracia_cascata | acuracia_aleatorio_media | acuracia_aleatorio_dp | ganho_vs_aleatorio_pp | custo_1000_esperado_usd | latencia_mediana_esperada_s | latencia_media_esperada_s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| score | 0.0 (só A) | 55 | 0 | 0 | 0.673 | 0.673 | 0 | 0 | 0.0317 | 0.39 | 0.446 |
| score | 0.5 | 55 | 0 | 0 | 0.673 | 0.673 | 0 | 0 | 0.0317 | 0.39 | 0.446 |
| score | 0.6 | 55 | 1 | 0.0182 | 0.673 | 0.673 | 0.00812 | -0.0727 | 0.033 | 0.411 | 0.47 |
| score | 0.7 | 55 | 8 | 0.145 | 0.691 | 0.675 | 0.0231 | 1.56 | 0.0424 | 0.553 | 0.637 |
| score | 0.8 | 55 | 16 | 0.291 | 0.727 | 0.678 | 0.0243 | 4.91 | 0.0532 | 0.716 | 0.827 |
| score | 0.9 | 55 | 27 | 0.491 | 0.691 | 0.684 | 0.0302 | 0.673 | 0.0679 | 0.94 | 1.09 |
| score | 1.0+ (A+C) | 55 | 55 | 1 | 0.691 | 0.691 | 0 | 0 | 0.106 | 1.51 | 1.75 |
| choice | 0.0 (só A) | 53 | 0 | 0 | 0.849 | 0.849 | 0 | 0 | 0.0317 | 0.39 | 0.446 |
| choice | 0.5 | 53 | 7 | 0.132 | 0.868 | 0.845 | 0.0191 | 2.33 | 0.0414 | 0.538 | 0.619 |
| choice | 0.6 | 53 | 10 | 0.189 | 0.868 | 0.845 | 0.0213 | 2.27 | 0.0456 | 0.601 | 0.693 |
| choice | 0.7 | 53 | 14 | 0.264 | 0.849 | 0.842 | 0.027 | 0.689 | 0.0512 | 0.686 | 0.792 |
| choice | 0.8 | 53 | 16 | 0.302 | 0.83 | 0.842 | 0.0271 | -1.13 | 0.054 | 0.728 | 0.841 |
| choice | 0.9 | 53 | 18 | 0.34 | 0.83 | 0.843 | 0.0268 | -1.26 | 0.0568 | 0.77 | 0.891 |
| choice | 1.0+ (A+C) | 53 | 53 | 1 | 0.83 | 0.83 | 0 | 0 | 0.106 | 1.51 | 1.75 |
| noul | 0.0 (só A) | 52 | 0 | 0 | 0.885 | 0.885 | 0 | 0 | 0.0317 | 0.39 | 0.446 |
| noul | 0.5 | 52 | 13 | 0.25 | 0.904 | 0.886 | 0.019 | 1.74 | 0.0502 | 0.67 | 0.774 |
| noul | 0.6 | 52 | 18 | 0.346 | 0.904 | 0.891 | 0.0195 | 1.24 | 0.0572 | 0.778 | 0.899 |
| noul | 0.7 | 52 | 20 | 0.385 | 0.904 | 0.892 | 0.0214 | 1.21 | 0.0601 | 0.821 | 0.95 |
| noul | 0.8 | 52 | 23 | 0.442 | 0.904 | 0.892 | 0.021 | 1.13 | 0.0643 | 0.885 | 1.03 |
| noul | 0.9 | 52 | 30 | 0.577 | 0.904 | 0.895 | 0.0198 | 0.875 | 0.0743 | 1.04 | 1.2 |
| noul | 1.0+ (A+C) | 52 | 52 | 1 | 0.904 | 0.904 | 0 | 0 | 0.106 | 1.51 | 1.75 |
| todos | 0.0 (só A) | 160 | 0 | 0 | 0.8 | 0.8 | 0 | 0 | 0.0317 | 0.39 | 0.446 |
| todos | 0.5 | 160 | 20 | 0.125 | 0.812 | 0.801 | 0.0117 | 1.18 | 0.0409 | 0.53 | 0.61 |
| todos | 0.6 | 160 | 29 | 0.181 | 0.812 | 0.801 | 0.0117 | 1.15 | 0.0451 | 0.593 | 0.684 |
| todos | 0.7 | 160 | 42 | 0.263 | 0.812 | 0.801 | 0.0143 | 1.16 | 0.0511 | 0.684 | 0.79 |
| todos | 0.8 | 160 | 55 | 0.344 | 0.819 | 0.801 | 0.0148 | 1.75 | 0.0571 | 0.775 | 0.896 |
| todos | 0.9 | 160 | 75 | 0.469 | 0.806 | 0.802 | 0.0154 | 0.428 | 0.0663 | 0.915 | 1.06 |
| todos | 1.0+ (A+C) | 160 | 160 | 1 | 0.806 | 0.806 | 0 | 0 | 0.106 | 1.51 | 1.75 |

## 3. A confiança significa alguma coisa?

Na separação entre acertos e erros agregando os três primitivos, os valores de AUROC e diferença de confiança média foram: A (`typesafe/jev-1.13`, n=1800): AUROC = 0.685, diferença média (acertos - erros) = 0.13; B (`openai/gpt-4.1-nano`, n=584): AUROC = 0.662, diferença média (acertos - erros) = 0.037; C (`openai/gpt-6-luna`, n=160): AUROC = 0.789, diferença média (acertos - erros) = 0.069. Por nível de estrela, a confiança média caiu nas avaliações intermediárias (2 a 4 estrelas) em comparação às extremas (1 e 5 estrelas): A: 0.938 em 1 e 5 estrelas contra 0.774 em 2 a 4 estrelas (queda de 0.16); B: 0.895 em 1 e 5 estrelas contra 0.791 em 2 a 4 estrelas (queda de 0.1); C: 0.983 em 1 e 5 estrelas contra 0.914 em 2 a 4 estrelas (queda de 0.069). Na auditoria cega pós-hoc das discordâncias do Jev (alta confiança: n=15, baixa confiança: n=15), `modelo_errou` ocorreu em 0% no grupo alta contra 6.67% no grupo baixa; `rotulo_discutivel` e `ambos_defensaveis` somaram 100% (alta) contra 93.3% (baixa). Na cascata offline A para C (n=160 decisões pareadas), o ganho sobre o escalonamento aleatório de mesma fração variou de 0.43 p.p. (limiar 0.9) a 1.7 p.p. (limiar 0.8, fração escalada de 34.4%), indicando sinal modesto ou misto em relação ao acaso.

### Resultados da auditoria cega das discordâncias do Jev
Esta auditoria é pós-hoc (condicionada a casos em que o modelo divergiu do autor) e está mais sujeita a viés de julgamento do que o mini-gabarito cego.

| grupo_confianca | n | confianca_media_jev | n_modelo_errou | pct_modelo_errou | n_rotulo_discutivel | pct_rotulo_discutivel | n_ambos_defensaveis | pct_ambos_defensaveis |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| alta | 15 | 0.944 | 0 | 0 | 1 | 6.67 | 14 | 93.3 |
| baixa | 15 | 0.737 | 1 | 6.67 | 4 | 26.7 | 10 | 66.7 |
| todos | 30 | 0.841 | 1 | 3.33 | 5 | 16.7 | 24 | 80 |

## 4. Reformulações de pergunta mais instrutivas

A tipagem exigida pelo Jev (`score`, `choice`, `noul`) motivou três definições explícitas nas perguntas (aplicadas igualmente em A, B e C em `src/config.py`): (1) no **Score**, detalhar cinco âncoras ordenadas indicando o peso entre elogios e críticas em cada degrau, porque o primitivo avalia descrições ordenadas sem receber números externos; (2) no **Choice**, definir `neutro` como avaliação mista/equilibrada (3 estrelas) e não como texto sem emoção; e (3) no **Noul**, especificar `criteria` binários deixando claro que apenas 4-5 estrelas contam como recomendação (`true`), enquanto 3 estrelas ficam em `false`. Com o bloqueio de créditos (`HTTP 402`), não foi possível rodar variantes `reformulada_vN` depois da coleta para medir separadamente o efeito da redação em B e C.

Registro das definições e ajustes de pergunta motivados pela estrutura tipada do Jev (`Choice`, `Score`, `Noul`). O gabarito, derivado das estrelas dadas pelo autor, permaneceu inalterado.

### Ajustes feitos antes da execução principal

#### 1. `Score` (5 níveis): adição de âncoras ordenadas (`0..4`)
- **Pergunta antes:** *"Quantas estrelas o autor deu? (1 a 5)"*
- **Pergunta depois (`src/config.py`):** *"Com base exclusivamente no texto desta avaliação, quantas estrelas (de 1 a 5) o autor atribuiu ao estabelecimento/serviço?"* com cinco âncoras ordenadas no array `criteria` (de 1 estrela como experiência péssima sem aspectos positivos até 5 estrelas como excelente sem ressalvas relevantes, com 3 estrelas descrevendo elogios e críticas de peso parecido).
- **Motivo:** o primitivo `score` da Decisions API exige descrições ordenadas em `criteria` e não recebe rótulos numéricos externos. Sem âncoras definindo o peso entre elogios e críticas em cada nível, as fronteiras entre 2 vs. 3 e 4 vs. 5 ficam ambíguas para A, B e C.

#### 2. `Choice` (3 opções): delimitação de `neutro`
- **Pergunta antes:** *"O tom geral é negativo, neutro ou positivo?"*
- **Pergunta depois (`src/config.py`):** *"Qual é o tom geral desta avaliação?"* com `criteria` explicitando que `neutro` corresponde a tom equilibrado, misto ou mediano (3 estrelas), no qual elogios e críticas têm peso semelhante.
- **Motivo:** em avaliações de restaurantes e serviços, `neutro` costuma ser interpretado como texto meramente informativo, enquanto no gabarito derivado de estrelas a classe representa avaliações mistas de 3 estrelas.

#### 3. `Noul` (binário): definição da fronteira de recomendação (4-5 vs. 1-3 estrelas)
- **Pergunta antes:** *"O autor recomendaria este lugar/produto?"*
- **Pergunta depois (`src/config.py`):** *"Com base exclusivamente no texto desta avaliação, o autor recomendaria este lugar/produto a outra pessoa?"* com `criteria` separando `true` (satisfação clara, 4-5 estrelas) de `false` (críticas importantes ou postura mediana/ambivalente, 1-3 estrelas).
- **Motivo:** o `noul` avalia uma proposição binária sem faixa intermediária; sem `criteria`, avaliações de 3 estrelas geram dúvida sobre se "não desgostou" deveria contar como recomendação.

### Reexecução de variantes pós-coleta (`reformulada_vN`)

Não foi executada devido ao esgotamento dos créditos gratuitos da conta OpenRouter (`HTTP 402` em `2026-12-01T01:11:59Z`, detalhado em `BARREIRAS.md`). Como os três ajustes acima foram aplicados simultaneamente em A, B e C antes do piloto, não foi possível isolar em rodadas separadas quanto do desempenho veio da redação das perguntas frente às diferenças entre modelos.

## 5. Barreiras encontradas

Registro cronológico de limites, erros de API e bloqueios observados durante o experimento.

### 1. Reserva excessiva de `max_tokens` e saldo baixo no smoke test (`HTTP 402`, 2026-11-30)

- **Data/hora (UTC):** `2026-12-01T00:46:12Z` (2026-11-30 21:46 BRT)
- **Onde ocorreu:** teste inicial da Condição C (`openai/gpt-4.1`) em `src/clients.py`.
- **Saldo reportado pela API no momento:** `key_is_free_tier=true`, `key_limit_usd=50`, `credits_total_usd=0`, `credits_usage_usd=0.054063288`.
- **Mensagem de erro:**
  ```text
  HTTP 402: This request requires more credits, or fewer max_tokens. You requested up to 65536 tokens, but can only afford 3648. (limit_source: openrouter_credits; remedy_hint: Add credits at https://openrouter.ai/settings/credits, or lower max_tokens / prompt size to fit your remaining balance.)
  ```
- **O que aconteceu depois:** sem `max_tokens` explícito, o OpenRouter tentou reservar o máximo de saída padrão do modelo (32.768 a 65.536 tokens). Ao limitar `max_tokens=64` (suficiente para o JSON de ~14 a 25 tokens), o teste inicial passou com HTTP 200 em B (`$0.0000784`) e C (`$0.0015680`).

### 2. Rate limit de 20 RPM em `openai/gpt-6-luna` (`HTTP 429`, 2026-11-30)

- **Data/hora (UTC):** `2026-12-01T01:00:18Z` (2026-11-30 22:00 BRT)
- **Onde ocorreu:** piloto de 10 itens (30 chamadas sequenciais) na Condição C após a troca para `openai/gpt-6-luna`.
- **Contagem:** 24 sucessos e 6 erros `HTTP 429` (chamadas 21 a 26 da sequência).
- **Mensagem de erro:**
  ```text
  HTTP 429: Rate limit exceeded: new-account-rpm/openai/gpt-6-luna-20260922. Rate limit reached: new accounts are limited to 20 requests per minute for this model. Please retry shortly.
  ```
- **Impacto:** `openai/gpt-6-luna` sofreu teto estrito de 20 requisições por minuto nesta conta (A e B não sofreram esse limite). Foi adicionado controle de ritmo (`18.5 RPM`) e espera pelo cabeçalho `X-RateLimit-Reset` em `src/run_experiment.py`, o que restringiu o throughput de C no modo concorrente (e elevaria o tempo total de 1.800 chamadas de C para cerca de 90 a 100 minutos).

### 3. Esgotamento dos créditos gratuitos da conta OpenRouter (`HTTP 402`, 2026-11-30)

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

## 6. Limites do experimento

1. **Rótulo ruidoso:** as estrelas do `Yelp/yelp_review_full` refletem a avaliação subjetiva de cada autor, como medido no mini-gabarito cego (`n = 30`).
2. **Possível contaminação do dataset:** `yelp_review_full` é um benchmark público de 2015 e modelos recentes podem já ter visto parte desses textos durante o treinamento.
3. **Tarefa específica de sentimento:** classificar avaliações com estrelas é uma tarefa comum e relativamente direta; os resultados não se estendem automaticamente a tarefas abertas ou mais complexas.
4. **Amostra estratificada e filtrada:** foram sorteadas exatamente 40 avaliações por nível de estrela (1 a 5) com mais de 150 palavras, o que difere da distribuição natural de notas e comprimentos no Yelp.
5. **Auditoria pós-hoc:** a revisão das 30 discordâncias do Jev ocorre depois de conhecido o desacordo com o autor, sendo mais propensa a viés do que o mini-gabarito cego prévio.
6. **Tamanho de amostra (`n` pequeno):** `n = 200` na amostra principal (e menor em B e C após o bloqueio de créditos), `n = 30` no mini-gabarito e `n = 30` na auditoria geram incerteza estatística relevante, sobretudo em faixas com `n < 10`.
7. **Overhead de rede e roteamento:** a latência medida no cliente (`time.perf_counter()`) inclui rede, TLS e roteamento do OpenRouter até os provedores, não apenas o tempo de inferência. O limite de 20 RPM em `openai/gpt-6-luna` também restringiu o throughput de C.
8. **Deriva do alias `latest`:** no catálogo do OpenRouter, `~typesafe/jev-latest` já aponta para `typesafe/jev-1.14`, diferente da versão fixa `typesafe/jev-1.13`.

## 7. Reprodutibilidade

- **Data:** 2026-12-01 01:28 UTC
- **Python:** `3.12.3` (Linux-7.0.0-43-generic-x86_64-with-glibc2.39)
- **Pacotes principais (`requirements.txt`):** `datasets==5.2.0`, `matplotlib==3.11.2`, `numpy==2.5.5`, `openai==3.61.0`, `pandas==3.1.2`, `python-dotenv==1.2.4`, `requests==2.34.2`, `scikit-learn==1.9.1`, `scipy==1.18.1`
- **Seed:** `42`
- **Dataset:** `Yelp/yelp_review_full`, split `test`, revisão `c1f9ee939b7d05667af864ee1cb066393154bf85`
- **SHA-256 de `data/amostra.csv`:** `038ba300b77a570376646254a598eab11cf07b113b558d866c3b90b390b0c839  amostra.csv`
- **Modelos:**
  - Condição A: `typesafe/jev-1.13` (preços consultados em `2026-11-30`)
  - Condição A (alias): `~typesafe/jev-latest`
  - Condição B: `openai/gpt-4.1-nano` (preços consultados em `2026-11-30`)
  - Condição C: `openai/gpt-6-luna` (preços consultados em `2026-11-30`)

### Comandos para reproduzir do zero

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python src/prepara_dados.py
# Preencher data/mini_gabarito_cego.csv manualmente antes das chamadas
.venv/bin/python -m src.saldo --etiqueta pre_escala
.venv/bin/python -m src.run_experiment --modo escala --condicoes A B C
.venv/bin/python -m src.run_experiment --modo variacoes --condicoes A B C
.venv/bin/python -m src.saldo --etiqueta pos_escala
.venv/bin/python -m src.metrics_cost_latency
.venv/bin/python -m src.metrics_quality
.venv/bin/python -m src.auditoria --gerar
# Preencher data/auditoria_cega.csv manualmente
.venv/bin/python -m src.auditoria --analisar
.venv/bin/python -m src.cascata
.venv/bin/python -m src.report
```
