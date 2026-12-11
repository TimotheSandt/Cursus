# État prouvé

Mis à jour le 2026-12-11 (jalon 1 : cours interactifs).

| ID | Preuve |
|---|---|
| APP-01 | `backend/app/main.py:health` ; `uv run pytest` → 4 passed (dont `tests/test_db.py` : `database_is_up` sur base joignable / injoignable) ; avec `docker compose up -d db` et `uv run uvicorn app.main:app`, `curl localhost:8000/api/health` → `{"status":"ok","database":true}`, et `"database":false` base arrêtée |
| APP-02 | `frontend/src/components/ApiStatus.tsx`, `frontend/src/lib/api.ts:fetchHealth` ; `npm test` → 4 passed (dont abandon après délai) ; `npm run build` OK ; page ouverte dans Chromium → « API : ✅ en ligne / Base de données : ✅ connectée » |
| APP-03 | `compose.yaml` service `db` (pgvector/pgvector:pg16) → état `healthy` |
| APP-04 | `.github/workflows/ci.yml` : jobs `backend`, `frontend` et `docker` verts sur le commit `6781cfb` ([run](https://github.com/TimotheSandt/Cursus/actions/runs/48731960182)) |
| APP-05 | `backend/migrations/versions/6fe8e777513e_*.py` ; `alembic upgrade head`, `alembic check` (aucune différence), `downgrade base` OK sur PostgreSQL 16 ; lancés aussi en CI |
| IA-01 | Partiel : `backend/app/ai/claude.py:ClaudeProvider` construit (`tests/test_registry.py`), **jamais appelé pour de vrai** (pas de token dans l'environnement de dev) |
| IA-02 | Partiel : `backend/app/ai/gemini.py:GeminiProvider` construit (`tests/test_registry.py`), **jamais appelé pour de vrai** (pas de clé) |
| IA-03 | `routes.py:read_settings/update_settings` ; `test_settings_lists_providers_and_saves_choice` ; page `/settings` vérifiée dans Chromium |
| IA-04 | `app/ai/base.py:generate`, `to_json_schema` ; `test_invalid_ai_answer_is_retried_with_the_error`, `test_json_schema_has_no_refs_and_closed_objects` |
| CRS-01/02 | `service.create_course` ; `test_create_course_builds_modules_and_lessons` (faux fournisseur) |
| CRS-03 | `service.generate_lesson` ; `test_generate_lesson_then_record_progress` ; sans fournisseur configuré, la page de leçon affiche « Claude n'est pas configuré : CLAUDE_CODE_OAUTH_TOKEN manquant » (vérifié dans Chromium) |
| CRS-04/05 | `routes._summary` (`next_lesson_id`, compteurs) ; tests API ; parcours Chromium : leçon terminée → accueil affiche « 1/2 leçons » |
| BLK-01..07 | `frontend/src/components/blocks/*` ; `scripts/seed_demo.py` (une leçon avec chaque bloc) parcourue de bout en bout dans Chromium : curseur, QCM, numérique, texte à trous, schéma Mermaid rendu, ordre par flèches → « 4 / 4 exercices réussis », aucune erreur console ; `npm test` → 18 passed (`answers.test.ts`, `plot.test.ts`, `api.test.ts`) |
