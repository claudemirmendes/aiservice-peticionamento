"""Testes unitários da pipeline de avaliação de Accuracy do Intent Router."""

import asyncio
import csv
import json
from pathlib import Path

import httpx

import app.prompts.manager as prompts_module
from app.llm.gemini import GeminiTextGenerator
from app.modules.petition.intents import Intent
from app.modules.petition.workflow import PetitionWorkflow
from app.observability.langfuse import LangfuseTelemetry
from app.prompts.manager import LangfusePromptProvider
from evals.dashboard import build_comparison_table, discover_runs, filter_cases
from evals.evaluators.intent_accuracy import (
    DatasetExample,
    EvalTelemetryProxy,
    compute_summary,
    evaluate_example,
    load_dataset,
    select_balanced_sample,
    write_reports,
)


class FakeResponse:
    def __init__(self, text, status_code=200):
        self.text = text
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            req = httpx.Request("POST", "https://generativelanguage.googleapis.com/v1beta/models/test:generateContent")
            resp = httpx.Response(self.status_code, request=req)
            raise httpx.HTTPStatusError("err", request=req, response=resp)

    def json(self):
        return {
            "candidates": [{"content": {"parts": [{"text": self.text}]}}],
            "usageMetadata": {"promptTokenCount": 25, "candidatesTokenCount": 5},
        }


class FakeHTTP:
    def __init__(self, responses, calls):
        self.responses = responses
        self.calls = calls

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        pass

    async def post(self, url, headers, json):
        self.calls.append({"url": url, "headers": headers, "body": json})
        return self.responses.pop(0)


class FakeObservation:
    def __init__(self, options):
        self.options = options
        self.updates = []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def update(self, **kwargs):
        self.updates.append(kwargs)


class FakePrompt:
    def __init__(self, name, version=7):
        self.name = name
        self.prompt = f"remote::{name}"
        self.version = version


class FakeLangfuse:
    def __init__(self):
        self.observations = []
        self.scores = []

    def start_as_current_observation(self, **kwargs):
        item = FakeObservation(kwargs)
        self.observations.append(item)
        return item

    def get_prompt(self, name, **kwargs):
        return FakePrompt(name, version=7)

    def score_current_trace(self, **kwargs):
        self.scores.append(kwargs)


def _setup_eval(monkeypatch, responses):
    for key, value in {
        "LANGFUSE_PUBLIC_KEY": "public",
        "LANGFUSE_SECRET_KEY": "private",
        "LANGFUSE_PROMPTS_ENABLED": "true",
        "LANGFUSE_PROMPT_LABEL": "latest",
    }.items():
        monkeypatch.setenv(key, value)

    async def lookup(func, *args):
        return func(*args)

    calls = []
    langfuse = FakeLangfuse()
    monkeypatch.setattr(prompts_module, "run_in_threadpool", lookup)
    monkeypatch.setattr(httpx, "AsyncClient", lambda **_: FakeHTTP(responses, calls))
    telemetry_proxy = EvalTelemetryProxy(LangfuseTelemetry(langfuse))
    workflow = PetitionWorkflow(
        LangfusePromptProvider(langfuse),
        GeminiTextGenerator(),
        telemetry_proxy,
    )
    return workflow, telemetry_proxy, langfuse, calls


def test_dataset_has_100_balanced_examples():
    examples = load_dataset(Path("evals/datasets/intent_classification.json"))
    assert len(examples) == 100
    assert len({e.id for e in examples}) == 100
    for intent in Intent:
        assert sum(1 for e in examples if e.expected_intent == intent) == 20
    sample = select_balanced_sample(examples, 2)
    assert len(sample) == 10
    for intent in Intent:
        assert sum(1 for e in sample if e.expected_intent == intent) == 2


