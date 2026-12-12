# Cursus

Plateforme d'apprentissage ludique : l'IA génère des parcours de cours interactifs (graphiques, quiz, simulations, 3D) à partir d'un sujet ou de vos documents.

## Démarrer
```bash
docker compose up -d db
cd backend && uv sync && uv run uvicorn app.main:app --reload    # http://localhost:8000
cd frontend && npm ci && npm run dev                              # http://localhost:3000
```
Ou tout en conteneurs : `docker compose up --build`.

Ports de la machine : base `5433`, API `8000`, site `3000`. S'ils sont déjà pris, changez-les avec
`DB_PORT`, `BACKEND_PORT` et `FRONTEND_PORT`, par exemple `DB_PORT=5434 docker compose up --build`
(ou dans un fichier `.env` à la racine). Hors conteneurs, reportez `DB_PORT` dans `DATABASE_URL`
de `backend/.env`.

Mise en ligne sur un serveur (nginx + Cloudflare) : `./deploy/install.sh`, voir [docs/DEPLOIEMENT.md](docs/DEPLOIEMENT.md).

Documentation : [docs/](docs/) · Règles de contribution : [CLAUDE.md](CLAUDE.md)
