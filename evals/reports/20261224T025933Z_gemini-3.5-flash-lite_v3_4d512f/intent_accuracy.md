# Relatório de Avaliação — Intent Router Baseline

- **Data da execução:** 2026-12-24T02:59:33.516602+00:00
- **Modelo:** `gemini-3.5-flash-lite`
- **Prompt:** `peticionamento/router` (versão: `3`)
- **Meta experimental:** 95.0% (ABAIXO DA META)

## Resumo Geral

- **Total de exemplos:** 100
- **Classificações válidas:** 94
- **Total de acertos:** 84
- **Total de erros:** 16
  - Erros de classificação (válidos incorretos): 10
  - Falhas estruturais: 0 (0.00%)
  - Falhas de integração: 6 (6.00% — HTTP 429: 5, HTTP unknown: 1)
- **Taxa de acerto sobre o total solicitado (Overall Accuracy):** 84.00%
- **Accuracy das classificações válidas (Valid Accuracy):** 89.36%
- **Macro F1-score (classificações válidas):** 0.8929

## Métricas por Intenção (Classificações Válidas + Taxa Total)

| Intenção | Total | Válidos | Acertos | Erros | Acc Total | Acc Válidas | Precision | Recall | F1-score |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `revise` | 20 | 20 | 19 | 1 | 95.00% | 95.00% | 0.7308 | 0.9500 | 0.8261 |
| `draft` | 20 | 19 | 19 | 1 | 95.00% | 100.00% | 0.8636 | 1.0000 | 0.9268 |
| `explain` | 20 | 17 | 15 | 5 | 75.00% | 88.24% | 1.0000 | 0.8824 | 0.9375 |
| `clarify` | 20 | 19 | 12 | 8 | 60.00% | 63.16% | 1.0000 | 0.6316 | 0.7742 |
| `out_of_scope` | 20 | 19 | 19 | 1 | 95.00% | 100.00% | 1.0000 | 1.0000 | 1.0000 |

## Matriz de Confusão (Classificações Válidas)

Imagem gerada em `intent_confusion_matrix.png`.

| Esperado \ Previsto | `revise` | `draft` | `explain` | `clarify` | `out_of_scope` |
|---|---:|---:|---:|---:|---:|
| `revise` | 19 | 1 | 0 | 0 | 0 |
| `draft` | 0 | 19 | 0 | 0 | 0 |
| `explain` | 2 | 0 | 15 | 0 | 0 |
| `clarify` | 5 | 2 | 0 | 12 | 0 |
| `out_of_scope` | 0 | 0 | 0 | 0 | 19 |

## Latência e Consumo de Tokens

- **Latência média:** 1917.03 ms (mín: 849.65 ms, P50: 1293.38 ms, P95: 4198.88 ms, máx: 11496.57 ms, total: 191702.98 ms)
- **Tokens de entrada:** 22109
- **Tokens de saída:** 962
- **Total de tokens:** 23071

## Casos Incorretamente Classificados / Falhas

| ID | Esperado | Obtido | Erro Estrutural | Erro Integração | HTTP | Latência (ms) |
|---|---|---|---|---|---:|---:|
| `NR14` | `revise` | `draft` | - | - | - | 1019.74 |
| `ND14` | `draft` | `N/A` | - | GeminiUnavailable | 429 | 2436.85 |
| `NE02` | `explain` | `revise` | - | - | - | 962.77 |
| `NE12` | `explain` | `N/A` | - | GeminiUnavailable | 429 | 2892.18 |
| `NE13` | `explain` | `N/A` | - | GeminiUnavailable | 429 | 2437.81 |
| `NE14` | `explain` | `N/A` | - | GeminiUnavailable | 429 | 2443.95 |
| `NE20` | `explain` | `revise` | - | - | - | 1161.74 |
| `NC08` | `clarify` | `revise` | - | - | - | 984.36 |
| `NC10` | `clarify` | `revise` | - | - | - | 856.79 |
| `NC11` | `clarify` | `N/A` | - | GeminiUnavailable | 429 | 2852.75 |
| `NC13` | `clarify` | `revise` | - | - | - | 3119.59 |
| `NC14` | `clarify` | `revise` | - | - | - | 5250.41 |
| `NC15` | `clarify` | `draft` | - | - | - | 2899.0 |
| `NC16` | `clarify` | `revise` | - | - | - | 1238.53 |
| `NC18` | `clarify` | `draft` | - | - | - | 1048.15 |
| `NO14` | `out_of_scope` | `N/A` | - | GeminiUnavailable | - | 11496.57 |
