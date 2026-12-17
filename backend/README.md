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
| `app/courses/routes.py` | Routes `/api/courses`, `/api/lessons` |
| `migrations/` | Alembic. Après un changement de `app/models.py` : `uv run alembic revision --autogenerate -m "…"` |

## Fournisseurs IA
Configurés par chaque compte dans Réglages (`app/ai/routes.py`, routes `/api/settings`) (table `ai_connections`), rien dans `.env`. Catalogue dans `app/ai/registry.py` :
- **Claude** : abonnement (token `claude setup-token`, administrateur seulement) ou clé API, via le Claude Agent SDK (`app/ai/claude.py`).
- **Gemini** : SDK google-genai (`app/ai/gemini.py`).
- **OpenAI, Mistral, OpenRouter, service compatible OpenAI, Ollama** : HTTP (`app/ai/http.py`).

Un compte peut avoir plusieurs connexions chez un même fournisseur et choisir, pour chaque rôle, une connexion et un modèle (`app/ai/roles.py`, table `ai_roles`) : IA principale (plan, examen, tuteur, publication), IA économique facultative (leçons et tests des modules simples), IA de revue facultative (`app/courses/review.py`). Les routes de génération reçoivent toutes ces IA par `get_ai` ; les autres reçoivent l'IA principale par `get_provider`.