def test_evaluator_scores_only_classify_and_preserves_privacy(monkeypatch):
    responses = [
        FakeResponse('{"intent":"revise"}'),
        FakeResponse('{"intent":"explain"}'),
    ]
    workflow, telemetry_proxy, langfuse, calls = _setup_eval(monkeypatch, responses)

    ex_ok = DatasetExample(
        id="R01",
        question="SENSITIVE_QUESTION_TEXT",
        history=[{"role": "user", "content": "SENSITIVE_HISTORY_TEXT"}],
        expected_intent=Intent.REVISE,
    )
    ex_err = DatasetExample(
        id="D01",
        question="ANOTHER_SENSITIVE_TEXT",
        history=[],
        expected_intent=Intent.DRAFT,
    )

    r1 = asyncio.run(evaluate_example(
        workflow, telemetry_proxy, ex_ok, model="gemini-3.5-flash-lite", api_key="SECRET_KEY", langfuse_client=langfuse,
    ))
    r2 = asyncio.run(evaluate_example(
        workflow, telemetry_proxy, ex_err, model="gemini-3.5-flash-lite", api_key="SECRET_KEY", langfuse_client=langfuse,
    ))

    assert len(calls) == 2  # Exclusivamente 1 chamada de classificação por exemplo
    assert r1.score == 1
    assert r1.actual_intent == "revise"
    assert r1.prompt_version == 7
    assert r1.input_tokens == 25
    assert r1.output_tokens == 5

    assert r2.score == 0
    assert r2.actual_intent == "explain"

    assert len(langfuse.scores) == 2
    assert langfuse.scores[0]["name"] == "intent_accuracy"
    assert langfuse.scores[0]["value"] == 1
    assert langfuse.scores[1]["value"] == 0

    trace_dump = repr((langfuse.observations, langfuse.scores))
    for secret in ("SENSITIVE_QUESTION_TEXT", "SENSITIVE_HISTORY_TEXT", "ANOTHER_SENSITIVE_TEXT", "SECRET_KEY"):
        assert secret not in trace_dump


def test_structural_fallback_to_clarify_is_not_counted_as_correct(monkeypatch):
    responses = [FakeResponse("not-valid-json")]
    workflow, telemetry_proxy, langfuse, _ = _setup_eval(monkeypatch, responses)

    ex_clarify = DatasetExample(
        id="C01",
        question="Corrija meu texto.",
        history=[],
        expected_intent=Intent.CLARIFY,
    )
    result = asyncio.run(evaluate_example(
        workflow, telemetry_proxy, ex_clarify, model="gemini-3.5-flash-lite", api_key="fake", langfuse_client=langfuse,
    ))

    assert result.structural_error == "ValidationError"
    assert result.actual_intent is None
    assert result.score == 0


def test_integration_error_is_recorded_separately(monkeypatch):
    monkeypatch.setattr("app.llm.gemini.RETRY_BACKOFF_SECONDS", (0, 0, 0))
    responses = [FakeResponse("", status_code=503)] * 4
    workflow, telemetry_proxy, langfuse, _ = _setup_eval(monkeypatch, responses)

    ex = DatasetExample(id="E01", question="Explique.", history=[], expected_intent=Intent.EXPLAIN)
    result = asyncio.run(evaluate_example(
        workflow, telemetry_proxy, ex, model="gemini-3.5-flash-lite", api_key="fake", langfuse_client=langfuse,
    ))

    assert result.integration_error == "GeminiUnavailable"
    assert result.http_status == 503
    assert result.structural_error is None
    assert result.score == 0


def test_summary_and_reports_generation(monkeypatch, tmp_path):
    monkeypatch.setattr("app.llm.gemini.RETRY_BACKOFF_SECONDS", (0, 0, 0))
    responses = [
        FakeResponse('{"intent":"revise"}'),
        FakeResponse("not-json"),
        FakeResponse("", status_code=503),
        FakeResponse("", status_code=503),
        FakeResponse("", status_code=503),
        FakeResponse("", status_code=503),
    ]
    workflow, telemetry_proxy, langfuse, _ = _setup_eval(monkeypatch, responses)

    examples = [
        DatasetExample(id="R01", question="Corrija: a.", history=[], expected_intent=Intent.REVISE),
        DatasetExample(id="C01", question="Melhore.", history=[], expected_intent=Intent.CLARIFY),
        DatasetExample(id="D01", question="Redija.", history=[], expected_intent=Intent.DRAFT),
    ]
    results = [
        asyncio.run(evaluate_example(
            workflow, telemetry_proxy, ex, model="gemini-3.5-flash-lite", api_key="fake", langfuse_client=langfuse,
        ))
        for ex in examples
    ]

    summary = compute_summary(results, model="gemini-3.5-flash-lite", executed_at="2026-12-22T18:00:00Z")
    assert summary["total_examples"] == 3
    assert summary["valid_classifications"] == 1
    assert summary["correct_count"] == 1
    assert summary["error_count"] == 2
    assert summary["structural_error_count"] == 1
    assert summary["structural_error_rate"] == round(1 / 3, 4)
    assert summary["integration_error_count"] == 1
    assert summary["integration_error_rate"] == round(1 / 3, 4)
    assert summary["http_status_counts"] == {"503": 1}
    assert summary["overall_accuracy"] == round(1 / 3, 4)
    assert summary["valid_accuracy"] == 1.0
    assert summary["macro_f1"] == 0.2  # 1.0 para 'revise', 0.0 para as outras 4 intenções
    assert summary["per_intent"]["revise"]["precision"] == 1.0
    assert summary["per_intent"]["revise"]["recall"] == 1.0
    assert summary["per_intent"]["revise"]["f1_score"] == 1.0
    assert "p50" in summary["latency_ms"] and "p95" in summary["latency_ms"]
    assert summary["meets_target"] is False
    assert summary["tokens"]["total_tokens"] == 60

    json_path, csv_path, md_path, png_path = write_reports(summary, results, tmp_path)
    assert json_path.exists()
    assert csv_path.exists()
    assert md_path.exists()
    assert png_path.exists()
    assert png_path.stat().st_size > 0

    parsed_json = json.loads(json_path.read_text(encoding="utf-8"))
    assert parsed_json["summary"]["total_examples"] == 3
    with csv_path.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 3
    assert rows[2]["http_status"] == "503"
    md_text = md_path.read_text(encoding="utf-8")
    assert "Overall Accuracy" in md_text
    assert "Valid Accuracy" in md_text
    assert "Macro F1-score" in md_text


