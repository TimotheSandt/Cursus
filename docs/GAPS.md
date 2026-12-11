# Manques et non vérifié

- **Lancement complet en conteneurs** : les images se construisent en CI (job `docker` vert), mais `docker compose up` avec les trois services n'a pas encore été lancé de bout en bout.
- **Protection de `main`** : à activer par Timothe (Settings → Branches : interdire le push direct, exiger une PR).
- **Appels réels à Claude et Gemini** (IA-01, IA-02) : jamais testés, faute de token / clé dans l'environnement de dev. À vérifier par Timothe avec son `.env`. Risques : schéma de sortie structurée refusé par un fournisseur, délai de génération.
- **Qualité pédagogique des contenus générés** : non évaluée (dépend du point précédent).
- **Glisser-déposer à la souris** (BLK-05) : seul le réordonnancement par flèches a été testé automatiquement.
- **Génération longue** : la requête HTTP attend la fin de la génération (pas de file d'attente ni de progression en direct). Pendant ce temps la session SQL (une connexion du pool) reste prise, et les accès SQL synchrones des routes `async` bloquent la boucle d'événements. Tolérable pour un seul utilisateur ; à terme, libérer la session avant l'appel IA ou passer la partie SQL par `run_in_threadpool`.
- **Contenus 3D, simulations et mini-jeux générés par l'IA** (BLK-08 à 10) : seuls les exemples écrits à la main sont testés ; la capacité de l'IA à produire des scènes et jeux pertinents reste à vérifier.
- **Rendu 3D sur mobile / GPU faible** : testé seulement avec le rendu logiciel de Chromium (SwiftShader).
- **Tuteur et cours tirés de documents avec une vraie IA** (DOC-03, DOC-04) : testés avec un fournisseur scripté seulement.
- **Recherche par le sens** : la recherche est lexicale (BM25) ; une question formulée avec d'autres mots que le document peut manquer le bon passage. Embeddings prévus (DOC-05) ; le modèle local n'a pas pu être téléchargé dans l'environnement de dev.
- **PDF scannés** : refusés avec un message clair, pas de reconnaissance de texte (DOC-06).
- **Historique du tuteur** : non enregistré, perdu en quittant la leçon.
- **Doublons** : importer deux fois le même fichier crée deux documents.
- **Mini-jeux (BLK-10), limites du bac à sable** : la CSP bloque réseau, sous-cadres et formulaires, mais ne peut pas empêcher le cadre de naviguer lui-même vers une autre page (`window.location`), ce qui permettrait à un contenu malveillant d'afficher un site tiers dans le cadre. Un jeu peut aussi déclarer `correct: true` sans être joué. Acceptable pour un usage personnel avec du contenu généré pour soi ; à revoir (route dédiée avec CSP en en-tête) si l'app s'ouvre à d'autres.
- **Déploiement réel** (DEP-*) : testé avec un certificat auto-signé et des requêtes locales, pas encore sur un vrai serveur derrière Cloudflare. À vérifier par Timothe au premier déploiement : DNS proxifié, mode « Full (strict) », génération de leçon longue (délai de 600 s côté nginx ; Cloudflare coupe une requête au bout de 100 s sur les offres gratuites, ce qui peut interrompre une génération lente : à surveiller).
- **Verrou de génération** : en mémoire, valable pour un seul processus (un worker uvicorn, comme dans `compose.prod.yaml`). Avec plusieurs workers, passer à un verrou en base.
- **Sauvegardes** : la base est dans le volume Docker `db-data`, sans sauvegarde automatique.
