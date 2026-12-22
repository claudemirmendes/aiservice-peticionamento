"""Observações técnicas sem pergunta, histórico, payload ou resposta."""

from contextlib import nullcontext

from services.ports import Prompt


class LangfuseTelemetry:
    def __init__(self, client):
        self.client = client

    def turn(self):
        if self.client is None:
            return nullcontext()
        return self.client.start_as_current_observation(
            as_type="span", name="peticionamento.revisar_peticao",
        

    def generation(self, name: str, model: str, intent: str, prompt: Prompt):
        if self.client is None:
            return nullcontext()
        return self.client.start_as_current_observation(
            as_type="generation", name=name, model=model, prompt=prompt,
            metadata={"intent": intent, "prompt_source": "langfuse"},
        )
