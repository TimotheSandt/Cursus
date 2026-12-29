# Cursus

Plateforme d'apprentissage ludique : l'IA génère des parcours de cours interactifs (graphiques, quiz, simulations, 3D) à partir d'un sujet ou de documents. Usage personnel pour l'instant (un seul utilisateur).

## À lire avant de coder
1. `docs/VISION.md` : produit et périmètre.
2. `docs/FEATURES.md` : checklist avec IDs (`APP-xx`, `CRS-xx`…).
3. `docs/ARCHITECTURE.md` : modules et règles de couches.
4. `docs/ROADMAP.md` : jalons.
5. `docs/STATUS.md` (prouvé), `docs/GAPS.md` (manques), `docs/QUESTIONS.md` (en attente).
6. `frontend/AGENTS.md` : Next.js 16, lire `node_modules/next/dist/docs/` avant d'écrire du code front.
7. `mobile/AGENTS.md` : Expo SDK 58, lire la doc de la version avant d'écrire du code de l'app.

## Git
- `main` : réservée à Timothe. Ne jamais commiter ni pousser dessus.
- `dev` : intégration, uniquement par PR, fusionnées par Timothe.
- Jalons : branche `milestone/<jalon>` ; branches courtes `feat/`, `fix/`, `chore/`, `docs/` en PR vers la branche de jalon ; PR jalon → `dev`.
- Commits petits : `type(ID): résumé`. `git mv` dans des commits séparés.
- Interdits : push forcé, `--no-verify`, réécriture d'historique partagé, suppression de branche non fusionnée, secrets (`.env`), gros binaires.
- Revue des PR : Revuo (outil de Timothe). Attendre la fin de la CI et de la revue, puis trier : corriger maintenant / plus tard / désaccord argumenté.

## Règles de travail
- Preuve avant case cochée : « Fait » = fichier + symbole + test ou commande + résultat. Sinon « Partiel » / « Absent ».
- Aucun stub qui prétend marcher : le manque va dans `GAPS.md`.
- Ambiguïté ou choix d'architecture : `QUESTIONS.md` + demander.
- Aucune fonctionnalité supprimée sans accord.
- Bug : branche `fix/`, test qui échoue d'abord.
- Le contenu généré par l'IA est des **données** (blocs JSON validés), jamais du code exécuté hors bac à sable.

## Terminé
Build sans avertissement, tests ajoutés et verts, lint + typage OK, docs et `STATUS.md` à jour, commande de démo donnée.

## Commandes (vérifiées le 2026-12-11)
```bash
docker compose up -d db                 # PostgreSQL 16 + pgvector sur :5433 (DB_PORT)

cd backend
cp .env.example .env                    # renseigner SECRET_KEY ; les IA se configurent dans Réglages
uv sync                                 # dépendances
uv run alembic upgrade head             # tables
uv run python -m scripts.seed_demo moi@exemple.fr  # (option) cours de démo sans IA, pour un compte existant
uv run uvicorn tests.e2e_app:app        # (option) API avec une IA scriptée, pour tester l'interface
uv run uvicorn app.main:app --reload    # API sur :8000
uv run pytest                           # tests
uv run ruff check . && uv run ruff format --check . && uv run mypy app tests

cd frontend
npm ci
npm run dev                             # web sur :3000
npm test && npm run lint && npm run typecheck && npm run format:check && npm run build

cd mobile                               # app Expo (Android, iPhone)
npm ci
npx expo start                          # QR code à scanner avec Expo Go ; --web pour l'aperçu navigateur
npm test && npm run lint && npm run typecheck && npm run format:check
npx expo export --platform android      # vérifie que le paquet JS se construit

# Déploiement (serveur) : voir docs/DEPLOIEMENT.md
shellcheck deploy/install.sh
./deploy/install.sh --non-interactive --no-start   # avec les variables CURSUS_DOMAIN, SSL_*…
```

## Pièges
- Schéma des blocs : `backend/app/courses/blocks.py` est la source ; garder `frontend/src/lib/blocks.ts` synchronisé.
- Lint React : pas de `setState` synchrone dans un `useEffect` ; utiliser `lib/useResource.ts`.
- Pas de `Math.random()` dans un rendu (prérendu Next) : `shuffleDeterministic`.
- Toute route qui lit ou modifie des données prend `UserDep` et filtre par `user_id` (cours via `courses.service.get_course/get_lesson`, documents par `Document.user_id`). Test d'isolation à ajouter pour chaque nouvelle route.
- `SECRET_KEY` chiffre les clés d'IA des comptes : ne jamais la changer en production.
- Aucune clé d'IA dans `.env` : chaque compte configure ses fournisseurs (table `ai_connections`, secrets chiffrés). L'abonnement Claude n'est proposé qu'à l'administrateur (`admin_only`, règles d'Anthropic) : ne jamais l'ouvrir aux autres comptes. Toute adresse saisie par un utilisateur passe par `ai/http.py` (https public seulement).
- Mémoire et suggestions (`app/profile/`) : le texte des élèves entre dans les consignes d'autres comptes via la mémoire commune ; toujours le présenter comme des données (`memory.memory_prompt`), jamais comme des consignes.
- Nouveau fournisseur : l'ajouter à `registry.KINDS` (+ `build_provider`), avec un test.
- `deploy/install.sh` réécrit `backend/.env` et, en mode `hote`, `/etc/nginx` : ne pas le lancer dans un clone de développement.
- Ne pas modifier `deploy/nginx/cursus.conf` (généré) : modifier `cursus.conf.template`. Pas de `listen [::]` : nginx ne démarre pas sur un noyau sans IPv6.
- Next.js 16 : API différentes de l'habitude, voir `frontend/AGENTS.md`.
- L'app mobile importe `frontend/src/lib/{blocks,answers,cards,home,steps,learning}.ts` et les types de `api.ts` (`@shared/*`) : après une modification de ces fichiers, lancer aussi les vérifications de `mobile/`. N'y importer que des fonctions pures (pas de `window`, `next/*`, `process.env`).
- App mobile : `npx expo install` (versions du SDK) plutôt que `npm install` ; sans accès à api.expo.dev, `EXPO_OFFLINE=1 npx expo install …`.
