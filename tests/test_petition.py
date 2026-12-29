"""Contrato HTTP, fluxo, integrações, structured output e privacidade."""

import asyncio
import json

import httpx
import pytest
from pydantic import ValidationError

from app.llm.gemini import GeminiTextGenerator, request_body
from app.main import app
from app.modules.petition.intents import Intent
from app.modules.petition.schemas import IntentResponse, RevisionResponse
from app.modules.petition.service import PetitionService
from app.modules.petition.workflow import PetitionWorkflow
from app.observability.langfuse import LangfuseTelemetry
from app.prompts.manager import LangfusePromptProvider
import app.prompts.manager as prompts_module

REAL_ASYNC_CLIENT = httpx.AsyncClient


class FakeResponse:
    def __init__(self, text):
        self.text = text

    def raise_for_status(self):
        pass

    def json(self):
        return {"candidates": [{"content": {"parts": [{"text": self.text}]}}],
                "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 4}}


class FakeHTTP:
    def __init__(self, responses, calls):
        self.responses, self.calls = responses, calls

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        pass

    async def post(self, url, headers, json):
        self.calls.append({"url": url, "headers": headers, "body": json})
        return self.responses.pop(0)


class FakeObservation:
    def __init__(self, options):
        self.options, self.updates = options, []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def update(self, **kwargs):
        self.updates.append(kwargs)


class FakePrompt:
    def __init__(self, name):
        self.name, self.prompt, self.version = name, f"remote::{name}", 1


class FakeLangfuse:
    def __init__(self):
        self.observations, self.prompt_requests = [], []
        self.failure = None

    def start_as_current_observation(self, **kwargs):
        item = FakeObservation(kwargs)
        self.observations.append(item)
        return item

    def get_prompt(self, name, **kwargs):
        self.prompt_requests.append({"name": name, **kwargs})
        if name == self.failure:
            raise RuntimeError("PRIVATE_EXCEPTION_TEXT")
        return FakePrompt(name)


@pytest.fixture
def harness(monkeypatch):
    for key, value in {"AISERVICE_TOKEN": "secret", "GEMINI_API_KEY": "fake-key",
                       "LANGFUSE_PUBLIC_KEY": "public", "LANGFUSE_SECRET_KEY": "private",
                       "LANGFUSE_PROMPTS_ENABLED": "true", "LANGFUSE_PROMPT_LABEL": "latest"}.items():
        monkeypatch.setenv(key, value)
    langfuse, calls, responses = FakeLangfuse(), [], []
    async def lookup(func, *args):
        return func(*args)
    monkeypatch.setattr(prompts_module, "run_in_threadpool", lookup)
    monkeypatch.setattr(httpx, "AsyncClient", lambda **_: FakeHTTP(responses, calls))
    telemetry = LangfuseTelemetry(langfuse)
    workflow = PetitionWorkflow(LangfusePromptProvider(langfuse), GeminiTextGenerator(), telemetry)
    app.state.petition_service = PetitionService(workflow, telemetry)
    def install(*texts):
        responses.extend(FakeResponse(t) for t in texts)
    return install, calls, langfuse


def post(question="QUESTION_PRIVATE_MARKER", history=None, token="secret", **metadata):
    async def send():
        async with REAL_ASYNC_CLIENT(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            return await client.post("/v1/petitions/revise", headers={"x-aiservice-token": token},
                                     json={"question": question, "history": history or [], **metadata})
    return asyncio.run(send())


def test_authentication_and_validation(harness):
    assert post(token="wrong").status_code == 401
    assert post(question=" ").status_code == 422
    assert post(history=[{"role": "unknown", "content": "x"}]).status_code == 422
    assert post(question="x" * 12001).status_code == 422
    assert post(history=[{"role": "user", "content": "x"}] * 7).status_code == 422


def test_petition_identifiers_are_accepted_without_being_sent_to_gemini(harness):
    install, calls, _ = harness
    install('{"intent":"clarify"}')
    response = post(objeto_tramitacao_id=123, intimacao_id=456, usuario_id=789)
    assert response.status_code == 200
    assert len(calls) == 1
    assert all(str(identifier) not in repr(calls[0]["body"]) for identifier in (123, 456, 789))


@pytest.mark.parametrize("intent", ["revise", "draft", "explain", "out_of_scope"])
def test_generation_contract_trace_and_privacy(harness, intent):
    install, calls, langfuse = harness
    install(json.dumps({"intent": intent}), "ANSWER_PRIVATE_MARKER")
    response = post(history=[{"role": "user", "content": "HISTORY_PRIVATE_MARKER"}])
    assert response.status_code == 200
    assert response.json() == {
        "answer": "ANSWER_PRIVATE_MARKER",
        "intent": intent,
    }
    assert len(calls) == 2
    assert [p["name"] for p in langfuse.prompt_requests] == ["peticionamento/router", f"peticionamento/{intent}"]
    assert all(
        p["label"] == "latest"
        and p["type"] == "text"
        and p["max_retries"] == 2
        and p["fetch_timeout_seconds"] == 5
        for p in langfuse.prompt_requests
    )
    assert [o.options["name"] for o in langfuse.observations] == ["peticionamento.revisar_peticao", "classify-intent", "generate-response"]
    assert langfuse.observations[2].options["prompt"].version == 1
    assert langfuse.observations[2].updates[-1]["usage_details"] == {"input_tokens": 10, "output_tokens": 4}
    assert calls[0]["body"]["generationConfig"]["responseMimeType"] == "application/json"
    assert calls[0]["body"]["generationConfig"]["responseJsonSchema"] == IntentResponse.model_json_schema()
    assert "responseMimeType" not in calls[1]["body"]["generationConfig"]
    assert "responseJsonSchema" not in calls[1]["body"]["generationConfig"]
    if intent == "out_of_scope":
        assert len(calls[1]["body"]["contents"]) == 1
    else:
        assert len(calls[1]["body"]["contents"]) == 2
    trace = repr([(o.options, o.updates) for o in langfuse.observations])
    for secret in ("QUESTION_PRIVATE_MARKER", "HISTORY_PRIVATE_MARKER", "ANSWER_PRIVATE_MARKER", "fake-key"):
        assert secret not in trace


def test_clarify_valid_intent_one_model_call(harness):
    install, calls, langfuse = harness
    install('{"intent":"clarify"}')
    response = post()
    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "clarify"
    assert body["answer"].strip()
    assert len(calls) == 1
    assert len(langfuse.prompt_requests) == 1
    assert langfuse.observations[0].updates[-1]["metadata"] == {"intent": "clarify"}


@pytest.mark.parametrize("router_output", [
    '{"intent":"unknown"}',
    'not-json',
    '{}',
    '{"intent":"revise","extra":"forbidden"}',
    '{"intent":123}',
    '{"intent":["revise"]}',
])
def test_structured_output_validation_failures_fallback_to_clarify(harness, router_output):
    install, calls, langfuse = harness
    install(router_output)
    response = post()
    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "clarify"
    assert len(calls) == 1
    assert len(langfuse.prompt_requests) == 1
    root_metadata = langfuse.observations[0].updates[-1]["metadata"]
    assert root_metadata == {
        "intent": "clarify",
        "validation_failed": True,
        "validation_error": "ValidationError",
    }
    trace = repr([(o.options, o.updates) for o in langfuse.observations])
    assert router_output not in trace


@pytest.mark.parametrize("intent", list(Intent))
def test_intent_response_accepts_all_valid_intents(intent):
    parsed = IntentResponse.model_validate_json(json.dumps({"intent": intent.value}))
    assert parsed.intent is intent


@pytest.mark.parametrize("payload", [
    '{"intent":"invalid"}',
    'not-json',
    '{}',
    '{"intent":"revise","extra":1}',
    '{"intent":99}',
])
def test_intent_response_rejects_invalid_payloads(payload):
    with pytest.raises(ValidationError):
        IntentResponse.model_validate_json(payload)


@pytest.mark.parametrize("empty_answer", ["", "   ", "\n\t"])
def test_revision_response_rejects_empty_answer(empty_answer):
    with pytest.raises(ValidationError):
        RevisionResponse(answer=empty_answer, intent=Intent.REVISE)


def test_gemini_request_body_plain_text_and_schema():
    contents = [{"role": "user", "parts": [{"text": "Fatos fictícios"}]}]
    plain = request_body("system", contents, router=False)
    assert plain["generationConfig"] == {"temperature": 0.2}
    assert "responseMimeType" not in plain["generationConfig"]
    assert "responseJsonSchema" not in plain["generationConfig"]

    schema = IntentResponse.model_json_schema()
    structured = request_body("system", contents, router=True, response_schema=schema)
    assert structured["generationConfig"] == {
        "temperature": 0,
        "responseMimeType": "application/json",
        "responseJsonSchema": schema,
    }


def test_prompt_failure_is_private(harness, caplog):
    install, calls, langfuse = harness
    langfuse.failure = "peticionamento/router"
    with caplog.at_level("WARNING", logger="uvicorn.error"):
        response = post()
    assert response.status_code == 503
    assert calls == []
    assert "PRIVATE_EXCEPTION_TEXT" not in caplog.text


@pytest.mark.parametrize("responses", [("",), ('{"intent":"revise"}', "")])
def test_gemini_failure_is_private(harness, responses):
    install, calls, langfuse = harness
    install(*responses)
    response = post()
    assert response.status_code == 503
    assert response.json() == {"detail": "O Gemini não respondeu corretamente. Tente novamente."}
    assert langfuse.observations[-1].updates[-1]["level"] == "ERROR"


def test_compiled_graph_has_five_conditional_destinations(harness):
    workflow = app.state.petition_service.workflow
    topology = workflow.graph.get_graph()
    edges = {(edge.source, edge.target) for edge in topology.edges}
    assert ("__start__", "classify") in edges
    for intent in ("revise", "draft", "explain", "clarify", "out_of_scope"):
        assert ("classify", intent) in edges
        assert (intent, "__end__") in edges


def test_concurrent_requests_keep_state_and_credentials_isolated():
    class Prompts:
        async def get(self, name):
            return FakePrompt(name)

    class Model:
        async def generate(self, model, api_key, prompt_text, contents, router, observation=None, response_schema=None):
            await asyncio.sleep(0)
            question = contents[-1]["parts"][0]["text"]
            if router:
                assert response_schema == IntentResponse.model_json_schema()
                return json.dumps({"intent": "draft" if question == "first" else "explain"})
            assert response_schema is None
            return f"{question}:{api_key}"

    telemetry = LangfuseTelemetry(None)
    workflow = PetitionWorkflow(Prompts(), Model(), telemetry)
    service = PetitionService(workflow, telemetry)
    compiled = workflow.graph

    async def run(question, credential):
        return await service.handle("fake-model", credential, [
            {"role": "user", "parts": [{"text": question}]},
        ])

    first, second = asyncio.run(_concurrent_pair(run))
    assert first.model_dump() == {"answer": "first:key-one", "intent": Intent.DRAFT}
    assert second.model_dump() == {"answer": "second:key-two", "intent": Intent.EXPLAIN}
    assert workflow.graph is compiled


async def _concurrent_pair(run):
    return await asyncio.gather(run("first", "key-one"), run("second", "key-two"))


def test_gemini_retry_succeeds_after_transient_errors_and_uses_five_minute_timeout(monkeypatch):
    from app.llm.gemini import GEMINI_TIMEOUT_SECONDS, gemini_call
    import app.llm.gemini as gemini_module

    assert GEMINI_TIMEOUT_SECONDS == 300.0
    monkeypatch.setattr(gemini_module, "RETRY_BACKOFF_SECONDS", (0, 0, 0))

    timeouts_seen = []
    attempts = 0

    class TransientHTTP:
        def __init__(self, timeout):
            timeouts_seen.append(timeout)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        async def post(self, url, headers, json):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise httpx.ReadTimeout("timeout")
            if attempts == 2:
                req = httpx.Request("POST", url)
                resp = httpx.Response(429, request=req)
                raise httpx.HTTPStatusError("rate limit", request=req, response=resp)
            return FakeResponse("ok-after-retry")

    monkeypatch.setattr(httpx, "AsyncClient", TransientHTTP)
    result = asyncio.run(gemini_call("gemini-3.5-flash-lite", "fake-key", {"contents": []}))
    assert result == "ok-after-retry"
    assert attempts == 3
    assert timeouts_seen == [300.0]


def test_gemini_does_not_retry_non_retryable_400(monkeypatch):
    from app.core.exceptions import GeminiUnavailable
    from app.llm.gemini import gemini_call
    import app.llm.gemini as gemini_module

    monkeypatch.setattr(gemini_module, "RETRY_BACKOFF_SECONDS", (0, 0, 0))
    attempts = 0

    class BadRequestHTTP:
        def __init__(self, timeout):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        async def post(self, url, headers, json):
            nonlocal attempts
            attempts += 1
            req = httpx.Request("POST", url)
            resp = httpx.Response(400, request=req)
            raise httpx.HTTPStatusError("bad request", request=req, response=resp)

    monkeypatch.setattr(httpx, "AsyncClient", BadRequestHTTP)
    with pytest.raises(GeminiUnavailable):
        asyncio.run(gemini_call("gemini-3.5-flash-lite", "fake-key", {"contents": []}))
    assert attempts == 1


def test_gemini_retries_three_times_with_exponential_backoff(monkeypatch):
    from app.core.exceptions import GeminiUnavailable
    from app.llm.gemini import gemini_call
    import app.llm.gemini as gemini_module

    attempts = 0
    delays = []

    async def fake_sleep(delay):
        delays.append(delay)

    class UnavailableHTTP:
        def __init__(self, timeout):
            assert timeout == 300.0

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        async def post(self, url, headers, json):
            nonlocal attempts
            attempts += 1
            req = httpx.Request("POST", url)
            resp = httpx.Response(503, request=req)
            raise httpx.HTTPStatusError("unavailable", request=req, response=resp)

    monkeypatch.setattr(httpx, "AsyncClient", UnavailableHTTP)
    monkeypatch.setattr(gemini_module.asyncio, "sleep", fake_sleep)

    with pytest.raises(GeminiUnavailable):
        asyncio.run(gemini_call("gemini-3.5-flash-lite", "fake-key", {"contents": []}))
    assert attempts == 4
    assert delays == [0.5, 1.0, 2.0]
