FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY pyproject.toml uv.lock ./
RUN pip install --timeout 120 --no-cache-dir uv==0.13.10
RUN UV_HTTP_TIMEOUT=120 uv sync --locked --no-dev --no-cache \
    && mkdir /app/state && chown 10001:10001 /app/state
COPY alcovia/ ./alcovia/
COPY data/ ./data/
COPY web/ ./web/
WORKDIR /app/state
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=5s --timeout=3s --retries=5 CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/tools', timeout=2)"]
CMD ["/app/.venv/bin/uvicorn", "--app-dir", "/app", "alcovia.main:create_app", "--factory", "--host", "0.0.0.0"]
