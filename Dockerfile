FROM python:3.13-alpine
RUN apk upgrade --no-cache
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY bapsang ./bapsang
COPY web ./web
ENV HOST=0.0.0.0 PATH="/app/.venv/bin:$PATH"
USER nobody
EXPOSE 8000
CMD ["python", "-m", "bapsang.server"]
