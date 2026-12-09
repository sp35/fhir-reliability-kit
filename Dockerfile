FROM ghcr.io/astral-sh/uv:0.9.17 AS uv
FROM python:3.12.10-slim-bookworm
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
COPY reference_app ./reference_app
RUN uv sync --frozen --extra reference --no-dev
ENV PATH="/app/.venv/bin:$PATH"
USER 10001
