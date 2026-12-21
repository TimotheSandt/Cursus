FROM python:3.12-slim AS build
RUN pip install --no-cache-dir uv
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
# Sans cache uv : il doublerait les paquets dans l'image.
RUN uv sync --frozen --no-dev --no-install-project --no-cache

# Image finale : l'environnement Python seul, sans uv ni cache de téléchargement.
FROM python:3.12-slim
WORKDIR /app
COPY --from=build /app/.venv ./.venv
COPY app ./app
COPY alembic.ini ./
COPY migrations ./migrations
EXPOSE 8000
CMD ["sh", "-c", ".venv/bin/alembic upgrade head && exec .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000"]
