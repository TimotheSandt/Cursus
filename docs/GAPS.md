# Manques et non vérifié

- **Images Docker backend et frontend** : `compose.yaml` et les Dockerfile sont écrits mais leur build n'a pas pu être testé dans l'environnement de développement (pas d'accès réseau depuis les builds Docker). Le job CI `docker` doit le prouver.
- **CI** : jamais exécutée tant que la PR n'est pas ouverte.
- **Revuo** : non configuré, mode d'installation à connaître (voir QUESTIONS).
- **Protection de `main`** : à activer par Timothe (Settings → Branches : interdire le push direct, exiger une PR).
