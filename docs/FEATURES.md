# Checklist des fonctionnalités

État : ✅ Fait (prouvé dans STATUS.md) · 🟡 Partiel · ⬜ Absent

## APP : socle
| ID | Fonctionnalité | Jalon | État |
|---|---|---|---|
| APP-01 | API FastAPI avec `/api/health` (API + base) | 0 | ✅ |
| APP-02 | Front Next.js affichant l'état du système | 0 | ✅ |
| APP-03 | PostgreSQL + pgvector via Docker Compose | 0 | ✅ |
| APP-04 | CI (lint, typage, tests, build) | 0 | ✅ |
| APP-05 | Migrations de base (Alembic) | 1 | ✅ |

## IA : fournisseurs
| ID | Fonctionnalité | Jalon | État |
|---|---|---|---|
| IA-01 | Fournisseur Claude (Agent SDK, token d'abonnement) | 1 | 🟡 |
| IA-02 | Fournisseur Gemini | 1 | 🟡 |
| IA-03 | Choix du fournisseur dans les réglages | 1 | ✅ |
| IA-04 | Sortie structurée validée (schéma des blocs), nouvel essai si invalide | 1 | ✅ |

## CRS : cours
| ID | Fonctionnalité | Jalon | État |
|---|---|---|---|
| CRS-01 | Créer un cours depuis un sujet + niveau | 1 | ✅ |
| CRS-02 | Plan généré : modules → leçons, objectifs, prérequis | 1 | ✅ |
| CRS-03 | Leçon générée en blocs | 1 | ✅ |
| CRS-04 | Liste des cours, reprise où on s'est arrêté | 1 | ✅ |
| CRS-05 | Progression par leçon et par cours | 1 | ✅ |

## BLK : blocs interactifs
| ID | Bloc | Jalon | État |
|---|---|---|---|
| BLK-01 | Texte riche (Markdown) | 1 | ✅ |
| BLK-02 | Formules (KaTeX) | 1 | ✅ |
| BLK-03 | Graphique de fonction avec curseurs | 1 | ✅ |
| BLK-04 | QCM avec explication | 1 | ✅ |
| BLK-05 | Glisser-déposer / remettre dans l'ordre | 1 | ✅ |
| BLK-06 | Texte à trous / réponse numérique | 1 | ✅ |
| BLK-07 | Schéma (Mermaid) | 1 | ✅ |
| BLK-08 | Scène 3D manipulable (three.js) | 2 | ✅ |
| BLK-09 | Simulations paramétrables (équations différentielles intégrées en RK4 : pendule, ressort, circuit RC…) | 2 | ✅ |
| BLK-10 | Mini-jeu généré par l'IA en bac à sable (iframe isolée) | 2 | ✅ |

## DOC : documents et chat
| ID | Fonctionnalité | Jalon | État |
|---|---|---|---|
| DOC-01 | Import PDF / DOCX / TXT / MD | 3 | ✅ |
| DOC-02 | Découpage en passages + recherche plein texte (BM25) | 3 | ✅ |
| DOC-03 | Cours générés depuis ses documents | 3 | ✅ |
| DOC-04 | Chatbot contextuel avec sources citées | 3 | ✅ |
| DOC-05 | Recherche par le sens (embeddings / pgvector) | plus tard | ⬜ |
| DOC-06 | PDF scannés (reconnaissance de texte) | plus tard | ⬜ |

## DEP : déploiement
| ID | Fonctionnalité | Jalon | État |
|---|---|---|---|
| DEP-01 | nginx en reverse proxy HTTPS (certificat d'origine Cloudflare), seul service exposé | 4 | ✅ |
| DEP-02 | Script d'installation interactif : domaine remplacé dans les fichiers, chemins des certificats vérifiés, secrets générés | 4 | ✅ |
| DEP-03 | Accès protégé par identifiant / mot de passe | 4 | ✅ |
| DEP-04 | Vraie IP des visiteurs derrière Cloudflare | 4 | ✅ |
| DEP-05 | Intégration au nginx déjà installé sur le serveur (autres sites intacts) | 5 | ✅ |

## ACC : comptes
| ID | Fonctionnalité | Jalon | État |
|---|---|---|---|
| ACC-01 | Inscription ouverte (réglable), connexion, déconnexion, sessions | 5 | ✅ |
| ACC-02 | Cours, leçons, progression, documents et tuteur propres à chaque compte | 5 | ✅ |
| ACC-03 | Clés d'IA de chaque compte (Anthropic, Gemini), chiffrées, masquées | 5 | ✅ |
| ACC-04 | Abonnement Claude et clés du serveur réservés à l'administrateur | 5 | ✅ |
| ACC-05 | Pages connexion / inscription, réglages des clés | 5 | ✅ |
| ACC-06 | Mot de passe oublié (e-mail) | plus tard | ⬜ |
