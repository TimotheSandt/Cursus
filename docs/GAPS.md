# Manques et non vérifié

- **Lancement complet en conteneurs** : les images se construisent en CI (job `docker` vert), mais `docker compose up` avec les trois services n'a pas encore été lancé de bout en bout.
- **Revuo** : non configuré, mode d'installation à connaître (voir QUESTIONS).
- **Protection de `main`** : à activer par Timothe (Settings → Branches : interdire le push direct, exiger une PR).
- **Appels réels à Claude et Gemini** (IA-01, IA-02) : jamais testés, faute de token / clé dans l'environnement de dev. À vérifier par Timothe avec son `.env`. Risques : schéma de sortie structurée refusé par un fournisseur, délai de génération.
- **Qualité pédagogique des contenus générés** : non évaluée (dépend du point précédent).
- **Glisser-déposer à la souris** (BLK-05) : seul le réordonnancement par flèches a été testé automatiquement.
- **Génération longue** : la requête HTTP attend la fin de la génération (pas de file d'attente ni de progression en direct).
- **Contenus 3D, simulations et mini-jeux générés par l'IA** (BLK-08 à 10) : seuls les exemples écrits à la main sont testés ; la capacité de l'IA à produire des scènes et jeux pertinents reste à vérifier.
- **Rendu 3D sur mobile / GPU faible** : testé seulement avec le rendu logiciel de Chromium (SwiftShader).
- **Tuteur et cours tirés de documents avec une vraie IA** (DOC-03, DOC-04) : testés avec un fournisseur scripté seulement.
- **Recherche par le sens** : la recherche est lexicale (BM25) ; une question formulée avec d'autres mots que le document peut manquer le bon passage. Embeddings prévus (DOC-05) ; le modèle local n'a pas pu être téléchargé dans l'environnement de dev.
- **PDF scannés** : refusés avec un message clair, pas de reconnaissance de texte (DOC-06).
- **Historique du tuteur** : non enregistré, perdu en quittant la leçon.
- **Doublons** : importer deux fois le même fichier crée deux documents.
