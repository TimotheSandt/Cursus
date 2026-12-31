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
| `auth/` | Comptes : mots de passe (scrypt, règles dans `passwords.py`), sessions (cookie, empreinte du jeton en base), chiffrement des clés (Fernet), `current_user` ; connexion avec Google, GitHub ou Discord (`external.py`, `external_routes.py` : code + PKCE, état dans un cookie chiffré, jetons jamais gardés ; tables `login_providers` et `login_identities`) |
| `admin/` | Espace d'administration (ADM-*) : comptes, cours partagés, signalements, inscriptions, journal ; chaque route prend `AdminDep` (`auth/routes.py`). Une route qui publie, partage ou invite prend `SharerDep` ; celles de la rédaction de quiz prennent `EditorDep` |
| `ai/` | Interface `Provider`, implémentations Claude (abonnement ou clé API), Gemini et services HTTP, fournisseurs disponibles par compte, IA par rôle (`roles.py` : principale, économique, revue), réglages `/api/settings` ; prêt d'une clé à un ami (`sharing.py`) et base des contenus écrits avec les IA de plusieurs comptes (`pool.py` : accords, limites, tours) |
| `courses/` | Génération des cours en arrière-plan (`jobs.py`) : deux formes (`Course.format`) : parcours découpé en niveaux (`CourseLevel`), puis par niveau résumé express, modules (leçons + test) et examen ; cours découpé en chapitres (aussi des `CourseLevel`, niveau choisi par l'IA si `level_auto`), chacun avec l'essentiel puis des détails facultatifs (`Module.detail`) ; relecture par l'IA de revue (`review.py`) ; progression par compte, niveaux validés ; partage, publication et catalogue (`sharing.py`) ; cours à plusieurs auteurs (`coauthors.py` : invitations et IA dont c'est le tour, sur la base `ai/pool.py` ; `jobs._in_turn` réserve le tour de chaque plan et leçon) |
| `papers/` | Vrais papiers scientifiques : recherche (Semantic Scholar, repli arXiv, `client.py`), choix par l'IA parmi les résultats, sources des cours et lectures des leçons (`service.py`) |
| `documents/` | Import (PDF, DOCX, TXT, MD, page web par son adresse : `web.py`), découpage en passages, recherche BM25 |
| `chat/` | Tuteur : réponse appuyée sur la leçon et les passages des documents |
| `profile/` | Suggestions relues par l'IA (`jobs.py`, en arrière-plan), confiance par domaine, mémoire (`memory.py`, seule partie utilisée par `courses/`), bilan de progression, leçons adaptées à un compte |
| `usage/` | Coût des IA : relevé des jetons de chaque appel (`meter.py` : les fournisseurs signalent, `LabeledProvider` enregistre dans `ai_usage` avec le cours, le niveau et l'usage posés par les services), tarifs intégrés et saisis (`pricing.py`, table `ai_prices`), synthèse et estimation avant création (`service.py`), routes `/api/usage` |
| `learning/` | Mécaniques d'apprentissage : règles pures (`rules.py` : XP, série et gels, révision des erreurs, maîtrise, badges), XP par jour local, badges, carnet d'erreurs (copie de l'exercice raté), maîtrise par notion (`service.py`) ; appelé par `courses/routes.py` après chaque étape terminée ; routes `/api/learning`, `/api/mistakes` ; carte du savoir (`knowledge_map.py`, `/api/map`) |
| `culture/` | Culture générale (voir `docs/CULTURE.md`) : thèmes, règles pures (`rules.py`), écriture et relecture d'un lot de questions par l'IA (`generate.py`), banque commune, parties, réponses corrigées par le serveur, défi du jour, révisions, signalements (`service.py`) ; XP via `learning.service.grant` ; routes `/api/culture` |
| `claude_app/` | Écrire un cours depuis l'app d'IA de l'élève : Claude, Codex, Gemini… (CLA-*). `apps.py` : quelle app demande (enregistrement signé dans le `client_id`, rien en base ; nom tiré de l'adresse de retour). `oauth.py` : autorisation (code + PKCE), code envoyé seulement à une adresse annoncée, empreintes des jetons (table `claude_grants`). `routes.py` : découverte, jetons, serveur MCP sans session (`/api/mcp`, jeton obligatoire, jamais le cookie) et routes du site (`/api/claude`, `/api/courses/{id}/claude`). `tools.py` : outils vus par Claude. `desk.py` : `DeskProvider`, un fournisseur d'IA qui n'appelle personne ; il pose la consigne et attend que Claude la rende, donc plan, leçons, contrôles et relecture sont ceux de `courses/`. `writing.py` : quoi écrire, dans quel ordre. État en mémoire (un seul processus) |
| `rooms/` | Salons de quiz entre amis (SAL-*, voir `docs/CULTURE.md`) : règles pures (`rules.py` : code, points, durées), joueurs, invitations et déroulé (`service.py`), IA des joueurs à tour de rôle (`writing.py`, sur `ai/pool.py`) (tables `quiz_rooms`, `quiz_room_players`, `quiz_room_invites`). Pas de WebSocket : chaque navigateur relit l'état toutes les secondes, et c'est cette lecture qui fait avancer la partie (salon verrouillé en base). Questions, réponses et « À revoir » passent par `culture/service.py` (une partie de culture G par joueur, `kind = "room"`) ; routes `/api/rooms`, `/api/players` |
| `friends/` | Amis et classements entre amis (AMI-*) : règles pures (`rules.py` : raisons d'XP de chaque classement, périodes, places), demandes et lectures (`service.py`, table `friendships`, une ligne par paire de comptes). Les classements se calculent à la lecture depuis `xp_events` (et `trivia_quizzes` pour le défi du jour) ; niveau et série viennent de `learning/service.standings`. Seuls sont lus les amis acceptés et, pour le classement du site, les comptes avec `users.public_ranking`. Une nouvelle raison d'XP doit être rangée dans `rules.REASONS` (un test le vérifie) ; routes `/api/friends`, `/api/leaderboard` |
| `cards/` | Cartes de mémorisation (M10) : règles de répétition espacée (`rules.py`, fonctions pures), paquets, séances et révisions par compte (`service.py`, tables `flashcards`, `flashcard_states`), cartes écrites par l'IA en arrière-plan (`generate.py`) ; routes `/api/cards`, `/api/courses/{id}/cards…` ; XP via `learning.service.add_xp` |
| `coach/` | Révision menée par l'assistant (ASR-*) : séances et tours en base, consigne avec plan, maîtrise, profil, contenu des leçons et résultats ; blocs validés par le schéma commun ; phases « faire le point » puis révision suivant un plan ; `extras.py` : fiche de révision, mini cours et course contre la montre ; IA choisie par `ai/routes.use_provider` (séance, Réglages, IA principale) |
| `exercises/` | Aide aux exercices (EXE-*) : exercices d'un cours, dossier de fichiers (sujet partagé avec le cours, travail à l'élève), avancement, discussion avec l'assistant (`assistant.py`, conseil d'abord, solution seulement sur demande), outils fixes en processus jetable (`sql_runner.py` via `workshop/sandbox.run_isolated`), partage à part ; `context.py` donne les exercices au tuteur et à la révision comme contexte facultatif |
| `assistant/` | Assistant global : profil, progression et suggestions du compte dans la consigne ; conversation et notes retenues en base |

