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
| `auth/` | Comptes : mots de passe (scrypt), sessions (cookie, empreinte du jeton en base), chiffrement des clés (Fernet), `current_user` |
| `ai/` | Interface `Provider`, implémentations Claude (abonnement ou clé API), Gemini et services HTTP, fournisseurs disponibles par compte, IA par rôle (`roles.py` : principale, économique, revue), réglages `/api/settings` |
| `courses/` | Génération des cours en arrière-plan (`jobs.py`) : découpage en niveaux (`CourseLevel`), puis par niveau résumé express, modules (leçons + test) et examen ; relecture par l'IA de revue (`review.py`) ; progression par compte, niveaux validés ; partage, publication et catalogue (`sharing.py`) |
| `papers/` | Vrais papiers scientifiques : recherche (Semantic Scholar, repli arXiv, `client.py`), choix par l'IA parmi les résultats, sources des cours et lectures des leçons (`service.py`) |
| `documents/` | Import (PDF, DOCX, TXT, MD), découpage en passages, recherche BM25 |
| `chat/` | Tuteur : réponse appuyée sur la leçon et les passages des documents |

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

## Documents et tuteur (jalon 3)
- À l'import, le texte est extrait (pypdf, python-docx) puis découpé en passages d'environ 1 200 caractères ; le fichier lui-même n'est pas conservé.
- Recherche : BM25 en Python sur les passages des documents d'un cours. Choix assumé pour un seul utilisateur : aucun modèle à télécharger, aucune clé, marche avec Claude comme avec Gemini. Des embeddings (pgvector) pourront s'y ajouter (DOC-05).
- Les passages retenus sont numérotés [S1], [S2]… dans la consigne ; l'IA cite ceux qu'elle utilise et le backend ne renvoie que des numéros existants.
