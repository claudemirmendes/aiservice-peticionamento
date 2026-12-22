"""Classificação e instruções para o assistente de peticionamento."""

from enum import Enum


class Intent(str, Enum):
    REVISE = "revise"
    DRAFT = "draft"
    EXPLAIN = "explain"
    CLARIFY = "clarify"
    OUT_OF_SCOPE = "out_of_scope"


PROMPT_NAMES = {
    "router": "peticionamento/router",
    "revise": "peticionamento/revise",
    "draft": "peticionamento/draft",
    "explain": "peticionamento/explain",
    "out_of_scope": "peticionamento/out_of_scope",
}


CLARIFY_ANSWER = "Informe o texto, os fatos ou o pedido que deseja revisar, redigir ou entender. Não tenho acesso aos autos por este chat."
