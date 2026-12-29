# Relatório de Avaliação — Intent Router Baseline

- **Data da execução:** 2026-12-22T21:04:48.180141+00:00
- **Modelo:** `gemini-3.5-flash-lite`
- **Prompt:** `peticionamento/router` (versão: `1`)
- **Meta experimental:** 95.0% (ABAIXO DA META)

## Resumo Geral

- **Total de exemplos:** 100
- **Classificações válidas:** 85
- **Total de acertos:** 81
- **Total de erros:** 19
  - Erros de classificação (válidos incorretos): 4
  - Falhas estruturais: 0 (0.00%)
  - Falhas de integração: 15 (15.00% — HTTP 429: 8, HTTP 503: 7)
- **Taxa de acerto sobre o total solicitado (Overall Accuracy):** 81.00%
- **Accuracy das classificações válidas (Valid Accuracy):** 95.29%
- **Macro F1-score (classificações válidas):** 0.9533

## Métricas por Intenção (Classificações Válidas + Taxa Total)

| Intenção | Total | Válidos | Acertos | Erros | Acc Total | Acc Válidas | Precision | Recall | F1-score |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `revise` | 20 | 18 | 18 | 2 | 90.00% | 100.00% | 0.9474 | 1.0000 | 0.9730 |
| `draft` | 20 | 14 | 14 | 6 | 70.00% | 100.00% | 1.0000 | 1.0000 | 1.0000 |
| `explain` | 20 | 20 | 19 | 1 | 95.00% | 95.00% | 0.9048 | 0.9500 | 0.9268 |
| `clarify` | 20 | 16 | 13 | 7 | 65.00% | 81.25% | 0.9286 | 0.8125 | 0.8667 |
| `out_of_scope` | 20 | 17 | 17 | 3 | 85.00% | 100.00% | 1.0000 | 1.0000 | 1.0000 |

## Matriz de Confusão (Classificações Válidas)

Imagem gerada em `intent_confusion_matrix.png`.

| Esperado \ Previsto | `revise` | `draft` | `explain` | `clarify` | `out_of_scope` |
|---|---:|---:|---:|---:|---:|
| `revise` | 18 | 0 | 0 | 0 | 0 |
| `draft` | 0 | 14 | 0 | 0 | 0 |
| `explain` | 0 | 0 | 19 | 1 | 0 |
| `clarify` | 1 | 0 | 2 | 13 | 0 |
| `out_of_scope` | 0 | 0 | 0 | 0 | 17 |

## Latência e Consumo de Tokens

- **Latência média:** 2142.85 ms (mín: 519.56 ms, P50: 1733.7 ms, P95: 5281.74 ms, máx: 8125.96 ms, total: 214284.66 ms)
- **Tokens de entrada:** 17564
- **Tokens de saída:** 869
- **Total de tokens:** 18433

## Casos Incorretamente Classificados / Falhas

| ID | Esperado | Obtido | Erro Estrutural | Erro Integração | HTTP | Latência (ms) |
|---|---|---|---|---|---:|---:|
| `R15` | `revise` | `N/A` | - | GeminiUnavailable | 503 | 1475.17 |
| `R17` | `revise` | `N/A` | - | GeminiUnavailable | 503 | 4137.44 |
| `D06` | `draft` | `N/A` | - | GeminiUnavailable | 503 | 942.47 |
| `D12` | `draft` | `N/A` | - | GeminiUnavailable | 503 | 861.27 |
| `D17` | `draft` | `N/A` | - | GeminiUnavailable | 429 | 583.52 |
| `D18` | `draft` | `N/A` | - | GeminiUnavailable | 429 | 546.43 |
| `D19` | `draft` | `N/A` | - | GeminiUnavailable | 429 | 522.31 |
| `D20` | `draft` | `N/A` | - | GeminiUnavailable | 503 | 1072.69 |
| `E13` | `explain` | `clarify` | - | - | - | 1321.04 |
| `C06` | `clarify` | `explain` | - | - | - | 2141.09 |
| `C12` | `clarify` | `explain` | - | - | - | 1007.26 |
| `C13` | `clarify` | `revise` | - | - | - | 1399.32 |
| `C14` | `clarify` | `N/A` | - | GeminiUnavailable | 429 | 519.56 |
| `C15` | `clarify` | `N/A` | - | GeminiUnavailable | 429 | 525.17 |
| `C16` | `clarify` | `N/A` | - | GeminiUnavailable | 429 | 639.53 |
| `C20` | `clarify` | `N/A` | - | GeminiUnavailable | 429 | 520.14 |
| `O02` | `out_of_scope` | `N/A` | - | GeminiUnavailable | 429 | 526.4 |
| `O13` | `out_of_scope` | `N/A` | - | GeminiUnavailable | 503 | 3114.98 |
| `O17` | `out_of_scope` | `N/A` | - | GeminiUnavailable | 503 | 902.48 |