def test_dashboard_discovery_handles_empty_invalid_and_comparison(tmp_path):
    empty_runs, empty_warnings = discover_runs(tmp_path / "missing")
    assert empty_runs == []
    assert empty_warnings == []

    bad_dir = tmp_path / "bad_run"
    bad_dir.mkdir()
    (bad_dir / "intent_accuracy.json").write_text("{invalid-json", encoding="utf-8")

    run_a_dir = tmp_path / "run_v1"
    run_b_dir = tmp_path / "run_v2"
    for idx, (run_dir, acc, f1, exec_at, ver) in enumerate([
        (run_a_dir, 0.8, 0.8, "2026-12-22T10:00:00Z", "1"),
        (run_b_dir, 0.9, 0.9, "2026-12-22T11:00:00Z", "2"),
    ]):
        run_dir.mkdir()
        summary = {
            "executed_at": exec_at,
            "model": "gemini-3.5-flash-lite",
            "prompt_versions": [ver],
            "total_examples": 2,
            "valid_classifications": 2,
            "correct_count": 2 if idx == 1 else 1,
            "error_count": 0 if idx == 1 else 1,
            "structural_error_count": 0,
            "integration_error_count": 0,
            "overall_accuracy": acc,
            "valid_accuracy": acc,
            "macro_f1": f1,
            "confusion_matrix": {"labels": ["revise"], "matrix": [[1]]},
            "per_intent": {"revise": {"total": 2, "valid": 2, "correct": 1, "errors": 1, "accuracy": acc, "valid_accuracy": acc, "precision": 1.0, "recall": 1.0, "f1_score": f1}},
            "latency_ms": {"avg": 100.0, "p50": 90.0, "p95": 150.0},
            "tokens": {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15},
        }
        results = [
            {"id": "R01", "expected_intent": "revise", "actual_intent": "revise", "score": 1, "structural_error": "", "integration_error": "", "http_status": "", "latency_ms": 90.0, "input_tokens": 5, "output_tokens": 2, "model": "gemini-3.5-flash-lite", "prompt_version": ver},
            {"id": "D01", "expected_intent": "draft", "actual_intent": "revise" if idx == 0 else "draft", "score": 0 if idx == 0 else 1, "structural_error": "", "integration_error": "", "http_status": "", "latency_ms": 110.0, "input_tokens": 5, "output_tokens": 3, "model": "gemini-3.5-flash-lite", "prompt_version": ver},
        ]
        (run_dir / "intent_accuracy.json").write_text(json.dumps({"summary": summary, "results": results}), encoding="utf-8")

    runs, warnings = discover_runs(tmp_path)
    assert len(runs) == 2
    assert len(warnings) == 1
    assert "bad_run" in warnings[0]
    assert runs[0].run_id == "run_v2"
    assert runs[1].run_id == "run_v1"

    filtered = filter_cases(runs[1].df, intents=["draft"], result_filter="Erro", failure_filter="Erro de Classificação")
    assert len(filtered) == 1
    assert filtered.iloc[0]["id"] == "D01"

    comp = build_comparison_table(runs[1], runs[0])
    overall_row = comp[comp["Indicador"] == "Overall Accuracy (%)"].iloc[0]
    assert overall_row["Delta (B - A)"] == 10.0
