# Backend Cursus (FastAPI)

```bash
cp .env.example .env                    # puis renseigner au moins un fournisseur IA
uv sync                                 # dépendances
uv run alembic upgrade head             # crée / met à jour les tables
uv run uvicorn app.main:app --reload    # API sur http://localhost:8000 (docs : /docs)
uv run pytest                           # tests (SQLite ; TEST_DATABASE_URL pour PostgreSQL)
uv run ruff check . && uv run ruff format --check . && uv run mypy app tests
```

## Modules
| Chemin | Rôle |
|---|---|
| `app/ai/` | Fournisseurs IA (`claude.py`, `gemini.py`), `base.generate` : sortie structurée validée + nouvel essai |
| `app/courses/blocks.py` | Schéma des blocs de leçon (source de vérité, miroir dans `frontend/src/lib/blocks.ts`) |
| `app/courses/plan.py` | Schéma du plan de cours |
| `app/courses/prompts.py` | Consignes pédagogiques données à l'IA |
| `app/courses/service.py` | Génération, progression, réglages |
| `app/courses/routes.py` | Routes `/api/courses`, `/api/lessons`, `/api/settings` |
| `migrations/` | Alembic. Après un changement de `app/models.py` : `uv run alembic revision --autogenerate -m "…"` |

## Fournisseurs IA
- **Claude** : `CLAUDE_CODE_OAUTH_TOKEN` (obtenu avec `claude setup-token`). Le SDK embarque la CLI Claude Code. Usage personnel uniquement.
- **Gemini** : `GEMINI_API_KEY`.
