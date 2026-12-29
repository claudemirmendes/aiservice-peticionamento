"""Runner de avaliação de Accuracy do Intent Router."""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from langfuse import get_client

from app.core.config import gemini_settings, langfuse_configured
from app.llm.gemini import GeminiTextGenerator
from app.modules.petition.workflow import PetitionWorkflow
from app.observability.langfuse import LangfuseTelemetry
from app.prompts.manager import LangfusePromptProvider
from evals.evaluators.intent_accuracy import (
    EvalTelemetryProxy,
    compute_summary,
    evaluate_example,
    load_dataset,
    select_balanced_sample,
    write_reports,
)

DEFAULT_DATASET = Path("evals/datasets/intent_classification.json")
DEFAULT_REPORTS_DIR = Path("evals/reports")


async def run_evaluation(
    *,
    dataset_path: Path,
    reports_dir: Path,
    sample_per_intent: int | None,
    delay_ms: int,
) -> int:
    model, api_key = gemini_settings()
    if not api_key:
        print("Erro: GEMINI_API_KEY não configurada.", file=sys.stderr)
        return 1
    if not langfuse_configured():
        print("Erro: LANGFUSE_PUBLIC_KEY e LANGFUSE_SECRET_KEY são obrigatórias.", file=sys.stderr)
        return 1
    if os.getenv("LANGFUSE_PROMPTS_ENABLED", "false").strip().lower() not in {"1", "true", "yes", "on"}:
        print("Erro: LANGFUSE_PROMPTS_ENABLED deve estar habilitado (true).", file=sys.stderr)
        return 1

    examples = load_dataset(dataset_path)
    if sample_per_intent is not None:
        examples = select_balanced_sample(examples, sample_per_intent)

    client = get_client()
    telemetry_proxy = EvalTelemetryProxy(LangfuseTelemetry(client))
    workflow = PetitionWorkflow(
        LangfusePromptProvider(client),
        GeminiTextGenerator(),
        telemetry_proxy,
    )

    results = []
    try:
        for index, example in enumerate(examples):
            result = await evaluate_example(
                workflow,
                telemetry_proxy,
                example,
                model=model,
                api_key=api_key,
                langfuse_client=client,
            )
            results.append(result)
            status = "OK" if result.score == 1 else "FAIL"
            http_info = f" http={result.http_status}" if result.http_status is not None else ""
            print(
                f"[{index + 1}/{len(examples)}] {result.id}: "
                f"expected={result.expected_intent} actual={result.actual_intent} "
                f"status={status}{http_info} latency={result.latency_ms}ms",
                flush=True,
            )
            if delay_ms > 0 and index + 1 < len(examples):
                await asyncio.sleep(delay_ms / 1000)
    finally:
        client.flush()

    summary = compute_summary(results, model=model)
    versions_tag = "-".join(summary["prompt_versions"]) if summary["prompt_versions"] else "unknown"
    timestamp_tag = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    safe_model = model.replace("/", "_")
    run_id = f"{timestamp_tag}_{safe_model}_v{versions_tag}_{uuid.uuid4().hex[:6]}"
    run_reports_dir = reports_dir / run_id
    json_path, csv_path, md_path, png_path = write_reports(summary, results, run_reports_dir)
    print(
        f"\nExecução [{run_id}]: {summary['correct_count']}/{summary['total_examples']} acertos | "
        f"Overall Accuracy={summary['overall_accuracy'] * 100:.2f}% | "
        f"Valid Accuracy={summary['valid_accuracy'] * 100:.2f}% | "
        f"Macro F1={summary['macro_f1']:.4f} | "
        f"Estruturais={summary['structural_error_count']} ({summary['structural_error_rate'] * 100:.2f}%) | "
        f"Integração={summary['integration_error_count']} ({summary['integration_error_rate'] * 100:.2f}%) | "
        f"P50={summary['latency_ms']['p50']}ms P95={summary['latency_ms']['p95']}ms"
    )
    print(f"Relatórios gerados em: {json_path}, {csv_path}, {md_path}, {png_path}")
    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Avalia a Accuracy do Intent Router.")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--reports-dir", type=Path, default=DEFAULT_REPORTS_DIR)
    parser.add_argument(
        "--sample-per-intent",
        type=int,
        default=None,
        help="Executa N exemplos por intenção (ex.: 2 para 10 exemplos).",
    )
    parser.add_argument(
        "--delay-ms",
        type=int,
        default=250,
        help="Intervalo em ms entre chamadas ao Gemini para respeitar rate limits.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    return asyncio.run(
        run_evaluation(
            dataset_path=args.dataset,
            reports_dir=args.reports_dir,
            sample_per_intent=args.sample_per_intent,
            delay_ms=args.delay_ms,
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
