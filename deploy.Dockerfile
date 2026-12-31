# Fichiers de déploiement d'une version (compose, scripts, modèle nginx), publiés par la CI à
# côté des images : le serveur n'a pas besoin du dépôt. Voir docs/DEPLOIEMENT.md.
FROM busybox:1.37
COPY compose.prod.yaml compose.host-nginx.yaml compose.build.yaml /bundle/
COPY deploy/install.sh deploy/update.sh deploy/copie-prod.sh deploy/importer-instance.sh deploy/versions.sh /bundle/deploy/
COPY deploy/nginx/cursus.conf.template deploy/nginx/cloudflare-ips.default /bundle/deploy/nginx/
ARG VERSION=local
# Dépôt du code : update.sh y trouve le dernier commit d'une branche (update.sh dev).
ARG SOURCE=https://github.com/TimotheSandt/Cursus
RUN echo "$VERSION" >/bundle/deploy/VERSION && echo "$SOURCE" >/bundle/deploy/SOURCE
