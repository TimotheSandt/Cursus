# Checklist des fonctionnalités

État : ✅ Fait (prouvé dans STATUS.md) · 🟡 Partiel · ⬜ Absent

## APP : socle

| ID     | Fonctionnalité                              | Jalon | État |
| ------ | ------------------------------------------- | ----- | ---- |
| APP-01 | API FastAPI avec `/api/health` (API + base) | 0     | ✅   |
| APP-02 | Front Next.js affichant l'état du système   | 0     | ✅   |
| APP-03 | PostgreSQL + pgvector via Docker Compose    | 0     | ✅   |
| APP-04 | CI (lint, typage, tests, build)             | 0     | ✅   |
| APP-05 | Migrations de base (Alembic)                | 1     | ✅   |

## IA : fournisseurs

| ID    | Fonctionnalité                                                         | Jalon | État |
| ----- | ---------------------------------------------------------------------- | ----- | ---- |
| IA-01 | Fournisseur Claude (Agent SDK, token d'abonnement)                     | 1     | 🟡   |
| IA-02 | Fournisseur Gemini                                                     | 1     | 🟡   |
| IA-03 | Choix du fournisseur dans les réglages                                 | 1     | ✅   |
| IA-04 | Sortie structurée validée (schéma des blocs), nouvel essai si invalide | 1     | ✅   |

## CRS : cours

| ID     | Fonctionnalité                                                                                                                                                                                                                                                                                                             | Jalon | État |
| ------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----- | ---- |
| CRS-01 | Créer un cours depuis un sujet + niveau                                                                                                                                                                                                                                                                                    | 1     | ✅   |
| CRS-02 | Plan généré : modules → leçons, objectifs, prérequis                                                                                                                                                                                                                                                                       | 1     | ✅   |
| CRS-03 | Leçon générée en blocs                                                                                                                                                                                                                                                                                                     | 1     | ✅   |
| CRS-04 | Liste des cours, reprise où on s'est arrêté                                                                                                                                                                                                                                                                                | 1     | ✅   |
| CRS-05 | Progression par leçon et par cours                                                                                                                                                                                                                                                                                         | 1     | ✅   |
| CRS-06 | Forme « cours » à la création : un seul niveau, en chapitres comme un cours classique (au lieu du parcours débutant → expert), complétable par de nouveaux chapitres (« Ajouter un chapitre »)                                                                                                                             | —     | ✅   |
| CRS-08 | Mini-niveaux d'un cours en chapitres : chaque chapitre est rangé en « Bases », « Cœur du cours » ou « Approfondi » (titres sur le chemin)                                                                                                                                                                                  | —     | ✅   |
| CRS-09 | Partie « Pour aller plus loin » d'un cours en chapitres : 1 à 3 sujets hors du cours proposés au découpage, facultatifs (ne comptent pas pour finir le cours), préparés quand l'élève les ouvre ; « Ajouter un chapitre » peut aussi en ajouter un                                                                         | —     | ✅   |
| CRS-10 | Cours en chapitres tiré de plusieurs documents : chaque document garde ses propres chapitres, dans l'ordre des documents                                                                                                                                                                                                   | —     | ✅   |
| CRS-07 | Idées de sujets de la page de création tirées des cours faits / en cours : 2 proches, 1 un peu à côté, 1 très à côté (« D'autres idées ») ; liste de départ sans cours ni IA                                                                                                                                               | —     | ✅   |
| CRS-11 | Les modules se connaissent : le plan d'un niveau voit les modules et leçons déjà prévus ailleurs, et chaque leçon reçoit la carte du cours (autres modules de son niveau et des autres, essentiel des leçons déjà écrites) pour ne pas réexpliquer ; un rappel bref reste permis quand il aide à apprendre, sans en abuser | —     | ✅   |

## BLK : blocs interactifs

| ID     | Bloc                                                                                                   | Jalon | État |
| ------ | ------------------------------------------------------------------------------------------------------ | ----- | ---- |
| BLK-01 | Texte riche (Markdown)                                                                                 | 1     | ✅   |
| BLK-02 | Formules (KaTeX)                                                                                       | 1     | ✅   |
| BLK-03 | Graphique de fonction avec curseurs                                                                    | 1     | ✅   |
| BLK-04 | QCM avec explication                                                                                   | 1     | ✅   |
| BLK-05 | Glisser-déposer / remettre dans l'ordre                                                                | 1     | ✅   |
| BLK-06 | Texte à trous / réponse numérique                                                                      | 1     | ✅   |
| BLK-07 | Schéma (Mermaid)                                                                                       | 1     | ✅   |
| BLK-08 | Scène 3D manipulable (three.js)                                                                        | 2     | ✅   |
| BLK-09 | Simulations paramétrables (équations différentielles intégrées en RK4 : pendule, ressort, circuit RC…) | 2     | ✅   |
| BLK-10 | Mini-jeu généré par l'IA en bac à sable (iframe isolée)                                                | 2     | ✅   |

## DOC : documents et chat

| ID     | Fonctionnalité                                                                                                                                         | Jalon     | État |
| ------ | ------------------------------------------------------------------------------------------------------------------------------------------------------ | --------- | ---- |
| DOC-01 | Import PDF / DOCX / TXT / MD                                                                                                                           | 3         | ✅   |
| DOC-02 | Découpage en passages + recherche plein texte (BM25)                                                                                                   | 3         | ✅   |
| DOC-03 | Cours générés depuis ses documents                                                                                                                     | 3         | ✅   |
| DOC-04 | Chatbot contextuel avec sources citées                                                                                                                 | 3         | ✅   |
| DOC-05 | Recherche par le sens (embeddings / pgvector)                                                                                                          | plus tard | ⬜   |
| DOC-06 | PDF scannés (reconnaissance de texte)                                                                                                                  | plus tard | ⬜   |
| DOC-07 | Document depuis l'adresse d'une page web (ou d'un PDF en ligne), utilisable pour un cours et le tuteur                                                 | 3         | ✅   |
| DOC-08 | Glisser-déposer des fichiers dans la création d'un cours (importés et cochés) et dans « Mes documents », avec une zone qui s'allume pendant le glisser | 3         | ✅   |

## DEP : déploiement

| ID     | Fonctionnalité                                                                                                           | Jalon | État |
| ------ | ------------------------------------------------------------------------------------------------------------------------ | ----- | ---- |
| DEP-01 | nginx en reverse proxy HTTPS (certificat d'origine Cloudflare), seul service exposé                                      | 4     | ✅   |
| DEP-02 | Script d'installation interactif : domaine remplacé dans les fichiers, chemins des certificats vérifiés, secrets générés | 4     | ✅   |
| DEP-03 | Accès protégé par identifiant / mot de passe                                                                             | 4     | ✅   |
| DEP-04 | Vraie IP des visiteurs derrière Cloudflare                                                                               | 4     | ✅   |
| DEP-05 | Intégration au nginx déjà installé sur le serveur (autres sites intacts)                                                 | 5     | ✅   |
| DEP-06 | Mise à jour sans questions (`deploy/update.sh`)                                                                          | 6     | ✅   |
| DEP-07 | Images publiées sur un registre par la CI ; le serveur télécharge la version voulue                                      | 9     | ✅   |
| DEP-08 | Serveur sans le dépôt : fichiers de déploiement seuls, tirés de l'image `deploy`                                         | 9     | ✅   |
| DEP-09 | Instance de staging sur le même serveur (nom d'instance : base, conteneurs, site nginx séparés)                          | 9     | ✅   |
| DEP-11 | Copie des données de la prod dans la staging (`deploy/copie-prod.sh`), prod seulement lue                                | 9     | ✅   |

## ACC : comptes

| ID     | Fonctionnalité                                                                       | Jalon     | État |
| ------ | ------------------------------------------------------------------------------------ | --------- | ---- |
| ACC-01 | Inscription ouverte (réglable), connexion, déconnexion, sessions                     | 5         | ✅   |
| ACC-02 | Cours, leçons, progression, documents et tuteur propres à chaque compte              | 5         | ✅   |
| ACC-03 | Clés d'IA de chaque compte, chiffrées, masquées (étendu par AIP-*)                   | 5         | ✅   |
| ACC-04 | Abonnement Claude réservé à l'administrateur (voir AIP-02 : plus de clés du serveur) | 5         | ✅   |
| ACC-05 | Pages connexion / inscription, réglages des clés                                     | 5         | ✅   |
| ACC-06 | Mot de passe oublié (e-mail)                                                         | plus tard | ⬜   |

## Fournisseurs d'IA par compte (jalon 6)

| ID     | Fonctionnalité                                                                                             | Jalon | État |
| ------ | ---------------------------------------------------------------------------------------------------------- | ----- | ---- |
| AIP-01 | Connexions d'IA par compte : modèle, adresse, secret chiffré ; plus rien dans `.env` ni dans `install.sh`  | 6     | ✅   |
| AIP-02 | Abonnement Claude (`claude setup-token`) proposé au seul administrateur (règles d'Anthropic)               | 6     | ✅   |
| AIP-03 | OpenAI, Mistral, OpenRouter et tout service compatible OpenAI (sortie JSON par schéma, repli en mode JSON) | 6     | ✅   |
| AIP-04 | Ollama sur l'ordinateur de l'utilisateur via un tunnel https (API native, jeton facultatif)                | 6     | ✅   |
| AIP-05 | Adresses saisies par les utilisateurs limitées au https public (pas d'accès au réseau du serveur)          | 6     | ✅   |
| AIP-06 | Bouton « Tester » : vraie petite requête au fournisseur                                                    | 6     | ✅   |

## IA par rôle (jalon 13)

| ID     | Fonctionnalité                                                                                                                                                                                                                                      | Jalon | État |
| ------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----- | ---- |
| AIP-07 | Plusieurs connexions chez un même fournisseur (nom libre), plusieurs modèles avec la même clé                                                                                                                                                       | 13    | ✅   |
| AIP-08 | IA par rôle : principale (plan, examen, tuteur, toujours), économique facultative (leçons et tests des modules simples, seuil de niveau réglable) ; modèle choisi par rôle ; IA qui a écrit chaque leçon affichée                                   | 13    | ✅   |
| AIP-09 | IA de revue facultative : relit chaque leçon (automatiquement ou à la demande), signale les problèmes par bloc, fait des suggestions et propose des idées d'exercices ; réécriture de la leçon qui en tient compte ; visible par l'auteur seulement | 13    | ✅   |
| AIP-10 | IA économique : plage de niveaux « de … à … » ; l'IA principale peut lui confier des modules jugés simples (jamais l'expert hors plage) ; délégation désactivable                                                                                   | 13    | ✅   |
| AIP-11 | Boucle de revue : le rapport va à l'IA qui a écrit la leçon, qui applique les remarques qu'elle juge justes, puis nouvelle relecture ; nombre d'allers-retours réglable (0 à 5)                                                                     | 13    | ✅   |
| AIP-12 | Paramètres avancés à la création d'un cours : IA et modèles par rôle, IA économique ou revue coupées, plage, délégation, relecture automatique, allers-retours                                                                                      | 13    | ✅   |
| AIP-13 | Réécriture d'une leçon : scores des lecteurs gardés ; leçon marquée « mise à jour » (à refaire) si le changement est important (réécrite de zéro, verdict « à réécrire » ou problème grave)                                                         | 13    | ✅   |
| AIP-14 | Modèles proposés à la saisie : modèles connus de chaque fournisseur, et liste réelle demandée au fournisseur avec la clé de la connexion (bouton « Modèles du fournisseur »)                                                                        | 13    | ✅   |

## Niveaux, tests et génération complète (jalon 7)

| ID     | Fonctionnalité                                                                                                                                                                                      | Jalon | État |
| ------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----- | ---- |
| LVL-01 | Plage de niveaux à la création : de (débutant, intermédiaire, avancé, expert) à (idem), ex. « débutant → avancé » ; depuis le jalon 11, débutant → expert par défaut, une étape par niveau (NIV-01) | 7     | ✅   |
| LVL-02 | Niveau expert (contenu, exigences et exercices adaptés)                                                                                                                                             | 7     | ✅   |
| TST-01 | Test de fin de module (questions notées, score, corrigé expliqué)                                                                                                                                   | 7     | ✅   |
| TST-02 | Examen déblocable une fois les modules faits ; depuis le jalon 11, un examen par niveau (NIV-01) au lieu d'un examen final du cours                                                                 | 7     | ✅   |
| GEN-01 | Option « générer le cours en entier » : toutes les leçons et tests en arrière-plan                                                                                                                  | 7     | ✅   |
| GEN-02 | Suivi de la génération (avancement, reprise après erreur) sans requête longue (évite la coupure Cloudflare à 100 s)                                                                                 | 7     | ✅   |

## Partage et publication (jalon 8)

| ID     | Fonctionnalité                                                                                                                                                                                                                                      | Jalon | État |
| ------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----- | ---- |
| SHR-01 | Partage par lien (compte requis, lien renouvelable ou désactivable)                                                                                                                                                                                 | 8     | ✅   |
| SHR-02 | Partage avec des comptes précis                                                                                                                                                                                                                     | 8     | ✅   |
| SHR-03 | Progression propre à chaque lecteur d'un cours partagé ou public                                                                                                                                                                                    | 8     | ✅   |
| PUB-01 | Publier un cours dans le catalogue public, seulement s'il est généré en entier                                                                                                                                                                      | 8     | ✅   |
| PUB-02 | Refus de publication pour un sujet trop spécifique, sur une personne ou avec des infos personnelles (vérification par l'IA + règles simples) ; le partage par lien reste possible                                                                   | 8     | ✅   |
| PUB-03 | Avant de créer un cours, recherche d'un cours public sur le même sujet, proposé à la place                                                                                                                                                          | 8     | ✅   |
| PUB-04 | Catalogue public : recherche, niveaux, aperçu                                                                                                                                                                                                       | 8     | ✅   |
| PUB-05 | Publication seulement si l'auteur a fait tout son cours : leçons, tests et examens de chaque branche (pas les résumés express) ; une étape mise à jour depuis est à refaire ; compteur d'étapes restantes dans « Partager » (demande du 2026-12-19) | 8     | ✅   |

## Papiers scientifiques (jalon 10)

Demande de Timothe (2026-12-17) : sources scientifiques, lectures proposées, tuteur qui suggère des papiers, cours appuyés sur des papiers surtout à partir du niveau avancé.

| ID     | Fonctionnalité                                                                                                                                                                                                                                                                                                                 | Jalon | État |
| ------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ----- | ---- |
| PAP-01 | Recherche de vrais papiers (Semantic Scholar, repli arXiv) : titre, auteurs, année, résumé, lien, PDF libre ; jamais inventés par l'IA                                                                                                                                                                                         | 10    | ✅   |
| PAP-02 | « Pour aller plus loin » : 2 à 3 papiers choisis pour une leçon, adaptés au niveau (synthèses pour débuter, recherche primaire ensuite), avec la raison                                                                                                                                                                        | 10    | ✅   |
| PAP-03 | Tuteur : propose des papiers quand l'élève en demande ou quand un papier aide vraiment                                                                                                                                                                                                                                         | 10    | ✅   |
| PAP-04 | Cours appuyé sur des papiers (option à la création, cochée par défaut dès « avancé ») : plan et leçons s'appuient sur leurs résumés et les citent                                                                                                                                                                              | 10    | ✅   |
| SRC-01 | Page du cours : section « Sources et papiers scientifiques » qui réunit papiers du cours, documents et pages web importés, papiers cités et lectures proposées dans les leçons ; les plus importantes d'abord, les autres derrière un bandeau qui s'ouvre et se ferme quand il y en a beaucoup (demande du 2026-12-18)         | 10    | ✅   |
| SRC-02 | Classement par l'IA, automatique quand de nouvelles sources arrivent (papiers choisis, fin de génération, lectures proposées ; demande du 2026-12-18 soir) et à la demande de l'auteur : sources « essentielles » et « pépites » (intéressantes même si moins importantes), avec la raison ; seulement des sources de la liste | 10    | ✅   |

## Niveaux séparés (jalon 11)

Demande de Timothe (2026-12-17) : chaque cours va de débutant à expert par défaut, niveaux bien séparés, génération par niveau, résumé rapide d'un niveau. Remplace la plage de niveaux du jalon 7 (LVL-01).

| ID     | Fonctionnalité                                                                                                                                                                                                           | Jalon | État |
| ------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ----- | ---- |
| NIV-01 | Cours en parties séparées par niveau (débutant → expert par défaut), chacune complète : modules, tests, examen de niveau ; étapes intermédiaires si le sujet le demande                                                  | 11    | ✅   |
| NIV-02 | Génération par niveau (« Générer tout ce niveau ») et bouton pour générer le cours entier                                                                                                                                | 11    | ✅   |
| NIV-03 | Résumé express d'un niveau (fiche de rappel + petit test) ; réussi, il valide le niveau                                                                                                                                  | 11    | ✅   |
| NIV-04 | On avance dans l'ordre : leçon après leçon, section après section, niveau (ou chapitre) après niveau validé ; une étape déjà faite reste ouverte ; la raison du verrou est affichée (demande de Timothe 2026-12-19)      | 11    | ✅   |
| NIV-05 | Le test d'une section, ouvert dès qu'on arrive à la section, la valide s'il est réussi (70 %) : la section suivante s'ouvre sans faire ses leçons                                                                        | 11    | ✅   |
| NIV-06 | L'examen d'un niveau permet de le passer directement : il s'ouvre quand le tronc commun et une branche sont faits, ou dès que le résumé express a été vu (minimum pour sauter des parties) ; réussi, il valide le niveau | 11    | ✅   |

## Cadrage du cours (jalon 12)

Demande de Timothe (2026-12-17) : discuter avant la création, surtout pour un sujet large.

| ID     | Fonctionnalité                                                                                                                                                                                                                                                                                                                                             | Jalon | État |
| ------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----- | ---- |
| CAD-01 | Discussion facultative avec l'IA avant de créer un cours : questions sur le but, ce que l'élève sait déjà, ce qu'il veut (ou pas) voir                                                                                                                                                                                                                     | 12    | ✅   |
| CAD-02 | Résumé du cadrage, modifiable, transmis au plan et aux leçons                                                                                                                                                                                                                                                                                              | 12    | ✅   |
| CAD-03 | Réorienter un cours qui ne plaît pas : discussion avec l'IA (qui voit le plan actuel), nouvelles attentes et niveaux modifiables, puis nouveau plan et nouvelles leçons ; seulement avant la publication (demande du 2026-12-19)                                                                                                                           | 12    | ✅   |
| CAD-05 | La discussion avec l'IA (avant la création et pour réorienter) lit les sources fournies (documents importés, pages web, papiers déjà trouvés pour le cours) : ses questions partent de leur contenu, sans supposer de connaissances qu'elles n'exigent pas (demande du 2026-12-19)                                                                         | 12    | ✅   |
| CAD-04 | Garder des parties en réorientant : l'IA qui refait le cours choisit les modules déjà écrits qui servent encore la nouvelle direction ; ils restent tels quels (leçons, tests, progression), replacés dans le niveau du nouveau plan le plus proche (cours en chapitres : chapitre de même rang), et l'IA planifie le reste autour (demande du 2026-12-19) | 12    | ✅   |

## Profil d'apprenant

| ID     | Fonctionnalité                                                                                                                                                                                                                                                   | Jalon  | État |
| ------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------ | ---- |
| PRF-01 | Suggestions de l'élève sur une leçon ou en général : sur le contenu (erreur, oubli) ou sur la pédagogie (façon d'apprendre, idée d'exercice), relues par l'IA (acceptée, en partie, refusée, avec la raison)                                                     | profil | ✅   |
| PRF-02 | Confiance par compte et par domaine, tirée de l'historique des verdicts sur le contenu ; donnée à l'IA qui relit (pèse sur les points incertains, jamais contre un fait établi) ; compte peu pour la pédagogie                                                   | profil | ✅   |
| PRF-03 | Mémoire par compte (préférences, compétences, difficultés, corrections acceptées) et mémoire commune (bonnes pratiques générales, corrections venues de comptes fiables), visible et modifiable dans le profil ; mémoire commune nettoyable par l'administrateur | profil | ✅   |
| PRF-04 | Les prochains cours (plan, leçons, tests, examen) tiennent compte de la mémoire de l'auteur, de la mémoire commune et des remarques validées sur la leçon réécrite                                                                                               | profil | ✅   |
| PRF-05 | « Adapter pour moi » : l'IA réécrit une leçon selon le profil et la demande du compte, sans toucher l'original ; bascule original / ma version ; score accepté sur l'une ou l'autre                                                                              | profil | ✅   |
| PRF-06 | Assistant global : connaît profil, cours, scores et suggestions ; bilan, difficultés, sujets à apprendre ensuite ; conversation gardée ; retient ce qu'il apprend de durable (visible dans le profil)                                                            | profil | ✅   |
| PRF-07 | Page Profil : mémoire, progression par cours, confiance par domaine, historique des suggestions                                                                                                                                                                  | profil | ✅   |

## Coûts des IA

| ID     | Fonctionnalité                                                                                                                                                                                                                                                                   | Jalon | État |
| ------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----- | ---- |
| CST-01 | Jetons lus et écrits de chaque appel d'IA enregistrés (Claude, Gemini, OpenAI et compatibles, OpenRouter, Ollama), avec le coût (donné par le fournisseur ou calculé au tarif du modèle), le cours, le niveau et l'usage (plan, leçon, test, examen, résumé, relecture, tuteur…) | coûts | ✅   |
| CST-02 | Page Coûts : total (dépensé, inclus dans l'abonnement, appels, jetons), par jour, par fournisseur et modèle, par cours et niveau, par usage, sur 7 jours, 30 jours ou tout                                                                                                       | coûts | ✅   |
| CST-03 | Estimation du coût d'un cours avant sa création (plans tout de suite, cours complet), par IA du compte (principale, économique, revue), d'après l'historique du compte ou des valeurs par défaut                                                                                 | coûts | ✅   |
| CST-04 | Tarifs intégrés des principaux modèles et tarifs saisis par le compte (modèle inconnu, prix changé), pris en compte dans l'historique                                                                                                                                            | coûts | ✅   |
| CST-05 | Estimation de l'impact carbone (énergie et g CO2e) de chaque appel, sur la page Coûts (total, fournisseur, modèle, cours, niveau, usage) et dans l'estimation avant création, avec la méthode et ses sources affichées                                                           | coûts | ✅   |

## Refonte de l'interface (style « Carnet lumineux »)

Maquettes M00 à M17 du canevas « Cursus — directions artistiques », validées par Timothe le 2026-12-18.

| ID    | Fonctionnalité                                                                                                                                                                                                                                                                         | Jalon      | État |
| ----- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------- | ---- |
| UI-01 | Système visuel (M00) : papier, encre, rouille, mousse, sarcelle, soleil ; Fraunces, Newsreader, Plus Jakarta Sans, Caveat, JetBrains Mono ; boutons en relief, puces, étiquettes, tampons ; carnet de nuit si le système est en sombre ; animations coupées si « animations réduites » | refonte-ui | ✅   |
| UI-02 | Création d'un cours sur sa propre page `/nouveau` (M04) ; bouton « + Nouveau cours » sur l'accueil                                                                                                                                                                                     | refonte-ui | ✅   |
| UI-03 | Chemin visible du cours et de chaque niveau (M05) : nœuds en zigzag, ligne ondulée pleine jusqu'à l'étape en cours puis en pointillés ondulés ; nœud en cours qui respire ; tests en carré arrondi, résumé express en coffre                                                           | refonte-ui | ✅   |
| UI-04 | Barre du haut (M02) : marque, navigation, avatar vers le profil                                                                                                                                                                                                                        | refonte-ui | ✅   |
| UI-05 | Accueil (M02) : reprendre là où on en était, progression (cours, étapes, niveaux), mes cours avec barres                                                                                                                                                                               | refonte-ui | ✅   |
| UI-06 | Connexion (M01) : page en deux colonnes avec la carte du savoir                                                                                                                                                                                                                        | refonte-ui | ✅   |
| UI-07 | Leçon (M07, M08) : barre de leçon (quitter, fil d'Ariane), avancement en segments, retours « Juste » avec tampon et « Pas encore » sans punition, fin de leçon tamponnée                                                                                                               | refonte-ui | ✅   |
| UI-08 | XP, série de jours, objectif du jour, badges et tampons de récompense (M02, M12) : voir MEC-01 à 04 et MEC-07                                                                                                                                                                          | mecaniques | ✅   |
| UI-09 | Carte du savoir domaine › discipline › cours › notions (M03) et maîtrise par notion (M05) : voir MEC-05 et MEC-08                                                                                                                                                                      | mecaniques | ✅   |
| UI-10 | Branches du chemin (tronc commun puis spécialisations) (M05, voir MEC-09) ; pas de bouton « Générer cette branche » séparé                                                                                                                                                             | mecaniques | 🟨   |
| UI-11 | Carnet d'erreurs et révisions (M13, voir MEC-06) ; cartes de mémorisation (M10, voir MEM-*) en mode « Cartes » seulement                                                                                                                                                               | mecaniques | 🟨   |
| UI-12 | Écrans dédiés : exercice de code (M09), examen (M11), documents (M15), réglages (M16), partage (M17) au détail des maquettes                                                                                                                                                           | plus tard  | 🟨   |
| UI-13 | Menu allégé : entrées principales (Accueil, Carte, Révisions, Culture G depuis CUL-09, Catalogue) + « Nouveau cours » ; profil, assistant, documents, coûts, réglages et déconnexion dans le menu de l'avatar ; barre d'onglets en bas sur téléphone                                   | ux         | ✅   |
| UI-14 | Pages aérées et plus lisibles : petits textes agrandis, accueil en moins de cadres (« Aujourd'hui » en une carte, cours en cartes), outils secondaires de la leçon regroupés sous la leçon, sections des réglages, du profil et des coûts séparées par un trait et un vrai titre       | ux         | ✅   |
| UI-15 | Notions lisibles (carte du savoir, cours, niveau) : barre de maîtrise en segments, pastille de couleur par notion, liste repliée au-delà de 5 ou 6 notions ; renvois [S1] retirés des notions ; titres et liens lisibles en mode sombre                                                | ux         | ✅   |
| UI-16 | Bouton d'assistant en bas à droite sur toutes les pages : assistant global hors d'un cours ; dans un cours (page, niveaux, leçons) une discussion séparée, propre au cours, gardée d'une visite à l'autre                                                                              | ux         | ✅   |
| UI-17 | Création de cours allégée : sujet et niveaux visibles, sources et options repliées sous « Options » avec un résumé ; documents déjà utilisés par un autre cours cachés (réutilisables sur demande)                                                                                     | ux         | ✅   |
| UI-18 | Retour sur une page déjà ouverte (Next la garde cachée) : boutons « Préparation… » / grisés remis à zéro et données rechargées sans actualiser (Culture G, fin de partie, nouveau cours)                                                                                               | ux         | ✅   |
| UI-19 | Avancement flottant en haut de la leçon : segments de la leçon et pastilles des étapes du module (titre, place « 2/3 », chaque pastille mène à son étape), toujours visibles en défilant                                                                                               | ux         | ✅   |

## Mécaniques d'apprentissage

Demandées par Timothe le 2026-12-17 (oui : retour vivant, série, XP, chemin visible avec branches, maîtrise par notion, revenir sur ses erreurs, badges ; non : chrono). Rien ne punit l'erreur.

| ID     | Fonctionnalité                                                                                                                                                                                                                                                                                                                   | Jalon      | État |
| ------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------- | ---- |
| MEC-01 | XP : étape terminée (10), exercice juste (5), sans faute (10), test/résumé/examen réussi (20), niveau validé (50), erreur revue (2) ou corrigée (10) ; une étape refaite ne rapporte que le score gagné et 5 XP une fois par jour                                                                                                | mecaniques | ✅   |
| MEC-10 | XP d'une étape multipliés par le niveau (débutant ×0,25, intermédiaire ×0,5, avancé ×1, expert ×2) et la difficulté du module donnée par l'IA (facile ×0,8, moyen ×1, difficile ×1,25 ; examen difficile) ; bonus de niveau validé ×niveau ; révisions d'erreurs et de cartes inchangées ; multiplicateur affiché en fin d'étape | mecaniques | ✅   |
| MEC-02 | Série de jours (au moins un gain d'XP dans la journée locale) ; un gel gagné tous les 7 jours d'affilée (2 au plus) protège un jour manqué                                                                                                                                                                                       | mecaniques | ✅   |
| MEC-03 | Objectif du jour en XP (50 par défaut, valeur libre de 1 à 100 000, raccourcis 20 à 1000) et fuseau horaire choisi en tapant une ville, même petite (Chicoutimi → America/Toronto, « même heure que Montréal ») dans Réglages                                                                                                    | mecaniques | ✅   |
| MEC-04 | Badges (16) : premières leçons, sans faute, séries, objectif, premier niveau, cours fini, erreurs corrigées, notions maîtrisées, 1 000 XP ; attribués aussi pour la progression d'avant                                                                                                                                          | mecaniques | ✅   |
| MEC-05 | Maîtrise par notion (à venir, découverte, compétent, maîtrisé) : notions de chaque leçon choisies par l'IA dans le plan, sinon devinées par les mots du titre ; affichée sur le cours, le niveau et en fin d'étape                                                                                                               | mecaniques | ✅   |
| MEC-06 | Carnet d'erreurs `/erreurs` : chaque exercice raté (avec la réponse donnée) revient le lendemain, puis 3 jours plus tard ; juste deux fois de suite, il est corrigé ; révision une par une, regroupement par notion (« pourquoi je me trompe »)                                                                                  | mecaniques | ✅   |
| MEC-07 | Récompenses de fin d'étape (M12) : XP détaillés, série, objectif, notions, nouveaux badges, erreurs ajoutées ; barre du haut (série, XP, objectif, erreurs à revoir) et cartes de l'accueil (M02)                                                                                                                                | mecaniques | ✅   |
| MEC-08 | Carte du savoir `/carte` domaine › discipline › cours › notions (M03) : domaine et discipline choisis par l'IA au découpage du cours, corrigeables par l'auteur ; cours publics de la discipline comptés                                                                                                                         | mecaniques | ✅   |
| MEC-09 | Branches du chemin (M05) : l'IA peut finir un niveau par 2 ou 3 spécialisations après le tronc commun ; on en suit une seule, puis l'examen s'ouvre ; une colonne par branche sur la page du niveau                                                                                                                              | mecaniques | ✅   |

## Culture générale

Demandée par Timothe le 2026-12-19 (« un truc pour la culture G », inspiré de QuipoQuiz). Conception : `docs/CULTURE.md`.

| ID     | Fonctionnalité                                                                                                                                                                                                                                                                      | Jalon   | État |
| ------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------- | ---- |
| CUL-01 | Parties de 10 questions (vrai ou faux et QCM à 4 choix), une à la fois, sans chrono ; corrigées par le serveur ; après chaque réponse : bonne réponse, explication « le saviez-vous ? » et part des joueurs qui ont trouvé                                                          | culture | ✅   |
| CUL-02 | Banque de questions commune à tous les comptes, écrite par l'IA du compte (économique, sinon principale) seulement quand il manque des questions jamais vues ; doublons écartés ; relecture par l'IA de revue qui écarte les questions douteuses                                    | culture | ✅   |
| CUL-03 | 10 thèmes + mélange, avec un niveau par thème (facile, moyen, difficile) qui monte à 8/10 et descend à 4/10                                                                                                                                                                         | culture | ✅   |
| CUL-04 | Quiz sur un sujet précis tapé par l'élève (sujet sur une personne privée refusé) ; « Quiz prêts » : sujets déjà écrits                                                                                                                                                              | culture | ✅   |
| CUL-05 | Défi du jour : les mêmes 10 questions pour tous, une partie qui compte, moyenne du jour et part des joueurs battus                                                                                                                                                                  | culture | ✅   |
| CUL-06 | À revoir : question ratée revient le lendemain puis 3 jours plus tard, acquise juste deux fois de suite                                                                                                                                                                             | culture | ✅   |
| CUL-07 | XP (5 par partie, 2 par bonne réponse, 5 sans faute, 10 pour le défi) dans la série et l'objectif du jour ; badges « Curieux » et « Encyclopédie »                                                                                                                                  | culture | ✅   |
| CUL-08 | « En faire un cours » après une réponse (création de cours avec le sujet rempli) ; « Signaler une erreur » (retirée pour tous à 2 comptes ou par l'administrateur)                                                                                                                  | culture | ✅   |
| CUL-09 | Entrée « Culture G » dans la navigation principale et carte sur l'accueil                                                                                                                                                                                                           | culture | ✅   |
| CUL-10 | Vérification de la réponse avant d'enregistrer une question : l'IA de revue (sinon celle qui écrit) répond sans voir la réponse enregistrée et lit l'explication ; gardée seulement si tout concorde ; questions déjà en banque vérifiées avant d'être servies, retirées si fausses | culture | ✅   |
| CUL-11 | Questions variées : surtout des QCM (date, lieu, personne, œuvre…), 3 à 4 vrai ou faux par lot avec au moins un piège faux, pas de vrai ou faux trop précis (écarté aussi à la vérification) ; « Le saviez-vous ? » jamais répété                                                   | culture | ✅   |

## Cartes de mémorisation (maquette M10)

Demandées par Timothe le 2026-12-19 (Quizlet parmi ses références « par cœur »). Pas de chrono.

| ID     | Fonctionnalité                                                                                                                                                                                                                                      | Jalon     | État |
| ------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------- | ---- |
| MEM-01 | Cartes recto-verso d'un cours (question, réponse, indice, notion, leçon d'origine) ; les cartes de l'auteur appartiennent au cours (vues par ses lecteurs), celles d'un lecteur lui restent                                                         | cartes    | ✅   |
| MEM-02 | L'IA économique (sinon la principale) écrit 3 à 8 cartes par leçon écrite qui n'en a pas encore, en arrière-plan, par paquets de 4 leçons ; erreur affichée, relance possible                                                                       | cartes    | ✅   |
| MEM-03 | Répétition espacée par compte (SM-2 simplifié) : « Je ne savais pas » → dans 1 min (revient dans la séance), « Hésitant » → demain ou un peu plus tard, « Je savais » → 4 jours puis × facilité ; maîtrisée à 21 jours ; 1 XP par carte et par jour | cartes    | ✅   |
| MEM-04 | Ajouter, modifier, supprimer ses cartes (l'auteur : celles du cours)                                                                                                                                                                                | cartes    | ✅   |
| MEM-05 | Paquet du cours `/courses/{id}/cartes` : séance (cartes dues puis 10 nouvelles), état du paquet (maîtrisées, en apprentissage, nouvelles), révisions des 7 prochains jours, liste des cartes                                                        | cartes    | ✅   |
| MEM-06 | Séance recto-verso : carte qui se retourne (clic, Espace), réponses au clavier (1, 2, 3) avec le délai sur chaque bouton, bilan de fin                                                                                                              | cartes    | ✅   |
| MEM-07 | Page `/cartes` (tous les paquets, cours sans cartes) sous « Révisions » ; cartes à revoir sur l'accueil ; lien depuis la page du cours                                                                                                              | cartes    | ✅   |
| MEM-08 | Autres modes de la maquette : Apprendre, Associer, Écrire, Test                                                                                                                                                                                     | plus tard | ⬜   |

## Plus tard

| ID     | Fonctionnalité                                                  | Jalon     | État |
| ------ | --------------------------------------------------------------- | --------- | ---- |
| REV-01 | Aide à la révision (répétition espacée sur les exercices ratés) | plus tard | ⬜   |
| REV-02 | Planning d'apprentissage / de révision                          | plus tard | ⬜   |
| PAY-01 | Options de paiement                                             | plus tard | ⬜   |
