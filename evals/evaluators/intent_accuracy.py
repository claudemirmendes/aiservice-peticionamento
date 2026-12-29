"""Avaliador de Accuracy e métricas de classificação para o Intent Router."""

from __future__ import annotations

import csv
import json
import math
import time
from collections import Counter
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import httpx
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from fastapi import HTTPException
from pydantic import BaseModel, Field
from sklearn.metrics import (
    ConfusionMatrixDisplay,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
)

from app.core.exceptions import GeminiUnavailable
from app.modules.petition.intents import PROMPT_NAMES, Intent
from app.modules.petition.schemas import RevisionRequest, contents_for
from app.modules.petition.workflow import PetitionWorkflow
from app.observability.langfuse import LangfuseTelemetry

TARGET_ACCURACY = 0.95


class DatasetExample(BaseModel):
    id: str
    question: str
    history: list[dict] = Field(default_factory=list)
    expected_intent: Intent


@dataclass
class ExampleResult:
    id: str
    expected_intent: str
    actual_intent: str | None
    score: int
    structural_error: str | None
    integration_error: str | None
    http_status: int | None
    latency_ms: float
    input_tokens: int
    output_tokens: int
    model: str
    prompt_version: int | str | None


class _ObservationProxy:
    def __init__(self, inner, on_usage):
        self._inner = inner
        self._on_usage = on_usage

    def __enter__(self):
        if self._inner is not None:
            self._inner.__enter__()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self._inner is not None:
            return self._inner.__exit__(exc_type, exc_val, exc_tb)
        return False

    def update(self, **kwargs):
        usage = kwargs.get("usage_details")
        if isinstance(usage, dict):
            self._on_usage(
                int(usage.get("input_tokens", 0) or 0),
                int(usage.get("output_tokens", 0) or 0),
            )
        if self._inner is not None:
            self._inner.update(**kwargs)


class EvalTelemetryProxy:
    """Encapsula LangfuseTelemetry para capturar versão do prompt e tokens sem alterar app/."""

    def __init__(self, inner: LangfuseTelemetry):
        self.inner = inner
        self.last_prompt_version: int | str | None = None
        self.last_input_tokens = 0
        self.last_output_tokens = 0

    def reset_metrics(self) -> None:
        self.last_prompt_version = None
        self.last_input_tokens = 0
        self.last_output_tokens = 0

    def turn(self):
        return self.inner.turn()

    @contextmanager
    def generation(self, name: str, model: str, intent: str, prompt):
        self.last_prompt_version = getattr(prompt, "version", None)

        def _capture_usage(input_tokens: int, output_tokens: int) -> None:
            self.last_input_tokens = input_tokens
            self.last_output_tokens = output_tokens

        ctx = self.inner.generation(name, model, intent, prompt)
        with ctx as inner_obs:
            yield _ObservationProxy(inner_obs, _capture_usage)


def load_dataset(path: Path) -> list[DatasetExample]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [DatasetExample.model_validate(item) for item in raw]


def select_balanced_sample(examples: list[DatasetExample], per_intent: int) -> list[DatasetExample]:
    buckets: dict[Intent, list[DatasetExample]] = {intent: [] for intent in Intent}
    for example in examples:
        bucket = buckets[example.expected_intent]
        if len(bucket) < per_intent:
            bucket.append(example)
    ordered: list[DatasetExample] = []
    for intent in Intent:
        ordered.extend(buckets[intent])
    return ordered


def _extract_http_status(exc: Exception) -> int | None:
    if isinstance(exc, HTTPException):
        return exc.status_code
    cause = exc.__cause__
    if isinstance(cause, httpx.HTTPStatusError) and cause.response is not None:
        return cause.response.status_code
    return None


