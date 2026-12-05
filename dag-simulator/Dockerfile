FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

WORKDIR /app

COPY pyproject.toml uv.lock* ./
RUN uv sync --no-dev --frozen 2>/dev/null || uv sync --no-dev

COPY simulator ./simulator

CMD ["uv", "run", "--no-dev", "python", "-m", "simulator.main"]
