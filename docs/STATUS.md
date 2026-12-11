# État prouvé

Mis à jour le 2026-12-11.

| ID | Preuve |
|---|---|
| APP-01 | `backend/app/main.py:health` ; `uv run pytest` → 4 passed (dont `tests/test_db.py` : `database_is_up` sur base joignable / injoignable) ; avec `docker compose up -d db` et `uv run uvicorn app.main:app`, `curl localhost:8000/api/health` → `{"status":"ok","database":true}`, et `"database":false` base arrêtée |
| APP-02 | `frontend/src/components/ApiStatus.tsx`, `frontend/src/lib/api.ts:fetchHealth` ; `npm test` → 4 passed (dont abandon après délai) ; `npm run build` OK ; page ouverte dans Chromium → « API : ✅ en ligne / Base de données : ✅ connectée » |
| APP-03 | `compose.yaml` service `db` (pgvector/pgvector:pg16) → état `healthy` |
| APP-04 | `.github/workflows/ci.yml` : jobs `backend`, `frontend` et `docker` verts sur le commit `6781cfb` ([run](https://github.com/TimotheSandt/Cursus/actions/runs/48731960182)) |