async def evaluate_example(
    workflow: PetitionWorkflow,
    telemetry_proxy: EvalTelemetryProxy,
    example: DatasetExample,
    *,
    model: str,
    api_key: str,
    langfuse_client=None,
) -> ExampleResult:
    telemetry_proxy.reset_metrics()
    request_payload = RevisionRequest(question=example.question, history=example.history)
    contents = contents_for(request_payload, example.question.strip())
    runtime = SimpleNamespace(context={"model": model, "api_key": api_key})

    actual_intent: str | None = None
    structural_error: str | None = None
    integration_error: str | None = None
    http_status: int | None = None
    score = 0

    trace_cm = (
        langfuse_client.start_as_current_observation(
            as_type="span",
            name="eval.intent_accuracy",
            metadata={"example_id": example.id, "expected_intent": example.expected_intent.value},
        )
        if langfuse_client is not None
        else telemetry_proxy.turn()
    )

    start = time.perf_counter()
    with trace_cm as root:
        try:
            result = await workflow.classify({"contents": contents}, runtime)
            if result.get("validation_error"):
                structural_error = str(result["validation_error"])
                actual_intent = None
                score = 0
            else:
                actual_intent = result["intent"].value
                score = 1 if actual_intent == example.expected_intent.value else 0
        except (GeminiUnavailable, HTTPException) as exc:
            integration_error = type(exc).__name__
            http_status = _extract_http_status(exc)
            actual_intent = None
            score = 0
        finally:
            latency_ms = round((time.perf_counter() - start) * 1000, 2)

        tech_metadata = {
            "example_id": example.id,
            "expected_intent": example.expected_intent.value,
            "actual_intent": actual_intent,
            "score": score,
            "model": model,
            "prompt_name": PROMPT_NAMES["router"],
            "prompt_version": telemetry_proxy.last_prompt_version,
            "structural_error": structural_error,
            "integration_error": integration_error,
            "http_status": http_status,
            "latency_ms": latency_ms,
        }
        if root is not None:
            root.update(metadata=tech_metadata)
        if langfuse_client is not None:
            langfuse_client.score_current_trace(
                name="intent_accuracy",
                value=score,
                data_type="NUMERIC",
                metadata=tech_metadata,
            )

    return ExampleResult(
        id=example.id,
        expected_intent=example.expected_intent.value,
        actual_intent=actual_intent,
        score=score,
        structural_error=structural_error,
        integration_error=integration_error,
        http_status=http_status,
        latency_ms=latency_ms,
        input_tokens=telemetry_proxy.last_input_tokens,
        output_tokens=telemetry_proxy.last_output_tokens,
        model=model,
        prompt_version=telemetry_proxy.last_prompt_version,
    )


def _percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    index = max(0, min(len(sorted_values) - 1, math.ceil(pct * len(sorted_values)) - 1))
    return sorted_values[index]


def compute_summary(
    results: list[ExampleResult],
    *,
    model: str,
    executed_at: str | None = None,
    target_accuracy: float = TARGET_ACCURACY,
) -> dict:
    labels = [intent.value for intent in Intent]
    total_examples = len(results)
    valid_results = [
        r for r in results if r.structural_error is None and r.integration_error is None
    ]
    valid_classifications = len(valid_results)
    correct_count = sum(r.score for r in results)
    error_count = total_examples - correct_count
    structural_error_count = sum(1 for r in results if r.structural_error is not None)
    integration_error_count = sum(1 for r in results if r.integration_error is not None)
    misclassified_count = sum(1 for r in valid_results if r.score == 0)

    overall_accuracy = round(correct_count / total_examples, 4) if total_examples else 0.0
    valid_accuracy = round(correct_count / valid_classifications, 4) if valid_classifications else 0.0
    structural_error_rate = round(structural_error_count / total_examples, 4) if total_examples else 0.0
    integration_error_rate = round(integration_error_count / total_examples, 4) if total_examples else 0.0

    y_true_valid = [r.expected_intent for r in valid_results]
    y_pred_valid = [r.actual_intent for r in valid_results if r.actual_intent is not None]

    if valid_results:
        precision_arr, recall_arr, f1_arr, _ = precision_recall_fscore_support(
            y_true_valid,
            y_pred_valid,
            labels=labels,
            average=None,
            zero_division=0,
        )
        macro_f1 = round(
            float(
                f1_score(
                    y_true_valid,
                    y_pred_valid,
                    labels=labels,
                    average="macro",
                    zero_division=0,
                )
            ),
            4,
        )
        cm = confusion_matrix(y_true_valid, y_pred_valid, labels=labels).tolist()
    else:
        precision_arr = [0.0] * len(labels)
        recall_arr = [0.0] * len(labels)
        f1_arr = [0.0] * len(labels)
        macro_f1 = 0.0
        cm = [[0 for _ in labels] for _ in labels]

    per_intent: dict[str, dict] = {}
    for idx, intent_name in enumerate(labels):
        bucket = [r for r in results if r.expected_intent == intent_name]
        bucket_valid = [
            r for r in bucket if r.structural_error is None and r.integration_error is None
        ]
        bucket_correct = sum(r.score for r in bucket)
        per_intent[intent_name] = {
            "total": len(bucket),
            "valid": len(bucket_valid),
            "correct": bucket_correct,
            "errors": len(bucket) - bucket_correct,
            "accuracy": round(bucket_correct / len(bucket), 4) if bucket else 0.0,
            "valid_accuracy": round(bucket_correct / len(bucket_valid), 4) if bucket_valid else 0.0,
            "precision": round(float(precision_arr[idx]), 4),
            "recall": round(float(recall_arr[idx]), 4),
            "f1_score": round(float(f1_arr[idx]), 4),
        }

    http_status_counts = dict(
        sorted(
            Counter(
                str(r.http_status) if r.http_status is not None else "unknown"
                for r in results
                if r.integration_error is not None
            ).items()
        )
    )

    latencies = sorted(r.latency_ms for r in results)
    input_tokens = sum(r.input_tokens for r in results)
    output_tokens = sum(r.output_tokens for r in results)
    prompt_versions = sorted(
        {str(r.prompt_version) for r in results if r.prompt_version is not None}
    )

    incorrect_cases = [
        {
            "id": r.id,
            "expected_intent": r.expected_intent,
            "actual_intent": r.actual_intent,
            "structural_error": r.structural_error,
            "integration_error": r.integration_error,
            "http_status": r.http_status,
            "latency_ms": r.latency_ms,
            "prompt_version": r.prompt_version,
        }
        for r in results
        if r.score == 0
    ]

    return {
        "executed_at": executed_at or datetime.now(timezone.utc).isoformat(),
        "model": model,
        "prompt_name": PROMPT_NAMES["router"],
        "prompt_versions": prompt_versions,
        "target_accuracy": target_accuracy,
        "meets_target": overall_accuracy >= target_accuracy,
        "total_examples": total_examples,
        "valid_classifications": valid_classifications,
        "correct_count": correct_count,
        "error_count": error_count,
        "misclassified_count": misclassified_count,
        "structural_error_count": structural_error_count,
        "structural_error_rate": structural_error_rate,
        "integration_error_count": integration_error_count,
        "integration_error_rate": integration_error_rate,
        "http_status_counts": http_status_counts,
        "overall_accuracy": overall_accuracy,
        "valid_accuracy": valid_accuracy,
        "macro_f1": macro_f1,
        "confusion_matrix": {"labels": labels, "matrix": cm},
        "per_intent": per_intent,
        "latency_ms": {
            "total": round(sum(latencies), 2),
            "avg": round(sum(latencies) / len(latencies), 2) if latencies else 0.0,
            "min": latencies[0] if latencies else 0.0,
            "max": latencies[-1] if latencies else 0.0,
            "p50": _percentile(latencies, 0.50),
            "p95": _percentile(latencies, 0.95),
        },
        "tokens": {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": input_tokens + output_tokens,
        },
        "incorrect_cases": incorrect_cases,
    }


