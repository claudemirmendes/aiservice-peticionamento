# Plano e implementação do intent router

## Objetivo

Classificar cada mensagem do assistente de peticionamento antes de gerar uma resposta. A rota existente `POST /v1/petitions/revise` e o campo `answer` permanecem compatíveis com o Rails. A resposta passa a incluir `intent` para observabilidade e clientes futuros.

## Contrato

Entrada: `question` (texto obrigatório, até 12.000 caracteres) e `history` (até 6 mensagens e 24.000 caracteres). O Rails envia `x-aiservice-token`. Saída: `{ "answer": "...", "intent": "..." }`.

| Intent | Quando usar | Ação |
|---|---|---|
| `revise` | Revisão, correção, resumo ou reescrita de texto fornecido | Gemini com prompt de revisão |
| `draft` | Redação com fatos e pedidos fornecidos | Gemini com prompt de minuta; lacunas ficam explícitas |
| `explain` | Explicação de texto jurídico fornecido | Gemini com prompt de explicação sem pesquisa |
| `clarify` | Pedido ambíguo ou insuficiente | Resposta fixa pedindo contexto |
| `out_of_scope` | Acesso a autos, protocolo, pesquisa externa ou assunto alheio | Gemini com prompt remoto de escopo, usando só a última mensagem |

## Fluxo

1. Validar token, pergunta e histórico antes de chamar o modelo.
2. Enviar histórico e pergunta ao Gemini com o prompt `peticionamento/router`, temperatura zero e resposta JSON.
3. Validar `intent` contra o enum. Valor desconhecido vira `clarify`.
4. Para `revise`, `draft` e `explain`, chamar Gemini novamente com o prompt especializado e temperatura 0,2. Para `clarify`, devolver resposta fixa. Para `out_of_scope`, usar o prompt remoto e apenas a última mensagem do usuário.
5. No Langfuse, criar um trace por turno com uma observação raiz e uma geração por chamada ao modelo: `classify-intent` e, quando aplicável, `generate-response`. Registrar apenas metadados técnicos (modelo, tokens, intent e origem do prompt); pergunta, histórico, corpo enviado ao Gemini e resposta não entram no trace.

## Langfuse Prompt Management

Com `LANGFUSE_PROMPTS_ENABLED=true`, o serviço busca prompts de texto com `get_prompt`, label definido por `LANGFUSE_PROMPT_LABEL` (padrão `latest`), usando o cache do SDK. O mapeamento é roteador → `peticionamento/router` e intenções executáveis → `peticionamento/revise`, `peticionamento/draft` e `peticionamento/explain`. Em falha, ausência de credenciais, prompt vazio ou integração desabilitada, retorna HTTP 503. A resposta `clarify` permanece fixa. `out_of_scope` busca `peticionamento/out_of_scope` e faz uma segunda chamada ao Gemini.

Para desenvolvimento na região US, configure `LANGFUSE_BASE_URL=https://us.cloud.langfuse.com`. A busca remota tem timeout curto, sem retries adicionais, e roda fora do event loop. Os prompts existentes não são recriados nem publicados pelo serviço.

## Limites e operação

O roteador usa o histórico apenas para resolver referências da conversa; o texto colado não pode mudar as regras. O serviço não consulta autos, não pesquisa fontes externas, não salva nem protocola peças. Uma resposta inválida do classificador cai em `clarify`; indisponibilidade do Gemini retorna HTTP 503. A classificação adiciona uma chamada ao Gemini por turno, aumentando latência e custo.

O teste unitário cobre autenticação, validação, todas as intenções, indisponibilidade do prompt e estrutura do trace. Para validar em ambiente real, inicie `./iniciar-aiservice.sh`, envie um texto fictício pela rota Rails e confira o trace com `classify-intent` e `generate-response` no Langfuse. Verifique também um pedido `out_of_scope`, que deve ter geração de classificação e de resposta.

## Arquitetura do serviço

`app/main.py` inicializa FastAPI, lifespan e dependências compartilhadas. `app/modules/petition/router.py` recebe a chamada do Rails, autentica e valida a entrada. `service.py` coordena o turno e executa o grafo compilado com `ainvoke`. `workflow.py` define um `StateGraph` com classificação, roteamento condicional e cinco nós de resposta. Modelo e chave do Gemini passam pelo contexto de execução, fora do estado do grafo. `app/prompts/manager.py` busca prompts remotos, `app/llm/gemini.py` monta o payload e chama o modelo, e `app/observability/langfuse.py` registra apenas metadados técnicos. `main.py` preserva `uvicorn main:app`.

As integrações futuras com RAG e guardrails devem ser introduzidas quando houver contratos e implementações concretos; o fluxo atual não cria interfaces para recursos ainda inexistentes.
