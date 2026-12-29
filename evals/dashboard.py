"""Dashboard local em Streamlit para visualização das avaliações do Intent Router."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

DEFAULT_REPORTS_DIR = Path("evals/reports")

REQUIRED_SUMMARY_KEYS = {
    "executed_at",
    "model",
    "prompt_versions",
    "total_examples",
    "valid_classifications",
    "correct_count",
    "error_count",
    "overall_accuracy",
    "valid_accuracy",
    "macro_f1",
    "confusion_matrix",
    "per_intent",
    "latency_ms",
    "tokens",
}


@dataclass
class LoadedRun:
    run_id: str
    path: Path
    summary: dict
    df: pd.DataFrame

    @property
    def label(self) -> str:
        executed_at = str(self.summary.get("executed_at", ""))[:19].replace("T", " ")
        model = self.summary.get("model", "unknown")
        versions = self.summary.get("prompt_versions") or []
        version_str = f"v{','.join(str(v) for v in versions)}" if versions else "v?"
        return f"{executed_at} UTC | {model} | {version_str} [{self.run_id}]"


def discover_runs(reports_dir: Path) -> tuple[list[LoadedRun], list[str]]:
    """Descobre e carrega execuções válidas em evals/reports/ em modo somente leitura."""
    if not reports_dir.exists() or not reports_dir.is_dir():
        return [], []

    candidate_dirs = [p for p in sorted(reports_dir.iterdir(), reverse=True) if p.is_dir()]
    if (reports_dir / "intent_accuracy.json").is_file():
        candidate_dirs.append(reports_dir)

    runs: list[LoadedRun] = []
    warnings: list[str] = []

    for run_dir in candidate_dirs:
        json_path = run_dir / "intent_accuracy.json"
        csv_path = run_dir / "intent_accuracy.csv"
        if not json_path.exists():
            continue

        try:
            payload = json.loads(json_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            warnings.append(f"Arquivo JSON inválido em `{run_dir.name}/intent_accuracy.json`: {type(exc).__name__}")
            continue

        summary = payload.get("summary") if isinstance(payload, dict) else None
        if not isinstance(summary, dict) or not REQUIRED_SUMMARY_KEYS.issubset(summary.keys()):
            warnings.append(f"Estrutura de resumo inválida em `{run_dir.name}/intent_accuracy.json`.")
            continue

        df: pd.DataFrame | None = None
        if csv_path.exists():
            try:
                df = pd.read_csv(csv_path, keep_default_na=False)
            except Exception as exc:
                warnings.append(f"Arquivo CSV inválido em `{run_dir.name}/intent_accuracy.csv`: {type(exc).__name__}")

        if df is None:
            results = payload.get("results")
            if isinstance(results, list):
                df = pd.DataFrame(results).fillna("")
            else:
                warnings.append(f"Resultados individuais ausentes em `{run_dir.name}`.")
                continue

        df = _normalize_dataframe(df)
        run_id = "root" if run_dir == reports_dir else run_dir.name
        runs.append(LoadedRun(run_id=run_id, path=run_dir, summary=summary, df=df))

    runs.sort(key=lambda r: str(r.summary.get("executed_at", "")), reverse=True)
    return runs, warnings


def _normalize_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    normalized = df.copy()
    for col in ("structural_error", "integration_error", "http_status", "actual_intent"):
        if col not in normalized.columns:
            normalized[col] = ""
        normalized[col] = normalized[col].replace({"None": "", "nan": ""}).fillna("")
    normalized["score"] = pd.to_numeric(normalized.get("score", 0), errors="coerce").fillna(0).astype(int)
    normalized["latency_ms"] = pd.to_numeric(normalized.get("latency_ms", 0), errors="coerce").fillna(0.0)
    normalized["input_tokens"] = pd.to_numeric(normalized.get("input_tokens", 0), errors="coerce").fillna(0).astype(int)
    normalized["output_tokens"] = pd.to_numeric(normalized.get("output_tokens", 0), errors="coerce").fillna(0).astype(int)

    def _failure_type(row) -> str:
        if str(row["structural_error"]).strip():
            return "Falha Estrutural"
        if str(row["integration_error"]).strip():
            return "Falha de Integração HTTP"
        if int(row["score"]) == 0:
            return "Erro de Classificação"
        return "Classificação Válida (Acerto)"

    normalized["resultado"] = normalized["score"].map(lambda s: "Acerto" if s == 1 else "Erro")
    normalized["tipo_falha"] = normalized.apply(_failure_type, axis=1)
    return normalized


def filter_cases(
    df: pd.DataFrame,
    *,
    intents: list[str] | None = None,
    result_filter: str = "Todos",
    failure_filter: str = "Todos",
) -> pd.DataFrame:
    filtered = df.copy()
    if intents:
        filtered = filtered[filtered["expected_intent"].isin(intents)]
    if result_filter != "Todos":
        filtered = filtered[filtered["resultado"] == result_filter]
    if failure_filter != "Todos":
        filtered = filtered[filtered["tipo_falha"] == failure_filter]
    return filtered


def build_comparison_table(baseline: LoadedRun, candidate: LoadedRun) -> pd.DataFrame:
    b = baseline.summary
    c = candidate.summary
    rows = [
        ("Overall Accuracy (%)", b["overall_accuracy"] * 100, c["overall_accuracy"] * 100, "pp"),
        ("Valid Accuracy (%)", b["valid_accuracy"] * 100, c["valid_accuracy"] * 100, "pp"),
        ("Macro F1-score", b["macro_f1"], c["macro_f1"], "abs"),
        ("Acertos", b["correct_count"], c["correct_count"], "int"),
        ("Erros Totais", b["error_count"], c["error_count"], "int"),
        ("Falhas Estruturais", b["structural_error_count"], c["structural_error_count"], "int"),
        ("Falhas de Integração HTTP", b["integration_error_count"], c["integration_error_count"], "int"),
        ("Latência Média (ms)", b["latency_ms"]["avg"], c["latency_ms"]["avg"], "ms"),
        ("Latência P50 (ms)", b["latency_ms"].get("p50", 0.0), c["latency_ms"].get("p50", 0.0), "ms"),
        ("Latência P95 (ms)", b["latency_ms"]["p95"], c["latency_ms"]["p95"], "ms"),
        ("Tokens Totais", b["tokens"]["total_tokens"], c["tokens"]["total_tokens"], "int"),
    ]
    data = []
    for metric, v1, v2, unit in rows:
        delta = v2 - v1
        data.append({
            "Indicador": metric,
            "Execução A": round(v1, 4) if unit == "abs" else round(v1, 2) if unit in ("pp", "ms") else int(v1),
            "Execução B": round(v2, 4) if unit == "abs" else round(v2, 2) if unit in ("pp", "ms") else int(v2),
            "Delta (B - A)": round(delta, 4) if unit == "abs" else round(delta, 2) if unit in ("pp", "ms") else int(delta),
        })
    return pd.DataFrame(data)


def _render_confusion_matrix(summary: dict) -> None:
    cm_data = summary["confusion_matrix"]
    labels = cm_data["labels"]
    matrix = cm_data["matrix"]
    fig = go.Figure(
        data=go.Heatmap(
            z=matrix,
            x=labels,
            y=labels,
            colorscale="Blues",
            text=matrix,
            texttemplate="%{text}",
            hovertemplate="Esperado: %{y}<br>Previsto: %{x}<br>Quantidade: %{z}<extra></extra>",
        )
    )
    fig.update_layout(
        title="Matriz de Confusão (Classificações Válidas)",
        xaxis_title="Intenção Prevista",
        yaxis_title="Intenção Esperada",
        yaxis={"autorange": "reversed"},
        height=430,
    )
    st.plotly_chart(fig, use_container_width=True)


def _render_per_intent_section(summary: dict) -> None:
    rows = []
    for intent_name, stats in summary["per_intent"].items():
        rows.append({
            "Intenção": intent_name,
            "Total": stats["total"],
            "Válidos": stats["valid"],
            "Acertos": stats["correct"],
            "Erros": stats["errors"],
            "Acc Total (%)": round(stats["accuracy"] * 100, 2),
            "Acc Válidas (%)": round(stats["valid_accuracy"] * 100, 2),
            "Precision": round(stats.get("precision", 0.0), 4),
            "Recall": round(stats.get("recall", 0.0), 4),
            "F1-score": round(stats.get("f1_score", 0.0), 4),
        })
    per_intent_df = pd.DataFrame(rows)

    col_left, col_right = st.columns([1.2, 1])
    with col_left:
        st.subheader("Métricas por Intenção")
        st.dataframe(per_intent_df, use_container_width=True, hide_index=True)

        melted = per_intent_df.melt(
            id_vars=["Intenção"],
            value_vars=["Precision", "Recall", "F1-score"],
            var_name="Métrica",
            value_name="Valor",
        )
        fig_bar = px.bar(
            melted,
            x="Intenção",
            y="Valor",
            color="Métrica",
            barmode="group",
            range_y=[0, 1.05],
            title="Precision, Recall e F1-score por Intenção",
        )
        st.plotly_chart(fig_bar, use_container_width=True)

    with col_right:
        st.subheader("Matriz de Confusão")
        _render_confusion_matrix(summary)


def _render_single_run(run: LoadedRun) -> None:
    s = run.summary
    versions = ", ".join(str(v) for v in (s.get("prompt_versions") or [])) or "N/A"
    st.caption(
        f"Execução: `{run.run_id}` | Data: `{s['executed_at']}` | "
        f"Modelo: `{s['model']}` | Prompt: `{s.get('prompt_name', 'peticionamento/router')}` v`{versions}`"
    )

    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric("Overall Accuracy", f"{s['overall_accuracy'] * 100:.2f}%")
    c2.metric("Valid Accuracy", f"{s['valid_accuracy'] * 100:.2f}%")
    c3.metric("Macro F1-score", f"{s['macro_f1']:.4f}")
    c4.metric("Acertos / Erros", f"{s['correct_count']} / {s['error_count']}")
    c5.metric("Falhas Estruturais", f"{s['structural_error_count']}")
    c6.metric("Falhas HTTP", f"{s['integration_error_count']}")

    l1, l2, l3, l4 = st.columns(4)
    l1.metric("Latência Média", f"{s['latency_ms']['avg']:.2f} ms")
    l2.metric("Latência P50", f"{s['latency_ms'].get('p50', 0.0):.2f} ms")
    l3.metric("Latência P95", f"{s['latency_ms']['p95']:.2f} ms")
    l4.metric(
        "Tokens (In / Out / Total)",
        f"{s['tokens']['input_tokens']} / {s['tokens']['output_tokens']} / {s['tokens']['total_tokens']}",
    )

    http_counts = s.get("http_status_counts") or {}
    if http_counts:
        http_summary = ", ".join(f"HTTP {code}: {qty}" for code, qty in http_counts.items())
        st.info(f"Distribuição de falhas de integração HTTP: {http_summary}")

    st.divider()
    _render_per_intent_section(s)
    st.divider()

    st.subheader("Resultados Individuais e Filtros")
    all_intents = sorted(run.df["expected_intent"].unique().tolist())
    f1, f2, f3 = st.columns(3)
    with f1:
        selected_intents = st.multiselect("Filtrar por Intenção", options=all_intents, default=all_intents)
    with f2:
        selected_result = st.selectbox("Filtrar por Resultado", options=["Todos", "Acerto", "Erro"])
    with f3:
        selected_failure = st.selectbox(
            "Filtrar por Tipo de Falha",
            options=[
                "Todos",
                "Classificação Válida (Acerto)",
                "Erro de Classificação",
                "Falha Estrutural",
                "Falha de Integração HTTP",
            ],
        )

    filtered_df = filter_cases(
        run.df,
        intents=selected_intents,
        result_filter=selected_result,
        failure_filter=selected_failure,
    )
    st.caption(f"Exibindo {len(filtered_df)} de {len(run.df)} exemplos.")
    display_cols = [
        "id",
        "expected_intent",
        "actual_intent",
        "resultado",
        "tipo_falha",
        "structural_error",
        "integration_error",
        "http_status",
        "latency_ms",
        "input_tokens",
        "output_tokens",
        "prompt_version",
    ]
    available_cols = [c for c in display_cols if c in filtered_df.columns]
    st.dataframe(filtered_df[available_cols], use_container_width=True, hide_index=True)


def _render_comparison(runs: list[LoadedRun]) -> None:
    st.subheader("Comparação entre Duas Execuções")
    if len(runs) < 2:
        st.info("São necessárias pelo menos duas execuções válidas em `evals/reports/` para comparar.")
        return

    labels = [r.label for r in runs]
    col_a, col_b = st.columns(2)
    with col_a:
        idx_a = st.selectbox("Execução A (Baseline)", options=range(len(runs)), format_func=lambda i: labels[i], index=min(1, len(runs) - 1))
    with col_b:
        idx_b = st.selectbox("Execução B (Candidata)", options=range(len(runs)), format_func=lambda i: labels[i], index=0)

    run_a, run_b = runs[idx_a], runs[idx_b]
    comp_df = build_comparison_table(run_a, run_b)
    st.dataframe(comp_df, use_container_width=True, hide_index=True)

    intent_rows = []
    for intent_name, stats_a in run_a.summary["per_intent"].items():
        stats_b = run_b.summary["per_intent"].get(intent_name, {})
        f1_a = stats_a.get("f1_score", 0.0)
        f1_b = stats_b.get("f1_score", 0.0)
        acc_a = stats_a.get("valid_accuracy", 0.0) * 100
        acc_b = stats_b.get("valid_accuracy", 0.0) * 100
        intent_rows.append({
            "Intenção": intent_name,
            "Valid Acc A (%)": round(acc_a, 2),
            "Valid Acc B (%)": round(acc_b, 2),
            "Delta Acc (pp)": round(acc_b - acc_a, 2),
            "F1 A": round(f1_a, 4),
            "F1 B": round(f1_b, 4),
            "Delta F1": round(f1_b - f1_a, 4),
        })
    st.subheader("Comparação por Intenção (Regressões e Melhorias)")
    st.dataframe(pd.DataFrame(intent_rows), use_container_width=True, hide_index=True)


def main() -> None:
    st.set_page_config(page_title="Intent Router — Evaluation Dashboard", layout="wide")
    st.title("Atena Petition AI Service — Intent Router Evaluation Dashboard")

    with st.sidebar:
        st.header("Fonte dos Relatórios")
        st.caption(f"Diretório monitorado: `{DEFAULT_REPORTS_DIR}` (somente leitura)")
        if st.button("Atualizar relatórios", use_container_width=True):
            st.rerun()

    runs, warnings = discover_runs(DEFAULT_REPORTS_DIR)
    for warning in warnings:
        st.warning(warning)

    if not runs:
        st.info(
            "Nenhum relatório válido encontrado em `evals/reports/`. "
            "Execute `python -m evals.run_intent_accuracy` para gerar uma avaliação."
        )
        return

    tab_single, tab_compare = st.tabs(["Análise Individual", "Comparação entre Execuções"])
    with tab_single:
        selected_idx = st.selectbox(
            "Selecione a execução",
            options=range(len(runs)),
            format_func=lambda i: runs[i].label,
            index=0,
        )
        _render_single_run(runs[selected_idx])

    with tab_compare:
        _render_comparison(runs)


if __name__ == "__main__":
    main()
