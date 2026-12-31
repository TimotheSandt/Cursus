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
| CRS-06 | Forme « cours » à la création : un seul niveau, en chapitres comme un cours classique (au lieu du parcours débutant → expert), complété en lui ajoutant des documents (l'IA ajoute un chapitre, complète un chapitre ou retouche la structure ; plus de bouton « Ajouter un chapitre » depuis le 2026-12-21) ; depuis EXA-07, c'est aussi la forme pour réviser un examen (essentiel puis détails) | — | ✅ |
| CRS-08 | Mini-niveaux d'un cours en chapitres : chaque chapitre est rangé en « Bases », « Cœur du cours » ou « Approfondi » (titres sur le chemin) | — | ✅ |
| CRS-09 | Partie « Pour aller plus loin » d'un cours en chapitres : 1 à 3 sujets hors du cours proposés au découpage, facultatifs (ne comptent pas pour finir le cours), préparés quand l'élève les ouvre | — | ✅ |
| CRS-10 | Cours en chapitres tiré de plusieurs documents : chaque document garde ses propres chapitres, dans l'ordre des documents | — | ✅ |
| CRS-07 | Idées de sujets de la page de création tirées des cours faits / en cours : 2 proches, 1 un peu à côté, 1 très à côté (« D'autres idées ») ; liste de départ sans cours ni IA | — | ✅ |
| CRS-11 | Les modules se connaissent : le plan d'un niveau voit les modules et leçons déjà prévus ailleurs, et chaque leçon reçoit la carte du cours (autres modules de son niveau et des autres, essentiel des leçons déjà écrites) pour ne pas réexpliquer ; un rappel bref reste permis quand il aide à apprendre, sans en abuser | — | ✅ |
| CRS-12 | Garder une idée de cours pour plus tard (« Intéressant »), sans rien générer : étoile sur les idées de la page de création et sur le sujet tapé, étoile à côté de chaque cours proposé après une question de Culture G ; liste des idées gardées sur la page de création (clic = sujet choisi, ✕ = retirer), l'idée quitte la liste quand le cours est créé | — | ✅ |
| CRS-13 | Depuis la carte du savoir, « Créer un cours ici » (domaine, ou discipline d'un domaine) ouvre la création avec des idées de ce domaine / cette discipline, qui ne dépendent pas des cours ni du profil de l'élève (seuls les sujets qu'il a déjà sont écartés) ; « D'autres idées » ; liste de départ par domaine sans IA | — | ✅ |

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
| BLK-11 | QCM sans indice involontaire (leçons, tests, examens, résumés, Culture G) : bonne réponse pas plus souvent la plus longue ni la seule avec des parenthèses que le hasard (permis de temps en temps), pas de « toutes les réponses » (refusé à la validation, l'IA corrige ; question de Culture G écartée) ; consignes contre les autres biais (forme, nuances, mots de l'énoncé, distracteurs absurdes) ; relecture qui les signale ; ordre des choix tiré au sort à l'affichage, nombres et dates compris (Vrai/Faux gardé), places de la bonne réponse équilibrées dans une même partie, leçon ou test | 2 | ✅ |
| BLK-12 | Scènes 3D : vraies surfaces en relief y = f(x, z) (maille colorée selon la hauteur) ; étiquettes qui ne se recouvrent jamais, légende sous la scène, bouton pour cacher les noms | 2 | ✅ |
| BLK-13 | QCM à nombres ou dates : la bonne valeur est tantôt la plus petite, tantôt au milieu, tantôt la plus grande (rangs tirés au sort et donnés à l'IA, une correction demandée si elle reste au milieu) ; questions déjà en banque : celles du milieu ne passent pas plus souvent que les autres tant qu'il y a le choix | 2 | ✅ |

## EXO : exercices réels corrigés par l'IA
| ID | Fonctionnalité | Jalon | État |
|---|---|---|---|
| EXO-01 | Question à réponse ouverte (`open_answer`) corrigée par l'IA du compte : éléments trouvés / en partie / manqués, trouvailles en plus, sur-analyse, erreurs, démarche, doutes de la correction, réponse modèle ; repli « me corriger moi-même » sans IA | — | ✅ |
| EXO-02 | Vraies images libres (Wikimedia Commons) dans les leçons et les questions ouvertes : l'IA donne des mots-clés, le serveur cherche ; une IA qui voit choisit l'image, décrit ce qu'elle montre et réécrit les éléments attendus d'après l'image ; la correction regarde l'image ; crédit auteur et licence | — | 🟡 Partiel (recherche Commons réelle non vérifiée) |
| EXO-03 | Préparation lourde d'un exercice dans un environnement isolé temporaire (outils lancés), avec avertissement de durée et de coût et accord de l'élève | — | 🟡 Partiel (outils fixes en processus jetable ; vraie IA non vérifiée) |
| EXO-04 | Réglage « autoriser automatiquement le travail lourd » (désactivé par défaut) | — | ✅ Fait |

## DOC : documents et chat
| ID | Fonctionnalité | Jalon | État |
|---|---|---|---|
| DOC-01 | Import PDF / DOCX / TXT / MD | 3 | ✅ |
| DOC-02 | Découpage en passages + recherche plein texte (BM25) | 3 | ✅ |
| DOC-03 | Cours générés depuis ses documents | 3 | ✅ |
| DOC-04 | Chatbot contextuel avec sources citées | 3 | ✅ |
| DOC-05 | Recherche par le sens (embeddings / pgvector) | plus tard | ⬜ |
| DOC-06 | PDF scannés (reconnaissance de texte) | plus tard | ⬜ |
| DOC-07 | Document depuis l'adresse d'une page web (ou d'un PDF en ligne), utilisable pour un cours et le tuteur | 3 | ✅ |
| DOC-08 | Glisser-déposer des fichiers dans la création d'un cours (importés et cochés) et dans « Mes documents », avec une zone qui s'allume pendant le glisser | 3 | ✅ |

## DEP : déploiement
| ID | Fonctionnalité | Jalon | État |
|---|---|---|---|
| DEP-01 | nginx en reverse proxy HTTPS (certificat d'origine Cloudflare), seul service exposé | 4 | ✅ |
| DEP-02 | Script d'installation interactif : domaine remplacé dans les fichiers, chemins des certificats vérifiés, secrets générés | 4 | ✅ |
| DEP-03 | Accès protégé par identifiant / mot de passe | 4 | ✅ |
| DEP-04 | Vraie IP des visiteurs derrière Cloudflare | 4 | ✅ |
| DEP-05 | Intégration au nginx déjà installé sur le serveur (autres sites intacts) | 5 | ✅ |
| DEP-06 | Mise à jour sans questions (`deploy/update.sh`) | 6 | ✅ |
| DEP-07 | Images publiées sur un registre par la CI ; le serveur télécharge la version voulue | 9 | ✅ |
| DEP-08 | Serveur sans le dépôt : fichiers de déploiement seuls, tirés de l'image `deploy` | 9 | ✅ |
| DEP-09 | Instance de staging sur le même serveur (nom d'instance : base, conteneurs, site nginx séparés) | 9 | ✅ |
| DEP-11 | Copie des données de la prod dans la staging (`deploy/copie-prod.sh`), prod seulement lue | 9 | ✅ |
| DEP-12 | Anciennes versions : historique, liste, suppression, nombre gardé (`deploy/versions.sh` : list, remove, clean, keep), nettoyage après chaque mise à jour | 9 | ✅ |
| DEP-13 | Images légères : frontend en sortie « standalone » de Next, backend sans uv ni cache de téléchargement | 9 | ✅ |
| DEP-14 | Import d'un compte depuis une autre instance (staging vers prod) sans rien perdre (`deploy/importer-instance.sh`) : bilan avant accord, sauvegarde, relançable | 9 | ✅ |

## ACC : comptes
| ID | Fonctionnalité | Jalon | État |
|---|---|---|---|
| ACC-01 | Inscription ouverte (réglable), connexion, déconnexion, sessions | 5 | ✅ |
| ACC-02 | Cours, leçons, progression, documents et tuteur propres à chaque compte | 5 | ✅ |
| ACC-03 | Clés d'IA de chaque compte, chiffrées, masquées (étendu par AIP-*) | 5 | ✅ |
| ACC-04 | Abonnement Claude réservé à l'administrateur (voir AIP-02 : plus de clés du serveur) | 5 | ✅ |
| ACC-05 | Pages connexion / inscription, réglages des clés | 5 | ✅ |
| ACC-06 | Mot de passe oublié (e-mail) | plus tard | ⬜ |
| ACC-08 | Mots de passe plus sûrs : 12 caractères au moins et difficiles à deviner (mots courants, suites, dates, pseudo et e-mail refusés), à l'inscription, au changement et avec le lien de nouveau mot de passe ; les comptes existants se connectent toujours | auth | ✅ |
| ACC-09 | Changer son mot de passe dans Réglages (l'ancien est redemandé) ; ferme les autres sessions et l'accès de l'app Claude | auth | ✅ |
| ACC-10 | Se connecter avec Google, GitHub ou Discord : bouton affiché seulement si le service est configuré ; compte créé sans mot de passe (pseudo demandé ensuite) ; un compte existant n'est relié qu'après connexion avec son mot de passe, ou depuis Réglages, où l'on peut aussi retirer un service | auth | ✅ |

## Fournisseurs d'IA par compte (jalon 6)

| ID | Fonctionnalité | Jalon | État |
|---|---|---|---|
| AIP-01 | Connexions d'IA par compte : modèle, adresse, secret chiffré ; plus rien dans `.env` ni dans `install.sh` | 6 | ✅ |
| AIP-02 | Abonnement Claude (`claude setup-token`) proposé au seul administrateur (règles d'Anthropic) | 6 | ✅ |
| AIP-03 | OpenAI, Mistral, OpenRouter et tout service compatible OpenAI (sortie JSON par schéma, repli en mode JSON) | 6 | ✅ |
| AIP-04 | Ollama sur l'ordinateur de l'utilisateur via un tunnel https (API native, jeton facultatif) | 6 | ✅ |
| AIP-05 | Adresses saisies par les utilisateurs limitées au https public (pas d'accès au réseau du serveur) | 6 | ✅ |
| AIP-06 | Bouton « Tester » : vraie petite requête au fournisseur | 6 | ✅ |

## IA par rôle (jalon 13)

| ID | Fonctionnalité | Jalon | État |
|---|---|---|---|
| AIP-07 | Plusieurs connexions chez un même fournisseur (nom libre), plusieurs modèles avec la même clé | 13 | ✅ |
| AIP-08 | IA par rôle : principale (plan, examen, tuteur, toujours), économique facultative (leçons et tests des modules simples, seuil de niveau réglable) ; modèle choisi par rôle ; IA qui a écrit chaque leçon affichée | 13 | ✅ |
| AIP-09 | IA de revue facultative : relit chaque leçon (automatiquement ou à la demande), signale les problèmes par bloc, fait des suggestions et propose des idées d'exercices ; réécriture de la leçon qui en tient compte ; visible par l'auteur seulement | 13 | ✅ |
| AIP-10 | IA économique : plage de niveaux « de … à … » ; l'IA principale peut lui confier des modules jugés simples (jamais l'expert hors plage) ; délégation désactivable | 13 | ✅ |
| AIP-11 | Boucle de revue : le rapport va à l'IA qui a écrit la leçon, qui applique les remarques qu'elle juge justes, puis nouvelle relecture ; nombre d'allers-retours réglable (0 à 5) | 13 | ✅ |
| AIP-12 | Paramètres avancés à la création d'un cours : IA et modèles par rôle, IA économique ou revue coupées, plage, délégation, relecture automatique, allers-retours | 13 | ✅ |
| AIP-13 | Réécriture d'une leçon : scores des lecteurs gardés ; leçon marquée « mise à jour » (à refaire) si le changement est important (réécrite de zéro, verdict « à réécrire » ou problème grave) | 13 | ✅ |
| AIP-15 | Relecture d'ensemble : l'IA de revue lit par défaut un niveau entier, et ne part qu'une fois tout le niveau écrit (fin de « Générer ce niveau », de « Tout générer » ou dernière leçon écrite) ; au choix dans Réglages ou les paramètres avancés du cours : le cours entier, une section entière ou chaque leçon ; avis rangé leçon par leçon avec un avis sur l'ensemble ; seules les leçons réécrites sont relues au tour suivant | 13 | ✅ |
| AIP-16 | Génération par défaut réglable : la leçon demandée seule (défaut), toute sa section ou tout son niveau (la leçon demandée d'abord) ; Réglages ou paramètres avancés du cours | 13 | ✅ |
| AIP-14 | Modèles proposés à la saisie : modèles connus de chaque fournisseur, et liste réelle demandée au fournisseur avec la clé de la connexion (bouton « Modèles du fournisseur ») | 13 | ✅ |
| AIP-17 | IA de secours classées : liste « connexion + modèle » rangée de la plus forte à la plus faible (par défaut le modèle de base de chaque connexion ; plusieurs modèles d'une même connexion possibles) ; quand l'IA d'un rôle échoue, essai des IA plus bas dans la liste, puis plus haut seulement si le compte l'autorise ; désactivable ; vaut aussi pour les IA choisies dans les paramètres avancés d'un cours | 13 | ✅ |
| AIP-18 | Gemini : schémas envoyés sans bornes (longueurs, nombre d'éléments, minimum…), dites dans les descriptions et toujours vérifiées sur la réponse ; sinon Gemini refuse la relecture d'un niveau (400 « too many states for serving ») ; schéma refusé quand même : essai en JSON simple ; types de blocs donnés en « enum », et un type inventé d'après son champ (« markdown » pour « text ») est corrigé au lieu de refaire la leçon | 13 | ✅ |
| AIP-19 | Prêter une clé API à un ami, par pseudo, avec une limite en dollars par mois : il accepte, s'en sert comme d'une IA à lui sans voir la clé ; pause, limite modifiable, arrêt des deux côtés ; dépenses visibles dans Coûts. Pas l'abonnement Claude ni Ollama | 13 | ✅ |
| AIP-20 | Base commune des contenus écrits à plusieurs (salons, cours à plusieurs auteurs) : accord et limite de chacun par contenu, tours équitables réservés en base, compte qui lance et compte qui paie notés (`ai/pool.py`). Serveur seulement, pas encore branchée à un écran | 13 | 🟡 |
| AIP-21 | Modèles d'une IA prêtée au choix du propriétaire, en plus de la limite : tous, seulement certains, ou tous sauf certains, modifiable en cours de prêt. La liste part vide : on ajoute les modèles avec un champ de recherche qui montre leur prix. L'ami ne voit que les modèles permis, et peut tester l'IA (compté dans la limite) | 13 | ✅ |
| AIP-22 | Une seule liste pour les IA du compte (demande de Timothe du 2026-12-30) : ordre changé en glissant, modèle changé sur place, rôles et assistants cochés sur chaque IA (un rôle ne va qu'à une IA) ; changer le modèle d'une ligne, ou le modèle par défaut de sa connexion, met à jour tous ses rôles ; une nouvelle connexion arrive en bas ; les choix faits avant sont repris. prix par million de tokens sous chaque modèle (« inclus » pour l'abonnement Claude). Remplace les cases de choix de UI-21 et la section « IA de secours » | 13 | ✅ |

## Niveaux, tests et génération complète (jalon 7)

| ID | Fonctionnalité | Jalon | État |
|---|---|---|---|
| LVL-01 | Plage de niveaux à la création : de (débutant, intermédiaire, avancé, expert) à (idem), ex. « débutant → avancé » ; depuis le jalon 11, débutant → expert par défaut, une étape par niveau (NIV-01) ; choix retiré le 2026-12-25 (NIV-08) | 7 | ✅ |
| LVL-02 | Niveau expert (contenu, exigences et exercices adaptés) | 7 | ✅ |
| TST-01 | Test de fin de module (questions notées, score, corrigé expliqué) | 7 | ✅ |
| TST-02 | Examen déblocable une fois les modules faits ; depuis le jalon 11, un examen par niveau (NIV-01) au lieu d'un examen final du cours | 7 | ✅ |
| GEN-01 | Option « générer le cours en entier » : toutes les leçons et tests en arrière-plan | 7 | ✅ |
| GEN-02 | Suivi de la génération (avancement, reprise après erreur) sans requête longue (évite la coupure Cloudflare à 100 s) | 7 | ✅ |
| GEN-03 | Arrêter ce que l'IA écrit ou relit sur un cours (« Tout générer », un niveau, un plan, une leçon, documents ajoutés), depuis les pages du cours, du niveau ou de la leçon : l'appel à l'IA est coupé, ce qui est écrit reste, l'étape en cours est abandonnée et la page le dit ; reprise avec les mêmes boutons ; demande de Timothe du 2026-12-29 | 7 | ✅ |

## Partage et publication (jalon 8)

| ID | Fonctionnalité | Jalon | État |
|---|---|---|---|
| SHR-01 | Partage par lien (compte requis, lien renouvelable ou désactivable) | 8 | ✅ |
| SHR-02 | Partage avec des comptes précis | 8 | ✅ |
| SHR-03 | Progression propre à chaque lecteur d'un cours partagé ou public | 8 | ✅ |
| SHR-04 | Un cours (en chapitres) ne se publie pas : partagé par lien ou avec un compte, le receveur l'accepte et en a sa propre copie (cours et documents copiés), qu'il complète avec ses documents ; un document ajouté à un cours est rangé par l'IA (petit chapitre ajouté, titre élargi, ou nouveau grand chapitre ; jamais de suppression ni de déplacement) ; l'auteur change les documents ou ajoute des chapitres puis « Repartager » : chaque receveur doit de nouveau accepter, et sa copie reçoit seulement les documents et chapitres ajoutés et perd les documents retirés depuis le dernier partage accepté, sans toucher à ses propres changements ; chaque partage (premier ou suivant) attend l'accord du receveur | 8 | ✅ |
| PUB-01 | Publier un cours dans le catalogue public, seulement s'il est généré en entier | 8 | ✅ |
| PUB-02 | Refus de publication pour un sujet trop spécifique, sur une personne ou avec des infos personnelles (vérification par l'IA + règles simples) ; le partage par lien reste possible | 8 | ✅ |
| PUB-03 | Avant de créer un cours, recherche d'un cours public sur le même sujet, proposé à la place | 8 | ✅ |
| PUB-04 | Catalogue public : recherche, niveaux, aperçu | 8 | ✅ |
| PUB-05 | Publication seulement si l'auteur a fait tout son cours : leçons, tests et examens de chaque branche (pas les résumés express) ; une étape mise à jour depuis est à refaire ; compteur d'étapes restantes dans « Partager » (demande du 2026-12-19) | 8 | ✅ |

## Papiers scientifiques (jalon 10)
Demande de Timothe (2026-12-17) : sources scientifiques, lectures proposées, tuteur qui suggère des papiers, cours appuyés sur des papiers surtout à partir du niveau avancé.

| ID | Fonctionnalité | Jalon | État |
|---|---|---|---|
| PAP-01 | Recherche de vrais papiers (Semantic Scholar, repli arXiv) : titre, auteurs, année, résumé, lien, PDF libre ; jamais inventés par l'IA | 10 | ✅ |
| PAP-02 | « Pour aller plus loin » : 2 à 3 papiers choisis pour une leçon, adaptés au niveau (synthèses pour débuter, recherche primaire ensuite), avec la raison | 10 | ✅ |
| PAP-03 | Tuteur : propose des papiers quand l'élève en demande ou quand un papier aide vraiment | 10 | ✅ |
| PAP-04 | Cours appuyé sur des papiers (option à la création, cochée par défaut dès « avancé ») : plan et leçons s'appuient sur leurs résumés et les citent | 10 | ✅ |
| SRC-01 | Page du cours : section « Sources et papiers scientifiques » qui réunit papiers du cours, documents et pages web importés, papiers cités et lectures proposées dans les leçons ; les plus importantes d'abord, les autres derrière un bandeau qui s'ouvre et se ferme quand il y en a beaucoup (demande du 2026-12-18) | 10 | ✅ |
| SRC-02 | Classement par l'IA, automatique quand de nouvelles sources arrivent (papiers choisis, fin de génération, lectures proposées ; demande du 2026-12-18 soir) et à la demande de l'auteur : sources « essentielles » et « pépites » (intéressantes même si moins importantes), avec la raison ; seulement des sources de la liste | 10 | ✅ |

## Niveaux séparés (jalon 11)
Demande de Timothe (2026-12-17) : chaque cours va de débutant à expert par défaut, niveaux bien séparés, génération par niveau, résumé rapide d'un niveau. Remplace la plage de niveaux du jalon 7 (LVL-01).

| ID | Fonctionnalité | Jalon | État |
|---|---|---|---|
| NIV-01 | Cours en parties séparées par niveau (débutant → expert par défaut), chacune complète : modules, tests, examen de niveau ; étapes intermédiaires si le sujet le demande | 11 | ✅ |
| NIV-02 | Génération par niveau (« Générer tout ce niveau ») et bouton pour générer le cours entier | 11 | ✅ |
| NIV-03 | Résumé express d'un niveau : depuis le 2026-12-20, une leçon condensée de tout le niveau qui finit par la fiche de rappel en texte, puis l'examen directement (c'est l'examen qui valide ; un niveau validé avant par un résumé réussi le reste) | 11 | ✅ |
| NIV-04 | On avance dans l'ordre : leçon après leçon, section après section, niveau (ou chapitre) après niveau validé ; une étape déjà faite reste ouverte ; la raison du verrou est affichée (demande de Timothe 2026-12-19) | 11 | ✅ |
| NIV-05 | Le test d'une section, ouvert dès qu'on arrive à la section, la valide s'il est réussi (70 %) : la section suivante s'ouvre sans faire ses leçons. Un test raté ne valide rien, même toutes les leçons faites : on le retente tout de suite ou on refait la section | 11 | ✅ |
| NIV-06 | L'examen d'un niveau permet de le passer directement : il s'ouvre quand le tronc commun et une branche sont faits, ou dès que le résumé express a été vu (minimum pour sauter des parties) ; réussi, il valide le niveau | 11 | ✅ |
| NIV-07 | Parcours qui se sépare en chemins après un tronc commun (ex. l'IA : bases communes, puis images ou texte), quand le sujet mène à plusieurs directions ou que l'élève les cite ; un chemin peut se séparer encore plus loin ; chaque bout va jusqu'à l'expert. Un chemin suffit pour finir, et on peut en suivre plusieurs en même temps, chacun à son rythme, sans en finir un avant l'autre. Un seul tracé qui oscille et se sépare ; trop de branches : seuls les départs se voient, puis la branche suivie, les autres rangées sur le côté et rouvrables (demandes et maquettes validées par Timothe, 2026-12-25) | — | ✅ |
| NIV-08 | Plus de niveau à choisir à la création ni en réorientant : un parcours part toujours des bases et finit au niveau expert ; on s'arrête quand on veut, ou on passe un niveau par son résumé express puis son examen (demande de Timothe 2026-12-25) | — | ✅ |

## Cadrage du cours (jalon 12)
Demande de Timothe (2026-12-17) : discuter avant la création, surtout pour un sujet large.

| ID | Fonctionnalité | Jalon | État |
|---|---|---|---|
| CAD-01 | Discussion facultative avec l'IA avant de créer un cours : questions sur le but, ce que l'élève sait déjà, ce qu'il veut (ou pas) voir | 12 | ✅ |
| CAD-02 | Résumé du cadrage, modifiable, transmis au plan et aux leçons | 12 | ✅ |
| CAD-03 | Réorienter un cours qui ne plaît pas : discussion avec l'IA (qui voit le plan actuel), nouvelles attentes modifiables, puis nouveau plan et nouvelles leçons ; seulement avant la publication (demande du 2026-12-19) | 12 | ✅ |
| CAD-05 | La discussion avec l'IA (avant la création et pour réorienter) lit les sources fournies (documents importés, pages web, papiers déjà trouvés pour le cours) : ses questions partent de leur contenu, sans supposer de connaissances qu'elles n'exigent pas (demande du 2026-12-19) | 12 | ✅ |
| CAD-04 | Garder des parties en réorientant : l'IA qui refait le cours choisit les modules déjà écrits qui servent encore la nouvelle direction ; ils restent tels quels (leçons, tests, progression), replacés dans le niveau du nouveau plan le plus proche (cours en chapitres : chapitre de même rang), et l'IA planifie le reste autour (demande du 2026-12-19) | 12 | ✅ |
| CAD-06 | Bouton « Régénérer » : l'élève écrit d'abord ce qui lui déplaît et l'IA lui répond (elle ne commence pas par une question) ; case « Profiter des nouveautés de Cursus », avec ou sans discussion ; au choix, garder ce qui va bien, reprendre seulement des idées de l'ancien cours, ou repartir de zéro (demande du 2026-12-25 ; remplace la réorientation, CAD-03) | 12 | ✅ |
| CAD-07 | Régénérer quand les sources ont changé : les pages web du cours sont relues et comparées à la version importée ; reprendre la version actuelle, ajouter ou retirer des documents (demande du 2026-12-25) | 12 | ✅ |
| CAD-08 | Après une régénération, signaler les niveaux très proches de ce qu'on avait déjà fait, pour passer directement par le résumé express et l'examen ; simple indication, rien n'est validé (demande du 2026-12-25) | 12 | ✅ |

## Profil d'apprenant

| ID | Fonctionnalité | Jalon | État |
|---|---|---|---|
| PRF-01 | Suggestions de l'élève sur une leçon ou en général : sur le contenu (erreur, oubli) ou sur la pédagogie (façon d'apprendre, idée d'exercice), relues par l'IA (acceptée, en partie, refusée, avec la raison) | profil | ✅ |
| PRF-02 | Confiance par compte et par domaine, tirée de l'historique des verdicts sur le contenu ; donnée à l'IA qui relit (pèse sur les points incertains, jamais contre un fait établi) ; compte peu pour la pédagogie | profil | ✅ |
| PRF-03 | Mémoire par compte (préférences, compétences, difficultés, corrections acceptées) et mémoire commune (bonnes pratiques générales, corrections venues de comptes fiables), visible et modifiable dans le profil ; mémoire commune nettoyable par l'administrateur | profil | ✅ |
| PRF-04 | Les prochains cours (plan, leçons, tests, examen) tiennent compte de la mémoire de l'auteur, de la mémoire commune et des remarques validées sur la leçon réécrite | profil | ✅ |
| PRF-05 | « Adapter pour moi » : l'IA réécrit une leçon selon le profil et la demande du compte, sans toucher l'original ; bascule original / ma version ; score accepté sur l'une ou l'autre | profil | ✅ |
| PRF-06 | Assistant global : connaît profil, cours, scores et suggestions ; bilan, difficultés, sujets à apprendre ensuite ; conversation gardée ; retient ce qu'il apprend de durable (visible dans le profil) | profil | ✅ |
| PRF-07 | Page Profil : mémoire, progression par cours, confiance par domaine, historique des suggestions | profil | ✅ |
| PRF-08 | Suggestion acceptée (même en partie) sur une leçon de son propre cours : l'IA met à jour la seule partie concernée ; suivi visible (en cours, ce qui a changé, échec à relancer), leçon lisible pendant ce temps, place et réponses gardées ; bouton pour les suggestions acceptées avant | profil | ✅ |

## Coûts des IA

| ID | Fonctionnalité | Jalon | État |
|---|---|---|---|
| CST-01 | Jetons lus et écrits de chaque appel d'IA enregistrés (Claude, Gemini, OpenAI et compatibles, OpenRouter, Ollama), avec le coût (donné par le fournisseur ou calculé au tarif du modèle), le cours, le niveau et l'usage (plan, leçon, test, examen, résumé, relecture, tuteur…) | coûts | ✅ |
| CST-02 | Page Coûts : total (dépensé, inclus dans l'abonnement, appels, jetons), par jour, par fournisseur et modèle, par cours et niveau, par usage, sur 7 jours, 30 jours ou tout | coûts | ✅ |
| CST-03 | Estimation du coût d'un cours avant sa création (plans tout de suite, cours complet), par IA du compte (principale, économique, revue), d'après l'historique du compte ou des valeurs par défaut | coûts | ✅ |
| CST-04 | Tarifs intégrés des principaux modèles et tarifs saisis par le compte (modèle inconnu, prix changé), pris en compte dans l'historique | coûts | ✅ |
| CST-05 | Estimation de l'impact carbone (énergie et g CO2e) de chaque appel, sur la page Coûts (total, fournisseur, modèle, cours, niveau, usage) et dans l'estimation avant création, avec la méthode et ses sources affichées | coûts | ✅ |
| CST-06 | Coûts regroupés par connexion d'IA, pas par nom : renommer une connexion garde ses coûts sur la même ligne, sous son nom actuel (le dernier nom si elle a été supprimée) ; l'historique déjà enregistré est rattaché à sa connexion | coûts | ✅ |
| CST-07 | Tarifs de Claude, Gemini, OpenAI et Mistral relevés automatiquement (toutes les 6 h, catalogue public de LiteLLM) ; tarif saisi par le compte toujours prioritaire, derniers prix connus gardés en cas de panne, coûts passés inchangés | coûts | ✅ |
| CST-08 | Modèles proposés à jour : liste lue toute seule chez le fournisseur avec la clé du compte (gardée 6 h), sinon modèles du relevé automatique, sans ceux qui sont retirés | coûts | ✅ |
| CST-09 | Prix de chaque modèle visible au moment de le choisir : dollars par million de tokens lus et écrits, dans la liste et sous le modèle choisi, au tarif de celui qui paie | coûts | ✅ |

## Refonte de l'interface (style « Carnet lumineux »)

Maquettes M00 à M17 du canevas « Cursus — directions artistiques », validées par Timothe le 2026-12-18.

| ID | Fonctionnalité | Jalon | État |
|---|---|---|---|
| UI-01 | Système visuel (M00) : papier, encre, rouille, mousse, sarcelle, soleil ; Fraunces, Newsreader, Plus Jakarta Sans, Caveat, JetBrains Mono ; boutons en relief, puces, étiquettes, tampons ; carnet de nuit si le système est en sombre ; animations coupées si « animations réduites » | refonte-ui | ✅ |
| UI-02 | Création d'un cours sur sa propre page `/nouveau` (M04) ; bouton « + Nouveau cours » sur l'accueil | refonte-ui | ✅ |
| UI-03 | Chemin visible du cours et de chaque niveau (M05) : nœuds en zigzag, ligne ondulée pleine jusqu'à l'étape en cours puis en pointillés ondulés ; nœud en cours qui respire ; tests en carré arrondi, résumé express en coffre | refonte-ui | ✅ |
| UI-04 | Barre du haut (M02) : marque, navigation, avatar vers le profil | refonte-ui | ✅ |
| UI-05 | Accueil (M02) : reprendre là où on en était, progression (cours, étapes, niveaux), mes cours avec barres | refonte-ui | ✅ |
| UI-06 | Connexion (M01) : page en deux colonnes avec la carte du savoir | refonte-ui | ✅ |
| UI-07 | Leçon (M07, M08) : barre de leçon (quitter, fil d'Ariane), avancement en segments, retours « Juste » avec tampon et « Pas encore » sans punition, fin de leçon tamponnée | refonte-ui | ✅ |
| UI-08 | XP, série de jours, objectif du jour, badges et tampons de récompense (M02, M12) : voir MEC-01 à 04 et MEC-07 | mecaniques | ✅ |
| UI-09 | Carte du savoir domaine › discipline › cours › notions (M03) et maîtrise par notion (M05) : voir MEC-05 et MEC-08 | mecaniques | ✅ |
| UI-10 | Branches du chemin (tronc commun puis spécialisations) (M05, voir MEC-09) ; pas de bouton « Générer cette branche » séparé | mecaniques | 🟨 |
| UI-11 | Carnet d'erreurs et révisions (M13, voir MEC-06) ; cartes de mémorisation (M10, voir MEM-*) en mode « Cartes » seulement | mecaniques | 🟨 |
| UI-12 | Écrans dédiés : exercice de code (M09), examen (M11), documents (M15), réglages (M16), partage (M17) au détail des maquettes | plus tard | 🟨 |
| UI-13 | Menu allégé : entrées principales (Accueil, Carte, Révisions, Culture G depuis CUL-09, Catalogue) + « Nouveau cours » ; profil, assistant, documents, coûts, réglages et déconnexion dans le menu de l'avatar ; barre d'onglets en bas sur téléphone | ux | ✅ |
| UI-14 | Pages aérées et plus lisibles : petits textes agrandis, accueil en moins de cadres (« Aujourd'hui » en une carte, cours en cartes), outils secondaires de la leçon regroupés sous la leçon, sections des réglages, du profil et des coûts séparées par un trait et un vrai titre | ux | ✅ |
| UI-15 | Notions lisibles (carte du savoir, cours, niveau) : barre de maîtrise en segments, pastille de couleur par notion, liste repliée au-delà de 5 ou 6 notions ; renvois [S1] retirés des notions ; titres et liens lisibles en mode sombre | ux | ✅ |
| UI-16 | Bouton d'assistant en bas à droite sur toutes les pages : assistant global hors d'un cours ; dans un cours (page, niveaux, leçons) une discussion séparée, propre au cours, gardée d'une visite à l'autre | ux | ✅ |
| UI-17 | Création de cours allégée : sujet et niveaux visibles, sources et options repliées sous « Options » avec un résumé ; documents déjà utilisés par un autre cours cachés (réutilisables sur demande) | ux | ✅ |
| UI-18 | Retour sur une page déjà ouverte (Next la garde cachée) : boutons « Préparation… » / grisés remis à zéro et données rechargées sans actualiser (Culture G, fin de partie, nouveau cours) | ux | ✅ |
| UI-19 | Avancement flottant en haut de la leçon : segments de la leçon et pastilles des étapes du module (titre, place « 2/3 », chaque pastille mène à son étape), toujours visibles en défilant | ux | ✅ |
| UI-20 | Plus de bouton « Suivant » en bas de la leçon (confondu avec « Continuer ») : l'étape suivante s'ouvre après validation (« Étape suivante → ») ou par les pastilles du module en haut ; une étape déjà faite garde un lien « Étape suivante → » (ou « Module suivant → », « Niveau suivant → ») en bas, et la dernière étape d'un module un lien « Module suivant → » en haut | ux | ✅ |
| UI-21 | Réglages des IA plus lisibles : une case par rôle (principale, économique, revue, génération) en grille 2×2, de même pour les IA des assistants (révision, révision d'examen, assistant) avec l'IA utilisée ou la cause d'erreur, barre « Enregistrer / Annuler » qui suit l'écran quand quelque chose a changé ; connexions en cartes (fournisseur, modèle, rôles qui l'utilisent), ajout par choix du fournisseur en tuiles | ux | ✅ |
| UI-22 | Réglages qui s'enregistrent tout seuls (IA, IA de secours, objectif du jour et fuseau ; un choix tout de suite, un champ tapé après une courte pause), avec « ✓ Enregistré » ; IA des assistants dans la même grille que les rôles ; une seule IA pour la révision d'un cours et la révision d'examen | ux | ✅ |
| UI-23 | Liste des IA de secours : chaque ligne montre aussi les assistants qui l'utilisent (🎓 révision, 💬 assistant), en plus des rôles | ux | ✅ |
| UI-27 | Noms de modèles lisibles partout où l'on choisit une IA (« claude-opus-5-5 » s'affiche « Claude Opus 5.5 », l'identifiant envoyé ne change pas) ; champ « modèle » avec recherche, liste au clavier ou à la souris, et saisie libre d'un modèle absent de la liste | ux | ✅ |

## Mécaniques d'apprentissage

Demandées par Timothe le 2026-12-17 (oui : retour vivant, série, XP, chemin visible avec branches, maîtrise par notion, revenir sur ses erreurs, badges ; non : chrono). Rien ne punit l'erreur.

| ID | Fonctionnalité | Jalon | État |
|---|---|---|---|
| MEC-01 | XP : étape terminée (10), exercice juste (5), sans faute (10), test/résumé/examen réussi (20), niveau validé (50), erreur revue (2) ou corrigée (10) ; une étape refaite rapporte bien moins : 1 XP par exercice gagné sur le meilleur score et 1 XP une fois par jour (2026-12-20) | mecaniques | ✅ |
| MEC-10 | XP d'une étape multipliés par le niveau (débutant ×0,25, intermédiaire ×0,5, avancé ×1, expert ×2) et la difficulté du module donnée par l'IA (facile ×0,8, moyen ×1, difficile ×1,25 ; examen difficile) ; bonus de niveau validé ×niveau ; révisions d'erreurs et de cartes inchangées ; multiplicateur affiché en fin d'étape | mecaniques | ✅ |
| MEC-11 | Niveau du compte d'après les XP en tout (niveau n → n+1 : 50 × n XP) avec un titre (Curieux, Apprenti, Explorateur, Chercheur, Savant, Érudit, Sage) ; « Niveau supérieur » en fin d'étape, chip « Niv. » en haut, carte sur l'accueil | mecaniques | ✅ |
| MEC-12 | Quêtes du jour : « terminer 2 étapes » + 2 quêtes qui changent chaque jour (leçon sans faute, revoir 3 erreurs ou cartes, partie de culture G) ; +10 XP chacune, coffre +20 XP quand les trois sont finies ; badges Aventurier, Chasseur de quêtes, Explorateur confirmé (niveau 10) | mecaniques | ✅ |
| MEC-13 | Fin d'étape vivante : confettis, titre et étoiles selon le score (Parfait ! / Bien joué ! / C'est fait !), XP qui défilent, flamme de série, barres d'objectif et de niveau qui se remplissent, quêtes tamponnées, badges qui apparaissent, petits sons synthétisés (coupables, aucun son pour une erreur) ; animations coupées avec « réduire les animations » | mecaniques | ✅ |
| MEC-14 | Série d'exercices justes dans une étape : bulle « 3 d'affilée, ça chauffe ! » et son un peu plus aigu à chaque bonne réponse d'affilée ; une erreur remet le compte à zéro sans rien coûter | mecaniques | ✅ |
| MEC-02 | Série de jours (au moins un gain d'XP dans la journée locale) ; un gel gagné tous les 7 jours d'affilée (2 au plus) protège un jour manqué | mecaniques | ✅ |
| MEC-03 | Objectif du jour en XP (50 par défaut, valeur libre de 1 à 100 000, raccourcis 20 à 1000) et fuseau horaire choisi en tapant une ville, même petite (Chicoutimi → America/Toronto, « même heure que Montréal ») dans Réglages | mecaniques | ✅ |
| MEC-04 | Badges (16) : premières leçons, sans faute, séries, objectif, premier niveau, cours fini, erreurs corrigées, notions maîtrisées, 1 000 XP ; attribués aussi pour la progression d'avant | mecaniques | ✅ |
| MEC-05 | Maîtrise par notion (à venir, découverte, compétent, maîtrisé) : notions de chaque leçon choisies par l'IA dans le plan, sinon devinées par les mots du titre ; affichée sur le cours, le niveau et en fin d'étape | mecaniques | ✅ |
| MEC-06 | Carnet d'erreurs `/erreurs` : chaque exercice raté (avec la réponse donnée) revient le lendemain, puis 3 jours plus tard ; juste deux fois de suite, il est corrigé ; révision une par une, regroupement par notion (« pourquoi je me trompe ») | mecaniques | ✅ |
| MEC-07 | Récompenses de fin d'étape (M12) : XP détaillés, série, objectif, notions, nouveaux badges, erreurs ajoutées ; barre du haut (série, XP, objectif, erreurs à revoir) et cartes de l'accueil (M02) | mecaniques | ✅ |
| MEC-08 | Carte du savoir `/carte` domaine › discipline › cours › notions (M03) : domaine et discipline choisis par l'IA au découpage du cours, corrigeables par l'auteur ; cours publics de la discipline comptés | mecaniques | ✅ |
| MEC-09 | Branches du chemin (M05) : l'IA peut finir un niveau par 2 ou 3 spécialisations après le tronc commun ; on en suit une seule, puis l'examen s'ouvre ; une colonne par branche sur la page du niveau | mecaniques | ✅ |
| MEC-15 | Entrée « Révisions » du menu = `/revisions` : les cours et examens seulement (pas les parcours, demande du 2026-12-21 18:52), chacun avec « n à réviser » (ses erreurs du jour) et « plus tard », « Réviser » par cours, « Tout réviser » (tous cours et examens confondus), lien « Avec l'assistant » pour un cours ; les erreurs d'un cours listées sur sa page (« Mes erreurs dans ce cours », « Revoir les n ») ; demande de Timothe du 2026-12-21 | mecaniques | ✅ |
| UI-26 | Page d'un cours : les erreurs tiennent en une carte avec un bouton « Réviser mes erreurs (n) » (la liste reste dans le carnet d'erreurs) ; un code ou une formule trop large défile dans son cadre au lieu de faire passer la page sous la colonne de droite (cours, carnet d'erreurs, leçons) ; barre du haut sans débordement sur tablette ; sur écran étroit, la colonne de droite passe au-dessus des sources (2026-12-30) ; menu du compte entièrement accessible sur petit écran (il défile, passe devant le bouton d'assistant, pastilles sur une ligne) ; demande de Timothe du 2026-12-29 | ui | ✅ |
| UI-25 | Menu : « Parcours » (`/parcours`, les parcours seulement, « 🔁 n à réviser » sur chacun et « Tout réviser » pour leurs erreurs) remplace « Carte » ; l'accueil montre la carte du savoir (domaines, disciplines) et seulement 4 cours : les parcours commencés les plus proches de la fin puis les plus récents (liens « Tous mes parcours » et « Tous mes cours et examens ») ; carte « Documents du cours » repliable (« Afficher / Masquer », choix gardé, repliée d'office au-delà de 3 documents) ; demandes de Timothe du 2026-12-21 | ui | ✅ |
| UI-24 | Pages plus lisibles et mieux rangées (demande de Timothe du 2026-12-21, « le trou » de l'accueil) : accueil en deux colonnes sans vide (à gauche reprendre, aujourd'hui, mes cours en grille, carte du savoir ; à droite niveau, quêtes et dernier tampon dans une seule carte, raccourcis Culture G / Catalogue / Assistant, collés en haut ; sur téléphone dans l'ordre de lecture), le cours de « Reprendre » n'est pas répété dans « Mes cours », « Aujourd'hui » en trois colonnes aussi sur téléphone ; page d'un cours : colonne de droite du plus utile (niveau en cours, avancée) aux outils, erreurs sans le titre du cours répété ; « Parcours » et catalogue en deux colonnes ; « Révisions » sans gros bouton éteint quand tout est à jour ; profil plus large, badges obtenus d'abord, après la mémoire et la progression | ux | ✅ |

## Culture générale

Demandée par Timothe le 2026-12-19 (« un truc pour la culture G », inspiré de QuipoQuiz). Conception : `docs/CULTURE.md`.

| ID | Fonctionnalité | Jalon | État |
|---|---|---|---|
| CUL-01 | Parties de 10 questions (vrai ou faux et QCM à 4 choix), une à la fois, sans chrono ; corrigées par le serveur ; après chaque réponse : bonne réponse, explication « le saviez-vous ? » et part des joueurs qui ont trouvé | culture | ✅ |
| CUL-02 | Banque de questions commune à tous les comptes, écrite par l'IA du compte (économique, sinon principale) seulement quand il manque des questions jamais vues ; doublons écartés ; relecture par l'IA de revue qui écarte les questions douteuses | culture | ✅ |
| CUL-03 | 10 thèmes + mélange, avec un niveau par thème (facile, moyen, difficile) qui monte à 8/10 et descend à 4/10 | culture | ✅ |
| CUL-04 | Quiz sur un sujet précis tapé par l'élève (sujet sur une personne privée refusé) ; « Quiz prêts » : sujets déjà écrits | culture | ✅ |
| CUL-05 | Défi du jour : les mêmes 10 questions pour tous, une partie qui compte, moyenne du jour et part des joueurs battus | culture | ✅ |
| CUL-06 | À revoir : question ratée revient le lendemain puis 3 jours plus tard, acquise juste deux fois de suite | culture | ✅ |
| CUL-07 | XP (5 par partie, 2 par bonne réponse, 5 sans faute, 10 pour le défi) dans la série et l'objectif du jour ; badges « Curieux » et « Encyclopédie » | culture | ✅ |
| CUL-08 | « En faire un cours » après une réponse (création de cours avec le sujet rempli) ; « Signaler une erreur » (retirée pour tous à 2 comptes ou par l'administrateur) | culture | ✅ |
| CUL-09 | Entrée « Culture G » dans la navigation principale et carte sur l'accueil | culture | ✅ |
| CUL-10 | Vérification de la réponse avant d'enregistrer une question : l'IA de revue (sinon celle qui écrit) répond sans voir la réponse enregistrée et lit l'explication ; gardée seulement si tout concorde ; questions déjà en banque vérifiées avant d'être servies, retirées si fausses | culture | ✅ |
| CUL-11 | Questions variées : surtout des QCM (date, lieu, personne, œuvre…), 3 à 4 vrai ou faux par lot avec au moins un piège faux, pas de vrai ou faux trop précis (écarté aussi à la vérification) ; « Le saviez-vous ? » jamais répété | culture | ✅ |
| CUL-13 | Noter chaque question « intéressant / moyen / pas intéressant » (par compte) : une question sans intérêt sort de « À revoir », les intéressantes y passent d'abord ; les prochaines parties prennent d'abord les thèmes et sujets qui plaisent, en dernier ceux qui ne plaisent pas ; l'IA qui écrit reçoit ces goûts ; goût par thème affiché (« Tu aimes », « Peu pour toi ») | culture | ✅ |
| CUL-14 | Partie préparée en arrière-plan quand l'IA doit écrire des questions (plus d'erreur 524 derrière Cloudflare) : la page dit ce qui se prépare, ouvre la partie toute seule, et retrouve la préparation (ou son échec) si on la quitte | culture | ✅ |
| CUL-15 | Bouton « Ajouter des questions » (tout compte qui a une IA) : remplit la banque commune en général, sur un thème ou sur un sujet précis ; nombre choisi et coût estimé avant de lancer ; pour un sujet précis, l'IA cherche les sujets proches déjà en banque, reprend les questions qui conviennent et n'écrit que ce qui manque ; en arrière-plan, avec arrêt et bilan | culture | ✅ |
| CUL-16 | Sujets populaires en avant : les plus joués aujourd'hui et ces 30 derniers jours, par au moins 2 comptes, sans dire qui ni combien ; complétés par des idées du jour quand il y a peu de parties ; « Quiz prêts » montre tous les sujets sauf les personnels des autres | culture | ✅ |
| CUL-17 | Explication sans doute possible : l'IA qui vérifie juge aussi si l'explication est claire, la réécrit si elle peut sembler dire le contraire de la réponse (puis la revérifie), et désigne le passage qui montre la réponse, mis en avant à l'écran, le reste en texte normal ; l'écran dit « l'affirmation est fausse » en toutes lettres ; questions déjà en banque revérifiées une fois | culture | ✅ |
| CUL-18 | Nom d'un sujet précis corrigé par l'IA (partie, salon, banque) ; un sujet de même sens déjà en banque est réutilisé et complété ; sujets personnels vus seulement de qui les a demandés | culture, rooms | ✅ |
| CUL-19 | Sous-sujets sur plusieurs niveaux, rangés par l'IA à la création ; une partie prend moins de questions plus le niveau est profond ; jamais dit aux joueurs | culture | ✅ |
| CUL-20 | Nombre libre de questions à ajouter à la banque (12 à 10 000), prix affiché, confirmation à partir de 1 $ | culture | ✅ |
| CUL-21 | Chercher parmi les sujets existants, liste complète | culture | ✅ |
| CUL-22 | Questions neuves de temps en temps même si la banque suffit, réparties selon l'usage de chaque compte ; peut se couper | culture | ✅ |
| CUL-23 | Défi du jour de plus en plus difficile : 3 faciles, 4 moyennes, 3 difficiles, puis selon la réussite des joueurs à difficulté égale | culture | ✅ |
| CUL-24 | Difficulté choisie au lancement d'un quiz : à mon niveau (thème), de plus en plus difficile, facile, moyen ou difficile ; l'IA écrit la difficulté qui manque | culture | ✅ |
| CUL-25 | Préparer le défi du lendemain : tirer, ranger, remplacer, chercher dans la banque, demander des questions à l'IA sur un sujet précis ; figé dès qu'un joueur commence | culture | ✅ |
| CUL-26 | Questions écrites à la main, vérifiées par l'IA avant d'être jouées, avec la mention « Écrite par un humain » si l'IA n'a pas participé à leur création | culture | ✅ |
| CUL-27 | Pas de question en double : quasi identiques, une seule gardée ; même chose à deviner sous une autre forme, jamais dans la même partie. Tags donnés par l'IA, comparaison seulement entre questions qui les partagent | culture | ✅ |
| CUL-28 | Retrouver les questions notées « Intéressant » pour relire leur réponse et leur explication : liste, recherche, filtre par thème | culture | ✅ |
| CUL-29 | Rédaction : chercher la catégorie d'une question parmi celles qui existent (thèmes et sujets), ou en créer une ; une catégorie déjà présente sous un autre nom est reconnue | culture | ✅ |
| CUL-30 | Espace admin : liste des questions retirées avec la raison, tags visibles sur chaque question, tags donnés aux anciennes questions par l'IA de l'administrateur | culture | ✅ |
| CUL-31 | Espace admin : « Chercher les doubles » compare entre elles les questions déjà en banque, coût affiché avant. L'IA donne sa confiance : assez sûre, elle agit d'office (niveau réglable, de toujours à jamais) ; sinon la paire attend dans « À décider ». Une question retirée se remet en jeu ou se supprime définitivement | culture | ✅ |
| CUL-32 | Tags et recherche des doubles : une IA trop lente est relancée d'office avec un lot plus petit, puis l'IA suivante de la liste prend le relais ; relances limitées et comptées dans le coût affiché | culture | ✅ |
| CUL-33 | Ajout de questions, parties, rédaction, salons, vérification de l'organisation : une IA trop lente cède la place à la suivante de la liste au lieu d'arrêter le travail | culture | ✅ |
| CUL-34 | Recherche des doubles : seulement des questions sur le même fait, pas sur le même domaine ; paires à décider réunies par groupes, une question retirée emporte ses paires | culture | ✅ |
## Salons de quiz entre amis
Demandés par Timothe le 2026-12-29 (« salon de quizz pour se challenger entre potes, et rajouter un username pour se retrouver facilement »). Règles : `docs/CULTURE.md`, partie « Salons ».

| ID | Fonctionnalité | Module | État |
|---|---|---|---|
| ACC-07 | Pseudo unique (sans tenir compte des majuscules ni des accents), obligatoire depuis le 2026-12-30 : choisi à l'inscription, modifiable dans Réglages, demandé avant toute page aux comptes qui n'en ont pas ; recherche d'un joueur par le début de son pseudo, sans jamais montrer son e-mail | auth | ✅ |
| SAL-01 | Créer un salon (mélange, thème ou sujet précis ; 10, 20 ou 30 s par question), le rejoindre par code ou par lien | rooms | ✅ |
| SAL-02 | Inviter par pseudo ou parmi ceux avec qui on a déjà joué ; l'invitation s'affiche sur l'accueil, la culture G et les salons | rooms | ✅ |
| SAL-03 | Partie en direct : mêmes 10 questions au même moment, points selon la vitesse, correction et explication après chaque question, classement en direct | rooms | ✅ |
| SAL-04 | Fin de partie : classement, XP (bonus au premier), questions à relire, erreurs dans « À revoir », rejouer avec d'autres questions | rooms, culture | ✅ |
| SAL-05 | Salons dans l'app mobile | mobile | ⬜ |
| SAL-06 | Salon participatif : les IA des joueurs qui l'acceptent écrivent les questions à tour de rôle, chacun avec sa limite, avec son IA ou celle qu'un ami lui prête | rooms, ai (pool) | ✅ |
| SAL-07 | L'hôte commence la partie une fois les questions écrites, et choisit la durée de la correction (5 à 30 s, ou passage à la main) ; un autre joueur le remplace s'il est absent | rooms | ✅ |
| SAL-08 | Choisir, changer puis valider sa réponse ; points selon le moment du clic et celui de la validation, validation d'office à la fin du temps | rooms | ✅ |
| SAL-09 | Bulle sur toutes les pages pour revenir au salon actif en un clic | rooms | ✅ |
| SAL-10 | L'hôte choisit la difficulté (de plus en plus difficile, facile, moyen, difficile) et le nombre de questions (3 à 30) | rooms, culture | ✅ |

## Cours à plusieurs auteurs
Demandés par Timothe le 2026-12-29 (« on co-auteur un cours et on utilise les IA des 2 (ou plus) […] pour que ce soit équitable »). Maquette validée le même jour.

| ID | Fonctionnalité | Module | État |
|---|---|---|---|
| COA-01 | Inviter jusqu'à 5 co-auteurs par pseudo (à la création ou plus tard) ; chacun accepte, avec ou sans prêter son IA, et fixe sa limite en dollars pour ce cours ; tous font écrire, ajoutent des documents et réorientent, seul le créateur invite, retire, partage, publie ou supprime | courses | ✅ |
| COA-02 | Une leçon chacun, peu importe qui l'ouvre : l'IA qui a le moins servi écrit la suivante (le plan compte pour un tour) ; relecture et corrections automatiques restent à l'IA qui a écrit ; une IA en panne ou à sa limite passe son tour | courses, ai | ✅ |
| COA-03 | « Écrire mes 3 prochaines leçons » : son IA prend de l'avance, les autres rattrapent (utile avec un abonnement Claude, qui ne sert que ce que son titulaire lance) | courses | ✅ |
| COA-04 | Révision d'un cours à plusieurs : le tour change à chaque séance, la même IA la mène jusqu'au bout | coach | ✅ |
| COA-05 | Co-auteurs dans l'app mobile | mobile | ⬜ |

## Administration du site
Demandée par Timothe le 2026-12-29 (« est ce que j'ai un espace admin »), maquette validée le même jour. Page `/administration`, dans le menu de l'avatar du seul administrateur.

| ID | Fonctionnalité | Module | État |
|---|---|---|---|
| ADM-01 | Comptes : liste, recherche, dernière visite, nombre de cours et de lecteurs ; bloquer le partage (plus de publication, de partage ni d'invitation ; liens coupés, parcours sortis du catalogue) ; suspendre (plus de connexion ni d'IA prêtée ou empruntée, réversible) | admin | ✅ |
| ADM-02 | Supprimer un compte (nom recopié pour confirmer), en gardant ou non ses parcours du catalogue, qui passent alors à l'administrateur | admin | ✅ |
| ADM-03 | Lien de nouveau mot de passe à usage unique (24 h), à envoyer soi-même | admin, auth | ✅ |
| ADM-04 | Cours partagés : retirer du catalogue ou couper le lien avec une raison montrée à l'auteur, qui ne peut plus partager ce cours tant que ce n'est pas levé | admin | ✅ |
| ADM-05 | Signalements : bouton « Signaler ce cours » dans le catalogue, questions de Culture G signalées à remettre ou à laisser retirées | admin | ✅ |
| ADM-06 | Inscriptions ouvertes ou fermées depuis le site ; journal des actions d'administration | admin | ✅ |
| ADM-07 | Autoriser les mots de passe non sécurisés (4 caractères au moins), désactivé par défaut | admin, auth | ✅ |
| ADM-08 | Configurer les services de connexion depuis le site : adresse de retour à copier, étapes, identifiant et secret (chiffré, jamais réaffiché) vérifiés à l'enregistrement | admin, auth | ✅ |
| ADM-09 | Onglet « Culture G » : tous les sujets et toutes les questions avec réponses sans jouer, rangement à la main, « Vérifier l'organisation » par l'IA avec propositions à valider, déplacements de l'IA annulables | admin, culture | ✅ |
| ADM-10 | Rôle « Rédacteur de quiz », donné ou retiré par l'administrateur : prépare le défi et écrit des questions, aucun autre droit | admin, culture | ✅ |

## Amis et classements
Demandés par Timothe le 2026-12-29 (« un système d'ami, et un petit leaderboard, pour la culture G, les cours, le global, etc. »).

| ID | Fonctionnalité | Module | État |
|---|---|---|---|
| AMI-01 | Demande d'ami par pseudo, à accepter ou refuser (sur `/amis` et l'accueil) ; annuler une demande, retirer un ami ; joueurs croisés en salon proposés | friends | ✅ |
| AMI-02 | Classements entre amis : global (tous les XP), cours, culture G, révisions, sur la semaine, le mois ou depuis toujours ; score au défi du jour | friends | ✅ |
| AMI-03 | Petit classement de la semaine sur l'accueil, dès qu'on a un ami | friends | ✅ |
| AMI-04 | Inviter un ami dans un salon en un clic | friends, rooms | ✅ |
| AMI-06 | Classement de tout le site : consultable par tous, seuls ceux qui l'acceptent y apparaissent (non par défaut, retrait à tout moment) ; 50 premiers, plus soi et celui juste devant | friends | ✅ |
| AMI-07 | Champ « pseudo » avec une liste : les amis dès le clic, puis les autres comptes ; dit si le pseudo existe (prêter une IA, inviter un co-auteur) | friends | ✅ |
| AMI-05 | Amis et classements dans l'app mobile | mobile | ⬜ |

## Cartes de mémorisation (maquette M10)

Demandées par Timothe le 2026-12-19 (Quizlet parmi ses références « par cœur »). Pas de chrono.

| ID | Fonctionnalité | Jalon | État |
|---|---|---|---|
| MEM-01 | Cartes recto-verso d'un cours (question, réponse, indice, notion, leçon d'origine) ; les cartes de l'auteur appartiennent au cours (vues par ses lecteurs), celles d'un lecteur lui restent | cartes | ✅ |
| MEM-02 | L'IA économique (sinon la principale) écrit 3 à 8 cartes par leçon écrite qui n'en a pas encore, en arrière-plan, par paquets de 4 leçons ; erreur affichée, relance possible | cartes | ✅ |
| MEM-03 | Répétition espacée par compte (SM-2 simplifié) : « Je ne savais pas » → dans 1 min (revient dans la séance), « Hésitant » → demain ou un peu plus tard, « Je savais » → 4 jours puis × facilité ; maîtrisée à 21 jours ; 1 XP par carte et par jour | cartes | ✅ |
| MEM-04 | Ajouter, modifier, supprimer ses cartes (l'auteur : celles du cours) | cartes | ✅ |
| MEM-05 | Paquet du cours `/courses/{id}/cartes` : séance (cartes dues puis 10 nouvelles), état du paquet (maîtrisées, en apprentissage, nouvelles), révisions des 7 prochains jours, liste des cartes | cartes | ✅ |
| MEM-06 | Séance recto-verso : carte qui se retourne (clic, Espace), réponses au clavier (1, 2, 3) avec le délai sur chaque bouton, bilan de fin | cartes | ✅ |
| MEM-07 | Page `/cartes` (tous les paquets, cours sans cartes) sous « Révisions » ; cartes à revoir sur l'accueil ; lien depuis la page du cours | cartes | ✅ |
| MEM-08 | Autres modes de la maquette : Apprendre, Associer, Écrire, Test | plus tard | ⬜ |

## Instances à la demande payantes (conception, voir `docs/INSTANCES-PAYANTES.md`)

| ID | Fonctionnalité | Jalon | État |
|---|---|---|---|
| PAY-02 | Solde prépayé et journal des mouvements (recharge, réserve, débit, remboursement) | instances-payantes | ⬜ |
| PAY-03 | Recharge par un prestataire de paiement (page hébergée, webhook signé) | instances-payantes | ⬜ |
| PAY-04 | Administrateur jamais facturé, usages notés « pris en charge par l'admin » | instances-payantes | ⬜ |
| PAY-05 | Modes `off` / `sandbox` / `live`, crédit de test en staging | instances-payantes | ⬜ |
| INS-01 | Fournisseur OVH Public Cloud (et faux fournisseur pour les tests et le staging) | instances-payantes | ✅ |
| INS-02 | Instance jetable pour les scripts libres de l'IA : réseau coupé pour le script, pas d'accès au VPS, entrée/sortie par liens présignés de l'Object Storage | instances-payantes | 🟡 |
| INS-03 | Estimation et coût réel (admin, sans paiement) ; réserve et débit sur un solde (après PAY-*) | instances-payantes | 🟡 |
| INS-04 | Ramasse-miettes des instances et plafonds (durée, instances simultanées, dépense du mois) | instances-payantes | ✅ |
| INS-05 | Atelier : exécuteur « instance OVH » à côté des outils fixes | instances-payantes | ⬜ |
| GPU-01 | IA open source via OVH AI Endpoints : connexion avec la clé du compte (✅) ; payée en crédits Cursus sans clé (après PAY-*) | instances-payantes | 🟡 |
| GPU-02 | Session GPU réservée (admin) : instance GPU avec vLLM derrière HTTPS, arrêt à la fin de la durée ou sur demande | instances-payantes | 🟡 |
| GPU-03 | Fournisseur d'IA « Grand modèle open source sur GPU OVH » : modèle avec sa taille, GPU parmi ceux autorisés par l'admin ou choix automatique selon la taille, prix à l'heure et temps de mise en marche affichés | instances-payantes | 🟡 |
| INS-06 | Instances de script demandées par l'IA elle-même : validation de l'utilisateur, sauf validation automatique sous un montant ; demande expirée au bout d'une heure. Les sessions de modèles sur GPU (GPU-03) se lancent seulement par l'utilisateur | instances-payantes | 🟡 |
| INS-07 | Script de l'IA sur instance GPU pour un calcul en parallèle (rare) : GPU autorisés seulement, paquets GPU (torch, cupy, numba), à valider comme INS-06 | instances-payantes | 🟡 |

## Révision d'examen

Demandée par Timothe le 2026-12-20 : réviser un cours pour un examen, pas devenir expert. L'essentiel d'abord sur tout le cours, puis les détails si on veut.

| ID | Fonctionnalité | Jalon | État |
|---|---|---|---|
| EXA-01 | Forme « Révision d'examen » à la création : pas de niveau à choisir, l'IA prend celui du cours révisé (sujet et documents) et suit son découpage en chapitres (2 à 12), plus 0 à 3 sujets « pour aller plus loin » (connaissances pointues) | révision | ✅ |
| EXA-02 | Chapitre en deux parties : l'essentiel (1 à 2 sections courtes avec un test, qui font avancer), l'examen du chapitre (facultatif), puis les détails (0 à 3 sections sans test, facultatives, jamais bloquantes) ; pas de résumé express | révision | ✅ |
| EXA-03 | Tour de l'essentiel de tout le cours d'abord : l'essentiel franchi (tests réussis) valide le chapitre et ouvre le suivant ; « Reprendre » et « étape suivante » passent d'essentiel en essentiel, puis examens et détails | révision | ✅ |
| EXA-04 | Lever l'ordre imposé (par compte, sur la page du cours) : tout s'ouvre, pour ce qu'on connaît déjà ; réversible | révision | ✅ |
| EXA-05 | Leçons de révision courtes et droites au but, un peu de pratique si le sujet s'y prête, fiche « à retenir » en fin de leçon ; tests courts (4 à 6 questions). Toutes les leçons (aussi hors révision) évitent les détails qui servent peu | révision | ✅ |
| EXA-06 | Révision d'examen dans l'app mobile | plus tard | ⬜ |
| EXA-07 | « Cours » et « Révision d'examen » ne font plus qu'une forme, « Cours » (demande du 2026-12-21) : à la création, seulement « Parcours » ou « Cours » ; un cours a le fonctionnement de la révision (EXA-02 à 05 : essentiel puis détails, tour de l'essentiel, ordre levable) avec les mini-niveaux et un document = ses chapitres (CRS-08, CRS-10) ; niveau « Choisi par l'IA » par défaut (celui du cours suivi), ou choisi par l'élève ; les révisions existantes deviennent des cours, « revision » reste accepté en entrée (anciens clients) | révision | ✅ |

## Révision avec l'assistant

Demandée par Timothe le 2026-12-20 : à côté du parcours normal, un assistant qui mène toute la révision (rappels, leçons, exercices), s'adapte à la vitesse (réviser vite une partie) et au niveau de l'élève.

| ID | Fonctionnalité | Jalon | État |
|---|---|---|---|
| ASR-01 | Séance de révision menée par l'IA, pour tout cours : périmètre (tout le cours, ou un niveau / chapitre), rythme (rapide, normal, approfondi, changeable en route), objectif libre ; chaque tour : rappel de l'essentiel des leçons et 0 à 3 blocs (exercices notés, formule, graphique, schéma), réponses rapides proposées | révision | ✅ |
| ASR-02 | Adaptation : l'IA reçoit le plan avec l'état de chaque leçon (faite, score), la maîtrise des notions, le profil, le contenu des leçons du moment, les extraits des documents et toute la séance (résultats des exercices) ; elle accélère sur ce qui est su, reprend autrement ce qui est raté ; ce qu'elle apprend de durable va dans le profil | révision | ✅ |
| ASR-03 | Séances gardées et reprises (liste par cours), avancement (leçons revues / à revoir, score), bilan en fin de séance (« Terminer et faire le bilan ») ; 1 XP par exercice juste | révision | ✅ |
| ASR-04 | Accès : bouton sur la page d'un cours (en tête pour une révision d'examen, carte « Réviser avec l'assistant » pour tous) et sur la page d'un niveau / chapitre (périmètre déjà choisi) | révision | ✅ |
| ASR-05 | Faire le point d'abord (conseillé, décochable) : court échange sur ce que l'élève sait et ce qui compte (forme de l'examen, chapitres importants), petit test de 3 à 6 questions dont une ouverte, puis plan de révision rangé (essentiel, points faibles, à consolider, acquis), suivi et mis à jour pendant la séance ; le point est borné (plan exigé après 7 tours) | révision | ✅ |
| ASR-06 | Questions à réponse ouverte posées par l'assistant et corrigées par l'IA (même correction que les leçons : note, trouvé, manqué, méthode), sans image ni atelier | révision | ✅ |
| ASR-07 | Fiche de révision écrite par l'IA d'après le plan, les leçons et la séance, modifiable en discutant (demande libre ou idées toutes faites) ; mise en page de vraie fiche A4 (refaite le 2026-12-21) : case « L'essentiel » en haut à gauche, « Pièges » en haut à droite, parties numérotées avec leur importance, formules encadrées, exemples, cases « À savoir par cœur » et « Teste-toi » ; aperçu des pages du PDF affiché d'office, PDF téléchargé directement (sans la fenêtre d'impression), aucune partie coupée entre deux pages | révision | ✅ |
| ASR-08 | Course contre la montre : retirée le 2026-12-21 à la demande de Timothe (le mini cours ASR-12 et son test restent) | révision | ➖ |
| ASR-09 | « Réviser avec l'assistant » devient le bouton principal d'un cours et d'un niveau / chapitre (le parcours et la révision d'examen restent en option) ; choix du chapitre au départ | révision | ✅ |
| ASR-10 | IA des assistants : une IA par défaut dans Réglages pour la révision (la même pour un cours et une révision d'examen, UI-22) et l'assistant (discussion globale ou d'un cours), choisie parmi les IA de secours dans leur ordre, avec le fournisseur ; modifiable dans la discussion (gardée avec la séance de révision) | révision | ✅ |
| ASR-11 | Révision avec l'assistant dans l'app mobile | plus tard | ⬜ |
| ASR-14 | Refonte du 2026-12-21 : « faire le point » une fois par cours (séance « point », bilan durable repris par chaque séance, carte sur la page du cours) ; plan de révision sur le côté, toujours visible, mis à jour avec les réponses : niveau actuel de l'élève sur la partie révisée, et pour chaque point son importance, le niveau de l'élève et où il est ; un cours n'a ni niveau à choisir ni rien d'écrit à l'avance (pas de « Suivre le parcours », « Tout générer », ordre à lever) ; anciens cours convertis à la mise à jour ; importance sur 4 (essentiel, important, moyen, secondaire), niveau sur 6 (maîtrisé, acquis, en cours, fragile, raté, à voir ; jauge de 5 cases avec son nom) | révision | ✅ |
| ASR-13 | Un cours se révise avec l'assistant en naviguant comme un parcours (demande du 2026-12-21) : grands chapitres (5 visés, plus si besoin), chacun découpé en petits chapitres ; bouton « Réviser » pour tout le cours, un grand chapitre ou un petit chapitre ; le choix de la partie disparaît de la séance ; en cliquant on reprend une séance de cette partie ou on en commence une nouvelle (consigne de départ sur plusieurs lignes) ; l'assistant connaît la réussite de l'élève dans les autres chapitres et tout le cours ; l'IA de départ est celle des Réglages (ou une IA de secours), changeable dans la discussion | révision | ✅ |
| ASR-12 | Mini cours de révision : leçon très condensée de tout le périmètre (texte, formules, graphiques, schémas, l'essentiel et les points faibles d'abord) puis un test de 6 à 10 questions qui résume tout, à relire quand on a déjà tout révisé ; meilleur score gardé, réécrit à la demande, XP une fois par séance | révision | ✅ |

## EXE : aide aux exercices (assistant de discussion)

Demandée par Timothe le 2026-12-21 : un assistant pour faire des exercices, qui conseille et aide en cas de difficulté, sans jamais faire l'exercice seul sans demande explicite ; un dossier de fichiers propre à chaque exercice, que le reste du cours et les autres exercices peuvent consulter sans en dépendre ; de vrais échanges (pas des questions et des tests) ; plus de formats de fichiers ; partage du cours = les exercices sans la discussion ni les résultats, partage de l'exercice à part possible pour qui a déjà le cours ; outils préfaits et OVH.

| ID | Fonctionnalité | Jalon | État |
|---|---|---|---|
| EXE-01 | Exercices d'un cours : titre, énoncé (Markdown), chapitre lié, « suite de » un autre exercice ; dossier de fichiers (sujet / mon travail), fichier gardé tel quel et téléchargeable, avancement à faire / en cours / fait ; section « Exercices » sur la page du cours | — | ✅ |
| EXE-02 | Assistant de discussion de l'exercice : conseille d'abord, relit le travail, indices gradués ; solution complète seulement après le bouton « Voir la solution » confirmé (sinon l'IA est priée de réécrire, puis la réponse est retenue par le serveur) ; IA choisie dans la discussion ; discussion gardée, effaçable | — | ✅ (vraie IA non vérifiée) |
| EXE-03 | Plus de formats : code et données lus comme du texte (.sql, .c/.cpp/.h, .py, .java, .js/.ts, .rs, .go, .csv, .json, .ipynb, Makefile…, indentation gardée), PDF, DOCX ; tout autre fichier (image, archive) gardé tel quel ; aussi pour les documents d'un cours | — | ✅ |
| EXE-04 | Contexte croisé : l'assistant voit l'exercice précédent (suite) avec ses fichiers et les autres exercices du cours ; le tuteur et la révision avec l'assistant voient les exercices comme contexte facultatif (ce que le prof attend, niveau), jamais indispensable | — | ✅ |
| EXE-05 | Partage : partager le cours donne les exercices de l'auteur (énoncé, fichiers du sujet), jamais sa discussion, son travail ni son avancement ; partage à part d'un exercice (discussion, travail, avancement, en lecture seule) à une personne qui a déjà le cours ; un lecteur ajoute ses propres exercices, à lui seul | — | ✅ |
| EXE-06 | Outils préfaits de l'assistant, en processus jetable sans réseau : base SQLite bâtie avec les .sql / .csv du dossier (ATTACH refusé), outils d'image de l'atelier (infos, zoom, retouche) ; au plus 3 par réponse, montrés sous la réponse | — | ✅ |
| EXE-07 | Outils sur instance OVH jetable (compiler et lancer du C++, scripts libres) proposés par l'assistant, avec accord de l'élève | après milestone/ovh | ⬜ |
| EXE-08 | Exercices dans l'app mobile | plus tard | ⬜ |
| EXE-09 | Création avec le seul nom de l'exercice (énoncé, documents ou discussion ensuite dans sa page) ; chapitre trouvé par l'IA à partir de l'énoncé, des fichiers ou de la discussion, jamais par-dessus un choix fait à la main | — | ✅ |

## CLA : écrire ses cours depuis son app d'IA (Claude, Codex, Gemini…)

Le cours se crée sur le site ; l'élève ajoute Cursus à son Claude (connecteur) et lui demande de l'écrire, avec son propre abonnement. Cursus ne reçoit aucun accès à son compte Claude.

| ID | Fonctionnalité | Jalon | État |
|---|---|---|---|
| CLA-01 | Connecteur Cursus pour Claude (serveur MCP `/api/mcp`, OAuth 2.1 avec PKCE) : page d'accord, accès limité aux cours confiés à Claude par ce compte, connexions visibles et coupées dans Réglages | — | 🟡 |
| CLA-02 | « Qui écrit le cours ? » à la création : Claude dans l'app (proposé d'office à un compte sans IA) ou les IA de Réglages ; page d'attente avec les étapes et le message à coller, avancement en direct, arrêt, changement d'avis dans les deux sens | — | ✅ |
| CLA-03 | Claude discute des attentes puis écrit le plan et le nombre de leçons choisi (1 à 20 ; tests, résumé express et examen suivent), reprend où il s'était arrêté, commence à un niveau donné ou réécrit une leçon | — | 🟡 |
| CLA-04 | Mêmes consignes, contrôles et relecture qu'un cours écrit par le serveur : contenu refusé renvoyé avec l'erreur (4 essais), relecture par l'IA de revue du compte si elle existe, sinon par Claude, corrections comprises | — | ✅ |
| CLA-05 | Connecteur ouvert aux autres apps (demande de Timothe du 2026-12-30) : étapes pour Claude, Codex, Gemini (Antigravity, Gemini CLI) et Mistral, étapes générales pour toute app qui gère les serveurs MCP ; page d'accord qui dit où part l'accès, avec confirmation pour un site inconnu ; longues consignes données en plusieurs parties | — | 🟡 |

## Plus tard

| ID | Fonctionnalité | Jalon | État |
|---|---|---|---|
| REV-01 | Aide à la révision (répétition espacée sur les exercices ratés) | plus tard | ⬜ |
| REV-02 | Planning d'apprentissage / de révision | plus tard | ⬜ |
| PAY-01 | Options de paiement (détaillé en PAY-02 à 05, voir `docs/INSTANCES-PAYANTES.md`) | plus tard | ⬜ |
