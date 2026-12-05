# One image for the application: the ingest job, the API and the Streamlit UI.
# The LLM runs in its own container (vLLM, see compose.yml); the embedding model runs
# here on CPU, so the image uses the CPU build of torch and needs no GPU.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    POETRY_NO_INTERACTION=1 \
    POETRY_VIRTUALENVS_CREATE=false \
    HF_HOME=/home/app/.cache/huggingface

# Poetry gets its own environment so its dependencies never mix with the application's;
# the application itself is installed into the system Python (no virtualenv in the image).
RUN python -m venv /opt/poetry && /opt/poetry/bin/pip install poetry==2.5.2

WORKDIR /app

# Dependencies first, from the lock file: this layer is reused while only the code changes.
COPY pyproject.toml poetry.lock README.md ./
RUN /opt/poetry/bin/poetry install --only main --no-root

COPY src ./src
RUN /opt/poetry/bin/poetry install --only main

# The pinned corpus snapshot and the cached generated questions: ingest needs no network
# for the text and no LLM.
COPY data/raw ./data/raw
COPY data/generated ./data/generated
COPY eval ./eval
COPY .streamlit ./.streamlit

RUN useradd --create-home --uid 1000 app \
    && mkdir -p "$HF_HOME" docs/results \
    && chown -R app:app /home/app /app/docs
USER app

EXPOSE 8080 8501
CMD ["uvicorn", "aiact.api.main:app", "--host", "0.0.0.0", "--port", "8080", "--timeout-keep-alive", "120"]
