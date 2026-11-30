# Servidor CPU y plugin BLAS de la misma revisión, fijada por digest.
ARG LLAMA_IMAGE=ghcr.io/ggml-org/llama.cpp:server@sha256:d69b6baeb6a14f7a40a87154ab98dd76bf043656321c533121d6bd6e9f515cf3
FROM ${LLAMA_IMAGE} AS blas-build
ARG LLAMA_CPP_REF=918fe468d
USER root
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential cmake pkg-config libopenblas-dev ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /src
RUN curl -fL --retry 3 https://github.com/ggml-org/llama.cpp/archive/${LLAMA_CPP_REF}.tar.gz \
    | tar -xz --strip-components=1
RUN cmake -S . -B build -DCMAKE_BUILD_TYPE=Release \
    -DGGML_NATIVE=OFF -DGGML_BACKEND_DL=ON \
    -DGGML_BLAS=ON -DGGML_BLAS_VENDOR=OpenBLAS \
    -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=OFF \
    && cmake --build build --target ggml-blas -j 2

FROM ${LLAMA_IMAGE} AS inference
USER root
RUN apt-get update && apt-get install -y --no-install-recommends libopenblas0-pthread python3 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=blas-build /src/build/bin/libggml-blas.so /app/libggml-blas.so
COPY src/biblioteca_agent/profiles.py /app/profiles.py
COPY deploy/models /app/deploy/models
COPY deploy/start_router.py /app/start_router.py
ENTRYPOINT ["python3", "/app/start_router.py"]

FROM python:3.11-slim AS api

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    PORT=8000

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src ./src
COPY scripts ./scripts
COPY resources ./resources
COPY SKILL.md ./SKILL.md
COPY deploy/models ./deploy/models

RUN useradd --system --uid 10001 --home /app agent \
    && mkdir -p /app/data \
    && chown -R agent:agent /app

USER 10001

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.getenv('PORT', '8000') + '/health', timeout=3)"]

CMD ["sh", "-c", "exec uvicorn biblioteca_agent.api:app --host 0.0.0.0 --port ${PORT} --workers 1"]
