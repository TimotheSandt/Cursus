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

Blocs du jalon 2 :
- `scene3d` : objets simples dont position / rotation / échelle sont des expressions math.js des curseurs et du temps `t`, rendus avec three.js (chargé à la demande).
- `simulation` : système d'équations différentielles intégré dans le navigateur (RK4, `lib/simulate.ts`), courbes dans le temps et point animé en 2D.
- `sandbox` : HTML/JS généré par l'IA, dans une iframe `sandbox="allow-scripts"` (sans `allow-same-origin`) avec une CSP sans réseau. Le seul canal vers l'app est `postMessage({type: "cursus:result", correct})`.

## Frontend (`frontend/src/`)
| Dossier | Rôle |
|---|---|
| `app/` | Pages (App Router) |
| `components/` | Composants, dont `blocks/` (un par type de bloc) |
| `lib/` | Client API, types partagés |
