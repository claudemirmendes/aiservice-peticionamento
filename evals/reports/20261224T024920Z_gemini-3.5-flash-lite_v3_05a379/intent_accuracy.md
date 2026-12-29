# Relatório de Avaliação — Intent Router Baseline

- **Data da execução:** 2026-12-24T02:49:20.644084+00:00
- **Modelo:** `gemini-3.5-flash-lite`
- **Prompt:** `peticionamento/router` (versão: `3`)
- **Meta experimental:** 95.0% (ABAIXO DA META)

## Resumo Geral

- **Total de exemplos:** 100
- **Classificações válidas:** 93
- **Total de acertos:** 87
- **Total de erros:** 13
  - Erros de classificação (válidos incorretos): 6
  - Falhas estruturais: 0 (0.00%)
  - Falhas de integração: 7 (7.00% — HTTP 429: 5, HTTP 503: 2)
- **Taxa de acerto sobre o total solicitado (Overall Accuracy):** 87.00%
- **Accuracy das classificações válidas (Valid Accuracy):** 93.55%
- **Macro F1-score (classificações válidas):** 0.9355

## Métricas por Intenção (Classificações Válidas + Taxa Total)

| Intenção | Total | Válidos | Acertos | Erros | Acc Total | Acc Válidas | Precision | Recall | F1-score |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `revise` | 20 | 20 | 20 | 0 | 100.00% | 100.00% | 0.8696 | 1.0000 | 0.9302 |
| `draft` | 20 | 16 | 16 | 4 | 80.00% | 100.00% | 0.9412 | 1.0000 | 0.9697 |
| `explain` | 20 | 18 | 17 | 3 | 85.00% | 94.44% | 0.9444 | 0.9444 | 0.9444 |
| `clarify` | 20 | 20 | 15 | 5 | 75.00% | 75.00% | 0.9375 | 0.7500 | 0.8333 |
| `out_of_scope` | 20 | 19 | 19 | 1 | 95.00% | 100.00% | 1.0000 | 1.0000 | 1.0000 |

## Matriz de Confusão (Classificações Válidas)

Imagem gerada em `intent_confusion_matrix.png`.

| Esperado \ Previsto | `revise` | `draft` | `explain` | `clarify` | `out_of_scope` |
|---|---:|---:|---:|---:|---:|
| `revise` | 20 | 0 | 0 | 0 | 0 |
| `draft` | 0 | 16 | 0 | 0 | 0 |
| `explain` | 0 | 0 | 17 | 1 | 0 |
| `clarify` | 3 | 1 | 1 | 15 | 0 |
| `out_of_scope` | 0 | 0 | 0 | 0 | 19 |

## Latência e Consumo de Tokens

- **Latência média:** 2039.51 ms (mín: 884.75 ms, P50: 1558.86 ms, P95: 4585.91 ms, máx: 8269.76 ms, total: 203951.14 ms)
- **Tokens de entrada:** 21542
- **Tokens de saída:** 916
- **Total de tokens:** 22458

## Casos Incorretamente Classificados / Falhas

| ID | Esperado | Obtido | Erro Estrutural | Erro Integração | HTTP | Latência (ms) |
|---|---|---|---|---|---:|---:|
| `D12` | `draft` | `N/A` | - | GeminiUnavailable | 503 | 3372.67 |
| `D13` | `draft` | `N/A` | - | GeminiUnavailable | 429 | 2492.0 |
| `D17` | `draft` | `N/A` | - | GeminiUnavailable | 503 | 2876.05 |
| `D20` | `draft` | `N/A` | - | GeminiUnavailable | 429 | 2435.21 |
| `E13` | `explain` | `clarify` | - | - | - | 2116.48 |
| `E17` | `explain` | `N/A` | - | GeminiUnavailable | 429 | 2421.26 |
| `E18` | `explain` | `N/A` | - | GeminiUnavailable | 429 | 2493.56 |
| `C06` | `clarify` | `explain` | - | - | - | 3905.49 |
| `C10` | `clarify` | `revise` | - | - | - | 1031.77 |
| `C11` | `clarify` | `draft` | - | - | - | 1338.55 |
| `C13` | `clarify` | `revise` | - | - | - | 2071.77 |
| `C14` | `clarify` | `revise` | - | - | - | 1250.23 |
| `O17` | `out_of_scope` | `N/A` | - | GeminiUnavailable | 429 | 2814.31 |
