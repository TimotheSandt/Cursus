# Backend Cursus (FastAPI)

```bash
uv sync                      # dépendances
uv run uvicorn app.main:app --reload   # API sur http://localhost:8000
uv run pytest                # tests
uv run ruff check . && uv run ruff format --check . && uv run mypy app tests
```
