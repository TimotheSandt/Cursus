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
| BLK-08 | `frontend/src/components/blocks/Scene3DView.tsx`, `Scene3DCanvas.tsx` (three.js, rotation à la souris, expressions des curseurs et de t, étiquettes projetées) ; schéma `blocks.py:Scene3DBlock` + `tests/test_blocks.py` ; leçon démo « Pendule, orbite et projectile » dans Chromium : scène rendue, planète animée, deux étiquettes visibles |
| BLK-09 | `frontend/src/lib/simulate.ts:simulate` (RK4) ; `simulate.test.ts` (décroissance exponentielle, énergie d'un oscillateur conservée, arrêt sur valeur non définie) ; `SimulationView.tsx` dans Chromium : temps simulé 2,51 s après 2,5 s de lecture, pendule animé |
| BLK-10 | `SandboxView.tsx` : iframe `sandbox="allow-scripts"` + CSP sans réseau ; dans Chromium, un code de test dans l'iframe obtient « fetch:bloqué parent:bloqué cookie:bloqué » ; le défi de démo (angle 60°) envoie `cursus:result` → « 1 / 1 exercice réussi » |
| DOC-01 | `backend/app/documents/extract.py:extract_pages` ; `tests/test_documents.py` (PDF construit à la main avec numéros de page, DOCX, MD, erreurs : format, vide, fichier abîmé) ; page `/documents` dans Chromium : import d'un PDF de 2 pages → « 2 pages · 2 passages », un .jpg → message « Format non pris en charge » |
| DOC-02 | `extract.py:chunk_pages`, `search.py:bm25` ; tests de découpage (recouvrement, coupe en fin de phrase) et de pertinence |
| DOC-03 | `courses/service.py:create_course` (vue d'ensemble des documents) et `generate_lesson` (passages pertinents, `Lesson.sources`) ; `test_course_from_documents_uses_extracts_and_records_sources` ; Chromium : cours créé en cochant le PDF → « D'après : cours-electricite.pdf », sources affichées sous la leçon |
| DOC-04 | `chat/service.py:answer`, `POST /api/chat` ; `tests/test_chat.py` (contexte de la leçon, extraits, historique, sources inventées ignorées) ; Chromium avec `tests/e2e_app.py` (fournisseur scripté) : question posée dans le panneau Tuteur → réponse + source « page 1 » |
| DEP-01 | `compose.prod.yaml`, `deploy/nginx/cursus.conf.template` ; nginx 1.29 lancé localement sur cette config devant l'API et le site : `http://` → 301 vers https, `/api/health` → 200, `/` → 200 ; parcours Chromium complet en HTTPS via nginx (import d'un PDF, cours depuis le document, leçon, tuteur) sans erreur autre que le 422 attendu du .jpg ; en CI, job `docker` : installation complète et vérifications HTTP |
| DEP-02 | `deploy/install.sh` (shellcheck propre) ; `--non-interactive` avec une URL complète `https://Cursus.test/` → domaine `cursus.test` dans la config ; relancé : mot de passe de la base conservé ; certificat et clé vérifiés (lisibles, appariés, non expirés) |
| DEP-03 | `auth_basic` + `limit_req` dans la config nginx ; sans identifiants → 401, mauvais mot de passe → 401, bons → 200. Accès réservé à Cloudflare (`geo $realip_remote_addr`, `return 444`) : en local, requête directe coupée (code 000, en CI aussi) ; source ajoutée à la liste Cloudflare pour le test → 200 et journal nginx avec l'IP de `CF-Connecting-IP` |
| DEP-04 | `real_ip_header CF-Connecting-IP` + `cloudflare-ips.inc` (liste rafraîchie à l'installation, liste fournie en secours) ; non vérifiable sans trafic Cloudflare réel |
