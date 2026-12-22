# AI service de peticionamento

Serviço FastAPI separado do Atena. O navegador continua chamando `POST /api/v2/chatbot/revisar_peticao.json` no Rails; o Rails encaminha para `POST /v1/petitions/revise` nesta aplicação usando `AISERVICE_TOKEN`. O serviço chama Gemini e envia traces ao Langfuse pelo SDK Python.

## Executar

Requer Python 3.11 ou superior. Copie `.env.example` para `.env` e configure as chaves. Não exponha este serviço na internet; mantenha-o em rede interna.

O Langfuse usa `LANGFUSE_BASE_URL=https://us.cloud.langfuse.com` para o ambiente de desenvolvimento na região US. A resolução de prompts exige `LANGFUSE_PROMPTS_ENABLED=true` (padrão `false`); ao habilitar, o serviço busca, com o label `LANGFUSE_PROMPT_LABEL` (padrão `latest`), as versões já publicadas de `peticionamento/router`, `peticionamento/revise`, `peticionamento/draft`, `peticionamento/explain` e `peticionamento/out_of_scope`. A integração não cria nem publica prompts. Quando habilitada, o SDK mantém seu cache; se a busca falhar, o prompt estiver vazio ou a integração estiver desabilitada, o serviço retorna HTTP 503. Os traces guardam apenas metadados técnicos e não incluem pergunta, histórico, corpo enviado ao Gemini ou resposta.

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
set -a; . ./.env; set +a
uvicorn main:app --host 127.0.0.1 --port 8001
```

No Atena, configure `PETITION_AI_SERVICE_URL=http://127.0.0.1:8001/v1/petitions/revise` e o mesmo `AISERVICE_TOKEN`, depois reinicie o Rails. Se os serviços estiverem em contêineres distintos, use o endereço interno da AI service.

Para testar: instale `pytest` no ambiente e execute `.venv/bin/python -m pytest -q`.

## Intent router

O serviço classifica cada turno em `revise`, `draft`, `explain`, `clarify` ou `out_of_scope`. Consulte [INTENT_ROUTER.md](INTENT_ROUTER.md) para o plano, contrato, fluxo e limites. O Rails continua usando apenas `answer`; `intent` também é retornado para observabilidade.

## Arquitetura

`app/main.py` configura o FastAPI, o lifespan e os recursos compartilhados. `app/modules/petition/router.py` mantém o contrato HTTP; `service.py` coordena o caso de uso; `workflow.py` compila um StateGraph no início do serviço, classifica a intenção e roteia para um dos cinco nós de resposta. `app/prompts/manager.py` busca os prompts do Langfuse, `app/llm/gemini.py` chama o Gemini e `app/observability/langfuse.py` registra metadados técnicos. `main.py` mantém o comando de inicialização existente.

A intenção `clarify` devolve a resposta fixa. `out_of_scope` continua usando seu prompt remoto e uma segunda chamada ao Gemini, pois esse é o comportamento publicado e testado atualmente.

O grafo recebe `contents`, `intent` e `answer` no estado de cada execução. Modelo e chave do Gemini entram no contexto temporário da execução, fora do estado. O serviço usa `ainvoke` e mantém um trace Langfuse por turno, com generations para as chamadas ao Gemini. O tracing automático do LangSmith é desabilitado para evitar envio de conteúdo processual.
