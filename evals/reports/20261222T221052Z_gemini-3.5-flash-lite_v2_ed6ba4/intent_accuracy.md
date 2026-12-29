# Relatório de Avaliação — Intent Router Baseline

- **Data da execução:** 2026-12-22T22:10:52.795907+00:00
- **Modelo:** `gemini-3.5-flash-lite`
- **Prompt:** `peticionamento/router` (versão: `2`)
- **Meta experimental:** 95.0% (ABAIXO DA META)

## Resumo Geral

- **Total de exemplos:** 100
- **Classificações válidas:** 86
- **Total de acertos:** 83
- **Total de erros:** 17
  - Erros de classificação (válidos incorretos): 3
  - Falhas estruturais: 0 (0.00%)
  - Falhas de integração: 14 (14.00% — HTTP 429: 6, HTTP 503: 8)
- **Taxa de acerto sobre o total solicitado (Overall Accuracy):** 83.00%
- **Accuracy das classificações válidas (Valid Accuracy):** 96.51%
- **Macro F1-score (classificações válidas):** 0.9650

## Métricas por Intenção (Classificações Válidas + Taxa Total)

| Intenção | Total | Válidos | Acertos | Erros | Acc Total | Acc Válidas | Precision | Recall | F1-score |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `revise` | 20 | 18 | 18 | 2 | 90.00% | 100.00% | 1.0000 | 1.0000 | 1.0000 |
| `draft` | 20 | 17 | 16 | 4 | 80.00% | 94.12% | 1.0000 | 0.9412 | 0.9697 |
| `explain` | 20 | 18 | 16 | 4 | 80.00% | 88.89% | 1.0000 | 0.8889 | 0.9412 |
| `clarify` | 20 | 16 | 16 | 4 | 80.00% | 100.00% | 0.8421 | 1.0000 | 0.9143 |
| `out_of_scope` | 20 | 17 | 17 | 3 | 85.00% | 100.00% | 1.0000 | 1.0000 | 1.0000 |

## Matriz de Confusão (Classificações Válidas)

Imagem gerada em `intent_confusion_matrix.png`.

| Esperado \ Previsto | `revise` | `draft` | `explain` | `clarify` | `out_of_scope` |
|---|---:|---:|---:|---:|---:|
| `revise` | 18 | 0 | 0 | 0 | 0 |
| `draft` | 0 | 16 | 0 | 1 | 0 |
| `explain` | 0 | 0 | 16 | 2 | 0 |
| `clarify` | 0 | 0 | 0 | 16 | 0 |
| `out_of_scope` | 0 | 0 | 0 | 0 | 17 |

## Latência e Consumo de Tokens

- **Latência média:** 2500.61 ms (mín: 511.08 ms, P50: 1782.54 ms, P95: 5916.46 ms, máx: 7227.34 ms, total: 250060.6 ms)
- **Tokens de entrada:** 24957
- **Tokens de saída:** 880
- **Total de tokens:** 25837

## Casos Incorretamente Classificados / Falhas

| ID | Esperado | Obtido | Erro Estrutural | Erro Integração | HTTP | Latência (ms) |
|---|---|---|---|---|---:|---:|
| `R15` | `revise` | `N/A` | - | GeminiUnavailable | 429 | 535.01 |
| `R18` | `revise` | `N/A` | - | GeminiUnavailable | 429 | 537.84 |
| `D01` | `draft` | `N/A` | - | GeminiUnavailable | 503 | 894.82 |
| `D08` | `draft` | `N/A` | - | GeminiUnavailable | 503 | 7227.34 |
| `D14` | `draft` | `N/A` | - | GeminiUnavailable | 429 | 532.34 |
| `D20` | `draft` | `clarify` | - | - | - | 2461.41 |
| `E06` | `explain` | `N/A` | - | GeminiUnavailable | 503 | 1581.11 |
| `E10` | `explain` | `clarify` | - | - | - | 1407.87 |
| `E11` | `explain` | `N/A` | - | GeminiUnavailable | 429 | 587.47 |
| `E13` | `explain` | `clarify` | - | - | - | 1177.03 |
| `C08` | `clarify` | `N/A` | - | GeminiUnavailable | 503 | 1265.39 |
| `C11` | `clarify` | `N/A` | - | GeminiUnavailable | 503 | 671.82 |
| `C12` | `clarify` | `N/A` | - | GeminiUnavailable | 503 | 3219.35 |
| `C15` | `clarify` | `N/A` | - | GeminiUnavailable | 503 | 893.65 |
| `O04` | `out_of_scope` | `N/A` | - | GeminiUnavailable | 503 | 1602.36 |
| `O05` | `out_of_scope` | `N/A` | - | GeminiUnavailable | 429 | 511.08 |
| `O06` | `out_of_scope` | `N/A` | - | GeminiUnavailable | 429 | 681.29 |
