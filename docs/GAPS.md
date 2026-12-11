# Manques et non vérifié

- **Lancement complet en conteneurs** : les images se construisent en CI (job `docker` vert), mais `docker compose up` avec les trois services n'a pas encore été lancé de bout en bout.
- **Revuo** : non configuré, mode d'installation à connaître (voir QUESTIONS).
- **Protection de `main`** : à activer par Timothe (Settings → Branches : interdire le push direct, exiger une PR).
