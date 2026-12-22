"""Caso de uso de peticionamento."""

from langsmith.run_helpers import tracing_context

from app.modules.petition.intents import Intent
from app.modules.petition.schemas import RevisionResponse
from app.modules.petition.workflow import PetitionWorkflow

INSERTABLE_INTENTS = frozenset({Intent.REVISE, Intent.DRAFT})


class PetitionService:
    def __init__(self, workflow: PetitionWorkflow, telemetry):
        self.workflow = workflow
        self.telemetry = telemetry

    async def handle(self, model: str, api_key: str, contents: list[dict]) -> RevisionResponse:
        with self.telemetry.turn() as root, tracing_context(enabled=False):
            result = await self.workflow.graph.ainvoke(
                {"contents": contents}, context={"model": model, "api_key": api_key},
            )
            intent = result["intent"]
            answer = result["answer"]
            can_insert = intent in INSERTABLE_INTENTS and bool(answer.strip())
            if root is not None:
                metadata = {"intent": intent.value}
                if result.get("validation_error"):
                    metadata["validation_failed"] = True
                    metadata["validation_error"] = result["validation_error"]
                root.update(metadata=metadata)
            return RevisionResponse(answer=answer, intent=intent, can_insert=can_insert)
