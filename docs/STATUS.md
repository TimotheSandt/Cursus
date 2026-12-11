# État prouvé

Mis à jour le 2026-12-11.

| ID | Preuve |
|---|---|
| APP-01 | `backend/app/main.py:health` ; `uv run pytest` → 2 passed ; avec `docker compose up -d db` et `uv run uvicorn app.main:app`, `curl localhost:8000/api/health` → `{"status":"ok","database":true}`, et `"database":false` base arrêtée |
| APP-02 | `frontend/src/components/ApiStatus.tsx`, `frontend/src/lib/api.ts:fetchHealth` ; `npm test` → 3 passed ; `npm run build` OK ; page ouverte dans Chromium → « API : ✅ en ligne / Base de données : ✅ connectée » |
| APP-03 | `compose.yaml` service `db` (pgvector/pgvector:pg16) → état `healthy` |
| APP-04 | `.github/workflows/ci.yml` : jobs `backend`, `frontend`, `docker` exécutés sur la PR 1 (voir l'onglet Checks) |