def _write_confusion_matrix_png(summary: dict, png_path: Path) -> None:
    labels = summary["confusion_matrix"]["labels"]
    matrix = np.array(summary["confusion_matrix"]["matrix"], dtype=int)
    versions_label = ", ".join(summary["prompt_versions"]) if summary["prompt_versions"] else "N/A"

    fig, ax = plt.subplots(figsize=(7.5, 6))
    disp = ConfusionMatrixDisplay(confusion_matrix=matrix, display_labels=labels)
    disp.plot(ax=ax, cmap="Blues", colorbar=True, values_format="d")
    ax.set_title(
        f"Matriz de Confusão (Classificações Válidas)\n"
        f"Modelo: {summary['model']} | Prompt: {summary['prompt_name']} v{versions_label}"
    )
    ax.set_xlabel("Intenção Prevista")
    ax.set_ylabel("Intenção Esperada")
    plt.xticks(rotation=25, ha="right")
    plt.tight_layout()
    fig.savefig(png_path, dpi=150)
    plt.close(fig)


def write_reports(
    summary: dict,
    results: list[ExampleResult],
    reports_dir: Path,
) -> tuple[Path, Path, Path, Path]:
    reports_dir.mkdir(parents=True, exist_ok=True)
    json_path = reports_dir / "intent_accuracy.json"
    csv_path = reports_dir / "intent_accuracy.csv"
    md_path = reports_dir / "intent_accuracy.md"
    png_path = reports_dir / "intent_confusion_matrix.png"

    json_payload = {
        "summary": summary,
        "results": [asdict(r) for r in results],
    }
    json_path.write_text(json.dumps(json_payload, indent=2, ensure_ascii=False), encoding="utf-8")

    fieldnames = [
        "id",
        "expected_intent",
        "actual_intent",
        "score",
        "structural_error",
        "integration_error",
        "http_status",
        "latency_ms",
        "input_tokens",
        "output_tokens",
        "model",
        "prompt_version",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for result in results:
            writer.writerow(asdict(result))

    _write_confusion_matrix_png(summary, png_path)

    versions_label = ", ".join(summary["prompt_versions"]) if summary["prompt_versions"] else "N/A"
    http_codes_label = (
        ", ".join(f"HTTP {k}: {v}" for k, v in summary["http_status_counts"].items())
        if summary["http_status_counts"]
        else "Nenhum"
    )
    lines = [
        "# Relatório de Avaliação — Intent Router Baseline",
        "",
        f"- **Data da execução:** {summary['executed_at']}",
        f"- **Modelo:** `{summary['model']}`",
        f"- **Prompt:** `{summary['prompt_name']}` (versão: `{versions_label}`)",
        f"- **Meta experimental:** {summary['target_accuracy'] * 100:.1f}% "
        f"({'ATINGIDA' if summary['meets_target'] else 'ABAIXO DA META'})",
        "",
        "## Resumo Geral",
        "",
        f"- **Total de exemplos:** {summary['total_examples']}",
        f"- **Classificações válidas:** {summary['valid_classifications']}",
        f"- **Total de acertos:** {summary['correct_count']}",
        f"- **Total de erros:** {summary['error_count']}",
        f"  - Erros de classificação (válidos incorretos): {summary['misclassified_count']}",
        f"  - Falhas estruturais: {summary['structural_error_count']} "
        f"({summary['structural_error_rate'] * 100:.2f}%)",
        f"  - Falhas de integração: {summary['integration_error_count']} "
        f"({summary['integration_error_rate'] * 100:.2f}% — {http_codes_label})",
        f"- **Taxa de acerto sobre o total solicitado (Overall Accuracy):** {summary['overall_accuracy'] * 100:.2f}%",
        f"- **Accuracy das classificações válidas (Valid Accuracy):** {summary['valid_accuracy'] * 100:.2f}%",
        f"- **Macro F1-score (classificações válidas):** {summary['macro_f1']:.4f}",
        "",
        "## Métricas por Intenção (Classificações Válidas + Taxa Total)",
        "",
        "| Intenção | Total | Válidos | Acertos | Erros | Acc Total | Acc Válidas | Precision | Recall | F1-score |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for intent, stats in summary["per_intent"].items():
        lines.append(
            f"| `{intent}` | {stats['total']} | {stats['valid']} | {stats['correct']} | "
            f"{stats['errors']} | {stats['accuracy'] * 100:.2f}% | {stats['valid_accuracy'] * 100:.2f}% | "
            f"{stats['precision']:.4f} | {stats['recall']:.4f} | {stats['f1_score']:.4f} |"
        )

    lines.extend([
        "",
        "## Matriz de Confusão (Classificações Válidas)",
        "",
        f"Imagem gerada em `{png_path.name}`.",
        "",
        "| Esperado \\ Previsto | " + " | ".join(f"`{lbl}`" for lbl in summary["confusion_matrix"]["labels"]) + " |",
        "|---|" + "|".join("---:" for _ in summary["confusion_matrix"]["labels"]) + "|",
    ])
    for lbl, row in zip(summary["confusion_matrix"]["labels"], summary["confusion_matrix"]["matrix"]):
        lines.append(f"| `{lbl}` | " + " | ".join(str(val) for val in row) + " |")

    lines.extend([
        "",
        "## Latência e Consumo de Tokens",
        "",
        f"- **Latência média:** {summary['latency_ms']['avg']} ms "
        f"(mín: {summary['latency_ms']['min']} ms, P50: {summary['latency_ms']['p50']} ms, "
        f"P95: {summary['latency_ms']['p95']} ms, máx: {summary['latency_ms']['max']} ms, "
        f"total: {summary['latency_ms']['total']} ms)",
        f"- **Tokens de entrada:** {summary['tokens']['input_tokens']}",
        f"- **Tokens de saída:** {summary['tokens']['output_tokens']}",
        f"- **Total de tokens:** {summary['tokens']['total_tokens']}",
        "",
        "## Casos Incorretamente Classificados / Falhas",
        "",
    ])
    if not summary["incorrect_cases"]:
        lines.append("Nenhum erro registrado.")
    else:
        lines.extend([
            "| ID | Esperado | Obtido | Erro Estrutural | Erro Integração | HTTP | Latência (ms) |",
            "|---|---|---|---|---|---:|---:|",
        ])
        for case in summary["incorrect_cases"]:
            lines.append(
                f"| `{case['id']}` | `{case['expected_intent']}` | "
                f"`{case['actual_intent'] or 'N/A'}` | "
                f"{case['structural_error'] or '-'} | "
                f"{case['integration_error'] or '-'} | "
                f"{case['http_status'] if case['http_status'] is not None else '-'} | "
                f"{case['latency_ms']} |"
            )

    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return json_path, csv_path, md_path, png_path
