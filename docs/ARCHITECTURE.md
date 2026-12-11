# Architecture

```
Navigateur ──► frontend/ (Next.js 16, React 19, Tailwind)
                  │ HTTP JSON
                  ▼
               backend/ (FastAPI, SQLAlchemy)
                  ├── PostgreSQL 16 + pgvector
                  └── Fournisseurs IA : Claude (Agent SDK) · Gemini
```

## Backend (`backend/app/`)
| Module | Rôle |
|---|---|
| `main.py` | Application FastAPI, routes |
| `config.py` | Réglages lus depuis l'environnement |
| `db.py` | Connexion PostgreSQL |
| `ai/` (jalon 1) | Interface `Provider` + implémentations Claude, Gemini |
| `courses/` (jalon 1) | Modèles, génération, progression |

Règle de couches : routes → services → (db, ai). Les fournisseurs IA ne connaissent pas les routes ; les routes n'appellent pas un fournisseur directement.

## Contenu des leçons
Une leçon est une liste de **blocs** JSON typés (`text`, `math`, `function_plot`, `quiz`, `ordering`…), décrits par un schéma Pydantic côté backend et un type TypeScript côté front. L'IA remplit ce schéma ; la sortie est validée avant d'être enregistrée. Le front a un composant par type de bloc.

Le jalon 2 ajoute un bloc `sandbox` : HTML/JS généré par l'IA, exécuté dans une iframe `sandbox` sans accès au reste de l'app.

## Frontend (`frontend/src/`)
| Dossier | Rôle |
|---|---|
| `app/` | Pages (App Router) |
| `components/` | Composants, dont `blocks/` (un par type de bloc) |
| `lib/` | Client API, types partagés |
