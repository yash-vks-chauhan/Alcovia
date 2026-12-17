FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY pyproject.toml uv.lock ./
RUN pip install --timeout 120 --no-cache-dir uv==0.13.10
RUN UV_HTTP_TIMEOUT=120 uv sync --locked --no-dev --no-cache \
    && touch actions_log.jsonl && chown 10001:10001 actions_log.jsonl
COPY alcovia/ ./alcovia/
COPY data/ ./data/
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=5s --timeout=3s --retries=5 CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/tools', timeout=2)"]
CMD [".venv/bin/uvicorn", "alcovia.main:create_app", "--factory", "--host", "0.0.0.0"]