Règle de couches : routes → services → (db, ai). Les fournisseurs IA ne connaissent pas les routes ; les routes n'appellent pas un fournisseur directement.

## Contenu des leçons
Une leçon est une liste de **blocs** JSON typés (`text`, `math`, `function_plot`, `quiz`, `ordering`…), décrits par un schéma Pydantic côté backend et un type TypeScript côté front. L'IA remplit ce schéma ; la sortie est validée avant d'être enregistrée. Le front a un composant par type de bloc.

Blocs du jalon 2 :
- `scene3d` : objets simples dont position / rotation / échelle sont des expressions math.js des curseurs et du temps `t`, rendus avec three.js (chargé à la demande) ; `surfaces` : reliefs y = f(x, z) dessinés avec une maille.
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

## Profil d'apprenant
- **Mémoire** (`memory_notes`) : `user_id` vide = commune à tous ; sinon propre à un compte. Types : `preference`, `skill`, `difficulty` (le compte, l'assistant ou une suggestion pédagogique acceptée), `content` (correction acceptée, avec son domaine), `pedagogy` (bonne pratique commune).
- **Suggestions** (`suggestions`) : relues par l'IA de revue du compte qui les envoie (sinon son IA principale). Verdict, domaine (l'IA réutilise les domaines connus), raison, note à retenir, « générale ou personnelle ».
- **Suggestion → leçon** (`profile/apply.py`) : acceptée sur une leçon de son propre cours, l'IA renvoie seulement les blocs à changer ; état dans `suggestions.apply_status`.
- **Confiance** : (points + 1) / (relues + 2) par domaine, sur les seules suggestions de contenu (acceptée 1, en partie 0,5, refusée 0). Inconnu : 0,5.
- **Vers la mémoire commune** : bonne pratique pédagogique jugée générale ; correction de contenu acceptée, générale, venant d'un compte avec au moins 3 suggestions relues et une confiance ≥ 0,7 dans ce domaine.
- **Dans les générations** : `memory.memory_prompt` ajoute à la consigne les bonnes pratiques communes, la mémoire de l'auteur du cours, les corrections dont le domaine partage un mot avec le sujet, et les remarques acceptées sur la leçon réécrite. Le tout est présenté à l'IA comme des données.
- **Leçon adaptée** (`lesson_adaptations`) : une par compte et par leçon, effacée quand l'auteur réécrit la leçon.
