# Relatório de Avaliação — Intent Router Baseline

- **Data da execução:** 2026-12-24T03:15:58.846568+00:00
- **Modelo:** `gemini-3.5-flash-lite`
- **Prompt:** `peticionamento/router` (versão: `4`)
- **Meta experimental:** 95.0% (ABAIXO DA META)

## Resumo Geral

- **Total de exemplos:** 100
- **Classificações válidas:** 93
- **Total de acertos:** 92
- **Total de erros:** 8
  - Erros de classificação (válidos incorretos): 1
  - Falhas estruturais: 0 (0.00%)
  - Falhas de integração: 7 (7.00% — HTTP 429: 7)
- **Taxa de acerto sobre o total solicitado (Overall Accuracy):** 92.00%
- **Accuracy das classificações válidas (Valid Accuracy):** 98.92%
- **Macro F1-score (classificações válidas):** 0.9894

## Métricas por Intenção (Classificações Válidas + Taxa Total)

| Intenção | Total | Válidos | Acertos | Erros | Acc Total | Acc Válidas | Precision | Recall | F1-score |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `revise` | 20 | 20 | 20 | 0 | 100.00% | 100.00% | 0.9524 | 1.0000 | 0.9756 |
| `draft` | 20 | 18 | 18 | 2 | 90.00% | 100.00% | 1.0000 | 1.0000 | 1.0000 |
| `explain` | 20 | 18 | 18 | 2 | 90.00% | 100.00% | 1.0000 | 1.0000 | 1.0000 |
| `clarify` | 20 | 18 | 17 | 3 | 85.00% | 94.44% | 1.0000 | 0.9444 | 0.9714 |
| `out_of_scope` | 20 | 19 | 19 | 1 | 95.00% | 100.00% | 1.0000 | 1.0000 | 1.0000 |

## Matriz de Confusão (Classificações Válidas)

Imagem gerada em `intent_confusion_matrix.png`.

| Esperado \ Previsto | `revise` | `draft` | `explain` | `clarify` | `out_of_scope` |
|---|---:|---:|---:|---:|---:|
| `revise` | 20 | 0 | 0 | 0 | 0 |
| `draft` | 0 | 18 | 0 | 0 | 0 |
| `explain` | 0 | 0 | 18 | 0 | 0 |
| `clarify` | 1 | 0 | 0 | 17 | 0 |
| `out_of_scope` | 0 | 0 | 0 | 0 | 19 |

## Latência e Consumo de Tokens

- **Latência média:** 1864.13 ms (mín: 851.45 ms, P50: 1167.54 ms, P95: 3975.88 ms, máx: 8013.39 ms, total: 186413.3 ms)
- **Tokens de entrada:** 56287
- **Tokens de saída:** 962
- **Total de tokens:** 57249

## Casos Incorretamente Classificados / Falhas

| ID | Esperado | Obtido | Erro Estrutural | Erro Integração | HTTP | Latência (ms) |
|---|---|---|---|---|---:|---:|
| `ND01` | `draft` | `N/A` | - | GeminiUnavailable | 429 | 2502.84 |
| `ND06` | `draft` | `N/A` | - | GeminiUnavailable | 429 | 2476.2 |
| `NE02` | `explain` | `N/A` | - | GeminiUnavailable | 429 | 2443.06 |
| `NE05` | `explain` | `N/A` | - | GeminiUnavailable | 429 | 2442.31 |
| `NC01` | `clarify` | `N/A` | - | GeminiUnavailable | 429 | 3333.06 |
| `NC13` | `clarify` | `revise` | - | - | - | 990.32 |
| `NC19` | `clarify` | `N/A` | - | GeminiUnavailable | 429 | 8013.39 |
| `NO01` | `out_of_scope` | `N/A` | - | GeminiUnavailable | 429 | 2484.64 |
