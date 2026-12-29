# syntax=docker/dockerfile:1
FROM node:22-bookworm-slim AS web
WORKDIR /src/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
COPY evaluation/tatqa_manifest.json evaluation/tatqa_lexical_result.json evaluation/tatqa_dense_result.json evaluation/tatqa_agent_pilot.json evaluation/multimedia_manifest.json evaluation/multimedia_baseline.json evaluation/tatqa_v3_lexical_summary.json /src/evaluation/
RUN npm run build

FROM python:3.12-slim-bookworm AS base
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app/backend UV_LINK_MODE=copy
RUN pip install --no-cache-dir uv==0.13.15
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
ENV PATH=/app/.venv/bin:$PATH
RUN useradd --uid 10001 --create-home vhin && mkdir -p /data/documents /data/sessions /data/uploads /data/evidence /data/models /data/volume/inbox /data/volume/processed /data/publications /opt/demo && chown -R vhin:vhin /data /opt/demo
COPY backend/vhin backend/vhin
COPY metrics metrics
COPY ontology ontology

FROM base AS warehouse
COPY scripts/seed_demo.py scripts/seed_demo.py
RUN python scripts/seed_demo.py /opt/demo && chmod -R a+rX /opt/demo
USER vhin
CMD ["uvicorn","vhin.warehouse:app","--host","0.0.0.0","--port","8012"]

FROM base AS ingest
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 libglib2.0-0 libgl1 && rm -rf /var/lib/apt/lists/* \
    && uv sync --locked --no-dev --no-install-project --extra ingest
ENV HF_HOME=/data/models/huggingface XDG_CACHE_HOME=/data/models/cache
USER vhin
CMD ["python","-m","vhin.ingest_v2"]

# Opt-in evaluation image; not a service in the normal Compose stack.
FROM base AS multimedia-eval
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 libglib2.0-0 libgl1 && rm -rf /var/lib/apt/lists/* \
    && uv sync --locked --no-dev --no-install-project --extra ingest --extra local-embedding
COPY evaluation evaluation
ENV HOME=/work/cache HF_HOME=/work/cache/huggingface XDG_CACHE_HOME=/work/cache VHIN_EMBEDDING_CACHE=/work/cache/embeddings VHIN_NATIVE_VECTOR_CACHE=/work/cache/native-vectors HF_HUB_DISABLE_TELEMETRY=1 DO_NOT_TRACK=1
USER vhin
ENTRYPOINT ["python","evaluation/multimedia.py"]

FROM base AS api
RUN uv sync --locked --no-dev --no-install-project --extra local-embedding
COPY --from=web /src/frontend/dist frontend/dist
USER vhin
CMD ["uvicorn","vhin.api_v2:app","--host","0.0.0.0","--port","8000"]

FROM api AS api-visual
USER root
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 libglib2.0-0 libgl1 && rm -rf /var/lib/apt/lists/* \
    && uv sync --locked --no-dev --no-install-project --extra local-embedding --extra ingest
ENV HF_HUB_DISABLE_TELEMETRY=1 DO_NOT_TRACK=1
USER vhin
