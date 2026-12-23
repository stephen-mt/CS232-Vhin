# syntax=docker/dockerfile:1
# Build immutable upstream dependencies and frontend once. No host checkout,
# credentials or model downloads are copied from the developer's machine.
FROM node:22-bookworm-slim AS web
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM eclipse-temurin:21-jdk-jammy AS java
FROM python:3.12-slim-bookworm AS app
ENV JAVA_HOME=/opt/java/openjdk \
    UV_PYTHON_DOWNLOADS=never \
    UV_NO_PROGRESS=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HUB_DISABLE_TELEMETRY=1 \
    OMNIGENT_DISABLE_TELEMETRY=1 \
    OMNIGENT_NO_UPDATE_CHECK=1 \
    DO_NOT_TRACK=1
ENV PATH="${JAVA_HOME}/bin:${PATH}"
COPY --from=java /opt/java/openjdk /opt/java/openjdk
RUN apt-get update && apt-get install -y --no-install-recommends \
      bash ca-certificates curl git build-essential procps util-linux tmux \
      libgomp1 libglib2.0-0 libgl1 libfontconfig1 \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip install --no-cache-dir uv==0.13.15 \
    && groupadd -g 10001 vhin && useradd -m -u 10001 -g 10001 -s /bin/bash vhin \
    && install -d -o vhin -g vhin /app /app/.local /data/vhin /data/catalog /run/vhin-model \
    && touch /data/vhin/.volume /data/catalog/.volume \
    && chown vhin:vhin /data/vhin/.volume /data/catalog/.volume

USER vhin
WORKDIR /app
ENV HOME=/home/vhin
# Compile the actual pinned Unity Ontology JVM at image build time. Classpath
# entries and the checkout remain at these same absolute paths at runtime.
RUN git init .local/unitycatalog \
    && git -C .local/unitycatalog remote add origin https://github.com/unitycatalog/unitycatalog.git \
    && git -C .local/unitycatalog fetch --depth=1 origin b71d00c6a4ce56a24d05c8c3d056de25d1f749cf \
    && git -C .local/unitycatalog checkout --detach FETCH_HEAD \
    && cd .local/unitycatalog \
    && JAVA_TOOL_OPTIONS="-XX:ActiveProcessorCount=4 -Dsbt.server.forcestart=true -Dsbt.server.autostart=false" \
       ./build/sbt -batch -mem 3072 -no-colors server/package

# Native Omnigent + its SDK use the exact upstream lock and source revision.
# Its optional web SPA is not needed: Vhin builds and serves its own frontend.
RUN git init .local/omnigent \
    && git -C .local/omnigent remote add origin https://github.com/omnigent-ai/omnigent.git \
    && git -C .local/omnigent fetch --depth=1 origin 2f593625cb5b90a39d8558c958d5db1713e0e608 \
    && git -C .local/omnigent checkout --detach FETCH_HEAD \
    && cd .local/omnigent && OMNIGENT_SKIP_WEB_UI=true uv sync --locked --no-dev
RUN uv pip install --python .local/omnigent/.venv/bin/python --no-deps .local/unitycatalog/ai/knowledge \
    && uv pip install --python .local/omnigent/.venv/bin/python \
       duckdb==2.0.1 python-multipart==0.0.32 socksio==1.0.0

# Keep Docling/Torch separate from the analytical runtime. Model weights are
# fetched during build, allowing normal runtime to stay on an internal network.
RUN uv venv --python 3.12 .local/docling-venv \
    && uv pip install --python .local/docling-venv/bin/python \
       --index-url https://download.pytorch.org/whl/cpu torch==2.16.0+cpu torchvision==0.29.2+cpu \
    && uv pip install --python .local/docling-venv/bin/python \
       docling==2.159.2 docling-core==2.110.0 socksio==1.0.0 \
    && .local/docling-venv/bin/docling-tools models download layout tableformer -o .local/docling-models \
    && uv cache clean

COPY --chown=vhin:vhin backend/ backend/
COPY --chown=vhin:vhin scripts/ scripts/
COPY --chown=vhin:vhin docker/ docker/
COPY --from=web --chown=vhin:vhin /src/dist/ frontend/dist/
ENV VHIN_STATE=/data/vhin \
    UC_DEMO_DATA_DIR=/data/catalog \
    VHIN_CONTAINER=1 \
    VHIN_HARNESS=openai-agents \
    VHIN_MODEL=qwen3-4b-instruct-2507 \
    VHIN_PROVIDER=vhin-local \
    VHIN_LOCAL_MODEL_URL=http://model:18090/v1 \
    VHIN_LOCAL_KEY_FILE=/run/vhin-model/key \
    VHIN_PREFLIGHT_DIR=/data/vhin/preflight \
    VHIN_MODE=local
ENV JAVA_TOOL_OPTIONS="-XX:ActiveProcessorCount=4"
EXPOSE 8000
ENTRYPOINT ["bash", "docker/entrypoint.sh"]
