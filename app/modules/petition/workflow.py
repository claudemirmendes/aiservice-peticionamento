"""Grafo de classificação e resposta do peticionamento."""

import logging
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from pydantic import ValidationError

from app.modules.petition.intents import CLARIFY_ANSWER, PROMPT_NAMES, Intent
from app.modules.petition.schemas import IntentResponse

LOGGER = logging.getLogger("uvicorn.error")


class PetitionState(TypedDict, total=False):
    contents: list[dict]
    intent: Intent
    answer: str
    validation_error: str | None


class PetitionContext(TypedDict):
    model: str
    api_key: str


class PetitionWorkflow:
    def __init__(self, prompts, model, telemetry):
        self.prompts = prompts
        self.model = model
        self.telemetry = telemetry
        builder = StateGraph(PetitionState, context_schema=PetitionContext)
        builder.add_node("classify", self.classify)
        builder.add_node("revise", self.revise)
        builder.add_node("draft", self.draft)
        builder.add_node("explain", self.explain)
        builder.add_node("clarify", self.clarify)
        builder.add_node("out_of_scope", self.out_of_scope)
        builder.add_edge(START, "classify")
        builder.add_conditional_edges(
            "classify", self.route,
            {intent.value: intent.value for intent in Intent},
        )
        for intent in Intent:
            builder.add_edge(intent.value, END)
        self.graph = builder.compile()

    async def _generate(
        self,
        name: str,
        intent: str,
        contents: list[dict],
        runtime: Runtime[PetitionContext],
        *,
        router: bool = False,
        response_schema: dict | None = None,
    ) -> str:
        prompt = await self.prompts.get(name)
        observation_name = "classify-intent" if router else "generate-response"
        model = runtime.context["model"]
        with self.telemetry.generation(observation_name, model, intent, prompt) as observation:
            return await self.model.generate(
                model,
                runtime.context["api_key"],
                prompt.prompt,
                contents,
                router,
                observation,
                response_schema=response_schema,
            )

    async def classify(self, state: PetitionState, runtime: Runtime[PetitionContext]) -> dict:
        raw = await self._generate(
            PROMPT_NAMES["router"],
            "router",
            state["contents"],
            runtime,
            router=True,
            response_schema=IntentResponse.model_json_schema(),
        )
        validation_error = None
        try:
            intent = IntentResponse.model_validate_json(raw).intent
        except ValidationError as exc:
            LOGGER.warning("Classificação de intenção inválida: %s", type(exc).__name__)
            intent = Intent.CLARIFY
            validation_error = type(exc).__name__
        LOGGER.info("Intenção classificada: %s", intent.value)
        return {"intent": intent, "validation_error": validation_error}

    @staticmethod
    async def route(state: PetitionState) -> str:
        return state["intent"].value

    async def _answer(self, state: PetitionState, runtime: Runtime[PetitionContext],
                      intent: Intent, *, latest_only: bool = False) -> dict:
        contents = state["contents"][-1:] if latest_only else state["contents"]
        answer = await self._generate(PROMPT_NAMES[intent.value], intent.value, contents, runtime)
        return {"answer": answer}

    async def revise(self, state: PetitionState, runtime: Runtime[PetitionContext]) -> dict:
        return await self._answer(state, runtime, Intent.REVISE)

    async def draft(self, state: PetitionState, runtime: Runtime[PetitionContext]) -> dict:
        return await self._answer(state, runtime, Intent.DRAFT)

    async def explain(self, state: PetitionState, runtime: Runtime[PetitionContext]) -> dict:
        return await self._answer(state, runtime, Intent.EXPLAIN)

    @staticmethod
    async def clarify(_state: PetitionState) -> dict:
        return {"answer": CLARIFY_ANSWER}

    async def out_of_scope(self, state: PetitionState, runtime: Runtime[PetitionContext]) -> dict:
        return await self._answer(state, runtime, Intent.OUT_OF_SCOPE, latest_only=True)
