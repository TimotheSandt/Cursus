# Déployer Cursus sur un serveur

Cursus tourne sur un serveur Linux (VPS, par exemple OVH) avec Docker. nginx reçoit tout le
trafic HTTPS et le répartit : `/api/` vers l'API FastAPI, le reste vers le site Next.js.
Cloudflare est devant (DNS proxifié) et chiffre jusqu'au serveur avec un certificat d'origine.
La base PostgreSQL, l'API et le site ne sont pas exposés directement.

```
Navigateur ── HTTPS ──> Cloudflare ── HTTPS (certificat d'origine) ──> nginx :443
                                                                     ├─ /api/ → backend :8000 → db
                                                                     └─ /     → frontend :3000
```

## 1. Une fois, chez Cloudflare

1. **DNS** : un enregistrement `A` (et `AAAA` si le serveur a une IPv6) pour ton sous-domaine,
   pointant vers l'IP du serveur, **proxifié** (nuage orange).
2. **SSL/TLS > Vue d'ensemble** : mode **Full (strict)**.
3. **SSL/TLS > Serveur d'origine > Créer un certificat** : garder RSA, ajouter ton domaine,
   valider. Copier le certificat et la clé privée dans deux fichiers sur le serveur, par exemple
   `/etc/ssl/cloudflare/cursus.pem` et `/etc/ssl/cloudflare/cursus.key`
   (`chmod 600` sur la clé). La clé n'est affichée qu'une fois.

## 2. Sur le serveur

Prérequis : Docker avec le plugin `docker compose`, `git`, `openssl`, ports 80 et 443 ouverts.
Si le serveur a déjà un nginx qui sert d'autres sites, le script s'y intègre (voir plus bas) ;
sinon il lance son propre nginx dans un conteneur.

```bash
git clone https://github.com/TimotheSandt/Cursus.git && cd Cursus
./deploy/install.sh
```

Le script demande :

| Question | Exemple | Ce qu'il en fait |
|---|---|---|
| Adresse du site | `cursus.mondomaine.fr` (une URL complète marche aussi) | remplace `__DOMAIN__` dans la config nginx, règle l'URL de l'API du site et le CORS |
| Chemin du certificat | `/etc/ssl/cloudflare/cursus.pem` | vérifie qu'il est lisible, valide, et qu'il va avec la clé |
| Chemin de la clé privée | `/etc/ssl/cloudflare/cursus.key` | monté en lecture seule dans nginx |
| Réserver l'accès à Cloudflare | `oui` (défaut) | nginx coupe toute connexion qui ne vient pas d'une IP Cloudflare : impossible de contourner Cloudflare (pare-feu, limites) en visant l'IP du serveur |
| nginx à utiliser | `hote` si nginx est déjà installé, sinon `conteneur` | `hote` : Cursus devient un site de plus du nginx du serveur ; `conteneur` : nginx dans Docker (ports 80 et 443 libres) |
| Ports locaux de l'API et du site (`hote` seulement) | `8000` et `3000` | ports sur `127.0.0.1` où nginx joint les conteneurs ; à choisir libres |
| E-mail de ton compte administrateur | `toi@exemple.fr` | ce compte (à créer ensuite sur le site) est le seul à pouvoir utiliser un abonnement Claude |
| Inscriptions ouvertes à tous | `oui` (défaut) | `non` : plus personne ne peut créer de compte |
| Mot de passe du site (nginx) | `non` (défaut) | barrière supplémentaire avant toute page ; inutile si le site est ouvert à tous |

Puis il construit les images, démarre les conteneurs et vérifie que l'API répond, et, si l'accès
est réservé à Cloudflare, qu'une requête directe au serveur est bien coupée. Le mot de passe de la base est généré une fois et gardé dans `deploy/.env` ; la clé de chiffrement
des clés d'IA (`SECRET_KEY`) est générée une fois dans `backend/.env`. **Ne jamais la changer ni
la perdre** : les clés enregistrées par les utilisateurs deviendraient illisibles (ils devraient
les ressaisir). Sauvegarde `backend/.env` et `deploy/.env`.

Ensuite, ouvre le site et **crée ton compte avec l'e-mail administrateur** donné au script.

Fichiers générés (non versionnés) : `deploy/.env`, `backend/.env`, `deploy/nginx/cursus.conf`,
`deploy/nginx/cloudflare-*.inc`, `deploy/nginx/htpasswd`, `deploy/nginx/basic-auth.inc`.

### Sans questions (automatisation)

```bash
CURSUS_DOMAIN=cursus.mondomaine.fr \
SSL_CERT_PATH=/etc/ssl/cloudflare/cursus.pem SSL_KEY_PATH=/etc/ssl/cloudflare/cursus.key \
CLOUDFLARE_ONLY=oui ADMIN_EMAIL=toi@exemple.fr ALLOW_REGISTRATION=oui SITE_PASSWORD=non \
./deploy/install.sh --non-interactive
```

Ajouter `NGINX_MODE=hote BACKEND_PORT=8000 FRONTEND_PORT=3000` pour le nginx du serveur.
`ALLOW_REGISTRATION` ne compte plus dès que les inscriptions ont été ouvertes ou fermées dans l'espace admin du site.
`--no-start` écrit seulement la configuration. `HTTP_PORT` et `HTTPS_PORT` changent les ports du serveur (80 et 443 par défaut).

## Avec le nginx déjà installé sur le serveur

Réponse `hote` à la question « nginx à utiliser ». Le script :

- publie le frontend et l'API sur `127.0.0.1` seulement (ports choisis), sans conteneur nginx ;
- écrit le site dans `/etc/nginx/sites-available/cursus.conf` (lien dans `sites-enabled` ;
  `/etc/nginx/conf.d/cursus.conf` si ce dossier n'existe pas) et ses fichiers inclus dans
  `/etc/nginx/cursus/` ; le certificat est lu à son emplacement ;
- lance `nginx -t`, puis recharge nginx. Si `nginx -t` échoue, l'ancienne configuration de
  Cursus est remise : les autres sites ne sont jamais coupés.

Il a besoin de `sudo` (ou d'être lancé en root) pour écrire dans `/etc/nginx`. Les réglages
qui s'appliquent à tout nginx portent un nom propre à Cursus (`$cursus_from_cloudflare`,
zone `cursus`…) et la vraie IP Cloudflare n'est restaurée que dans le site de Cursus : rien ne
change pour les autres sites. HTTP/2 est déclaré selon la version de nginx (avant ou après
1.25.1).

Passer de `conteneur` à `hote` : relancer le script et répondre `hote` ; il arrête le conteneur
nginx pour libérer les ports 80 et 443.

## Mettre à jour

```bash
./deploy/update.sh          # version actuelle : dernier état de la branche, sans question
./deploy/update.sh dev      # passe sur une autre branche (ex. dev) puis met à jour
./deploy/update.sh v0.2.0   # passe sur une version publiée (tag)
./deploy/update.sh 1a2b3c4  # passe sur un commit précis, pour le tester
./deploy/update.sh --keep # pose seulement les questions qui n'ont pas encore de réponse
```

Le script reprend les réponses déjà enregistrées (`deploy/.env`, `backend/.env`, mot de passe
du site), récupère ou construit les images, redémarre les conteneurs et recharge nginx. Il
s'arrête si des fichiers du dépôt ont été modifiés à la main. Pour changer une réponse
(domaine, certificats, ports, registre…), relancer `./deploy/install.sh`.

Option `--keep` (`-y`), pour `install.sh` comme pour `update.sh` : toutes les réponses déjà
enregistrées sont reprises sans les redemander, et seules celles qui manquent sont posées (par
exemple une question ajoutée par une nouvelle version). Sans elle, `update.sh` ne pose aucune
question et s'arrête s'il manque une réponse ; `install.sh` repose toutes les questions, avec
les réponses précédentes proposées par défaut.

Les migrations de la base sont appliquées au démarrage de l'API.

### Anciennes versions (images)

Avec un registre, chaque mise à jour télécharge les images de la nouvelle version (environ
3 Go avec les couches partagées). Après chaque mise en service réussie, `install.sh` (donc
`update.sh`) note la version dans `deploy/.versions` puis supprime les images des versions
plus anciennes : seules l'actuelle et les `KEEP_VERSIONS` plus récentes (2 par défaut)
restent, pour pouvoir revenir en arrière avec `./deploy/update.sh <version>`.

```bash
./deploy/versions.sh list            # date de mise en service, taille, ce que le nettoyage ferait
./deploy/versions.sh remove 1a2b3c4  # supprime les images de cette version
./deploy/versions.sh clean           # applique le nombre gardé (ou : clean 0)
./deploy/versions.sh keep 3          # garde 3 versions en plus de l'actuelle (« all » : aucune suppression)
./deploy/versions.sh data            # taille des données : volume de la base, base, plus grosses tables
```

Chaque instance (prod, staging) a sa propre liste et son propre nombre de versions gardées :
`list` dans `/opt/cursus-staging` ne montre que les versions mises en service par la staging,
et celles de la prod ne sont ni listées ni touchées (une ligne dit combien il y en a). Une
version mise en service par les deux reste tant que l'une la garde. Les autres instances sont
trouvées par leurs conteneurs (même arrêtés) : après un `docker compose down`, leurs versions
semblent n'appartenir à personne. Ces images qu'aucune instance trouvée n'a mises en service
(téléchargées à la main, antérieures à l'historique, instance arrêtée) sont listées à part et
supprimées seulement par `./deploy/versions.sh clean --orphans` ou `remove`, jamais par le
nettoyage automatique. Jamais supprimées : la version actuelle et une image utilisée par un
conteneur (même arrêté). Seules les images du dépôt `REGISTRY_IMAGES` sont touchées : les autres projets du
serveur, et les données (volumes), jamais. Le cache de construction (`docker builder prune`)
ne concerne que les images construites sur le serveur. Les messages du script sont en anglais.

## Images publiées par la CI (registre)

Au lieu de construire les images sur le serveur, la CI peut les publier sur un registre
Docker ; le serveur les télécharge alors pour la version voulue. Tout tient dans **un seul
dépôt d'images** (Docker Hub gratuit n'en permet qu'un privé) : le backend, le frontend et les
fichiers de déploiement y sont des étiquettes, `backend-v0.2.0`, `frontend-v0.2.0`,
`deploy-v0.2.0`.

1. Créer le dépôt d'images, par exemple sur Docker Hub : *Repositories → Create repository*,
   nom `cursus`, visibilité *Private*. Puis un jeton : *Account settings → Personal access
   tokens → Generate new token*, droits *Read & Write*.
2. Dans GitHub, *Settings → Secrets and variables → Actions* :
   - onglet *Variables* : `REGISTRY_IMAGES` = le dépôt d'images, par exemple
     `docker.io/moi/cursus` (Docker Hub) ou `registre.mondomaine.fr/cursus` ;
   - onglet *Secrets* : `REGISTRY_USERNAME` (l'identifiant Docker Hub) et `REGISTRY_TOKEN`
     (le jeton).
3. À chaque push sur `main`, `dev` ou une branche de jalon `milestone/…`, et seulement si tous
   les tests passent, la CI publie
   les trois images du **dernier commit du push**, étiquetées avec ce commit (7 premiers
   caractères : `backend-1a2b3c4`, `frontend-1a2b3c4`, `deploy-1a2b3c4`). Les branches
   `fix/…` et les PR ne publient rien. Un tag de version
   poussé (`v0.2.0`) publie `backend-v0.2.0`, `frontend-v0.2.0` et `deploy-v0.2.0`, seulement si
   ce commit est sur `main`. Aucune étiquette qui bouge (ni `latest`, ni nom de branche) :
   chaque étiquette désigne une seule version. Sans la variable, cette étape est sautée.
   **Images d'un commit précis, à la demande** (par exemple pour essayer une branche `fix/…`
   sur la staging) : GitHub, *Actions → CI → Run workflow*, champ *Commit* (un commit ou un
   nom de branche), ou en ligne de commande :
   `gh workflow run CI --ref dev -f commit=1a2b3c4`. La CI teste ce commit puis publie
   `backend-1a2b3c4`, `frontend-1a2b3c4` et `deploy-1a2b3c4`. Le commit doit être sur une
   branche du dépôt (pas un commit d'un fork ou d'une PR externe) ; une branche est résolue en
   commit une seule fois, au début, pour que les images soient celles du commit testé.
   (GitHub n'offre ce bouton qu'une fois ce fichier de CI arrivé sur `main`.)
4. Sur le serveur, `./deploy/install.sh` demande le registre : `dockerhub` (par défaut),
   `github` (ghcr.io), `gitlab` (registry.gitlab.com), `quay` (quay.io), `autre` ou `aucun`.
   Pour un registre connu, il suffit de donner l'identifiant (compte ou organisation) et le nom
   du dépôt d'images (`cursus` par défaut) : le script recrée l'adresse, par exemple
   `docker.io/moi/cursus`, qui doit être la même que `REGISTRY_IMAGES` dans GitHub. Avec
   `autre`, il demande l'adresse complète. Viennent ensuite l'identifiant et le jeton de
   connexion, gardés par Docker (`docker login`), pas dans le dépôt. `aucun` construit les
   images sur le serveur.

Ensuite, `./deploy/update.sh v0.2.0` récupère les fichiers de déploiement de cette version et
télécharge ses images, sans rien construire. La version des images suit le code : le tag de
version quand le dépôt est dessus, sinon le commit. `./deploy/update.sh dev` cherche le dernier
commit de `dev` et prend les images de ce commit. Si les images d'une version
n'existent pas (CI pas finie ou en échec), le script s'arrête avant d'écrire la configuration :
rien n'est modifié, ni fichiers ni conteneurs.

L'image du frontend ne dépend pas du domaine : elle appelle l'API sur la même adresse que la
page, et nginx envoie `/api/` vers le backend.

### Serveur sans le dépôt (fichiers de déploiement seuls)

Avec un registre, le serveur n'a pas besoin du code : l'image `<REGISTRY_IMAGES>:deploy-<version>`
contient seulement `compose.prod.yaml`, `compose.host-nginx.yaml`, `compose.build.yaml`,
`deploy/install.sh`, `deploy/update.sh`, le modèle nginx et `deploy/VERSION` (la version des
images à utiliser). Installation de zéro :

```bash
sudo mkdir -p /opt/cursus && sudo chown "$USER" /opt/cursus && cd /opt/cursus
docker login -u moi                            # Docker Hub (jeton comme mot de passe)
docker run --rm docker.io/moi/cursus:deploy-v0.2.0 tar -C /bundle -c . | tar -x
./deploy/install.sh                            # dépôt d'images : docker.io/moi/cursus
```

Mise à jour : `./deploy/update.sh v0.3.0` (ou un commit, ex. `1a2b3c4`, ou `dev` : le script
lit sur GitHub le dernier commit de `dev` et prend ses images, si la CI les a publiées ; le dépôt du code doit être public pour cette recherche, sinon donner le commit) remplace les fichiers de déploiement par ceux de cette version,
puis relance l'installation avec les réponses gardées. Sans argument, il réapplique la version
actuelle. Les réponses (`deploy/.env`, `backend/.env`, configuration nginx générée) ne sont
pas dans l'image et restent en place. Seuls les fichiers du paquet sont remplacés ; un fichier du paquet modifié à la
main depuis la mise à jour précédente est d'abord copié dans `deploy/ancien-<date>/`.

## Données et sauvegarde

La base PostgreSQL est dans le volume Docker `cursus_db-data` : elle reste après un
`docker compose down`, un redémarrage du serveur ou une mise à jour. Elle n'est effacée que
par `docker compose down -v` ou `docker volume rm cursus_db-data`. Les documents importés sont
stockés dans la base. Les clés d'IA des comptes y sont chiffrées avec `SECRET_KEY` de
`backend/.env` : garder ce fichier avec la sauvegarde.

```bash
DC="docker compose --env-file deploy/.env -f compose.prod.yaml"
$DC exec -T db pg_dump -U cursus -Fc cursus > cursus.dump          # sauvegarde
# Restauration dans une installation neuve (après ./deploy/install.sh) :
$DC exec -T db pg_restore -U cursus -d cursus --clean --if-exists < cursus.dump
$DC restart backend
```

**Réinstaller ailleurs en gardant les données** : copier l'ancien `deploy/.env` (mot de passe
de la base) et l'ancien `backend/.env` (`SECRET_KEY`) dans le nouveau dossier *avant*
`./deploy/install.sh`. Le volume porte le nom du projet (`cursus`), pas celui du dossier : la
nouvelle installation retrouve donc la base. Sans l'ancien `deploy/.env`, un nouveau mot de
passe serait généré et l'API ne pourrait plus se connecter à la base existante.
Si l'ancienne installation tourne encore, le script le voit (« L'instance « cursus » tourne
déjà depuis … ») et demande s'il faut la remplacer : répondre `oui` (sans questions :
`REPLACE_INSTANCE=oui`). Les anciens conteneurs sont alors repris par le nouveau dossier.

## Instance de staging (tests sur le même serveur)

Une deuxième instance, par exemple pour essayer un commit de `dev` avant la prod, tourne à
côté de la prod sans y toucher : son propre dossier, son nom d'instance, sa base (volume
`cursus-staging_db-data`), ses conteneurs (`cursus-staging-…`), ses ports locaux et son site
dans le nginx du serveur (`/etc/nginx/sites-available/cursus-staging.conf`). Mode nginx
`hote` obligatoire (la prod occupe déjà 80/443).

**Nom de domaine et certificats** : exemple `staging.cursus.gasshog.fr`.
- Côté serveur : un certificat d'origine Cloudflare qui couvre ce nom (ex. `*.cursus.gasshog.fr`),
  avec ses propres chemins (celui de la prod, `*.gasshog.fr`, ne couvre qu'un niveau).
- Côté visiteurs : le certificat gratuit de Cloudflare (Universal SSL) ne couvre que
  `gasshog.fr` et `*.gasshog.fr`. Pour `staging.cursus.gasshog.fr` en nuage orange, il faut
  un certificat de bord qui couvre ce nom (Advanced Certificate Manager, payant), sinon le
  navigateur affiche une erreur SSL. Alternative gratuite : un nom à un seul niveau, comme
  `cursus-staging.gasshog.fr`, avec le certificat de la prod.
- DNS chez Cloudflare : enregistrement A (`staging.cursus`) vers le serveur, nuage orange.

```bash
sudo mkdir -p /opt/cursus-staging && sudo chown "$USER" /opt/cursus-staging && cd /opt/cursus-staging
docker run --rm docker.io/moi/cursus:deploy-1a2b3c4 tar -C /bundle -c . | tar -x
./deploy/install.sh
#   Nom de l'instance : cursus-staging
#   Adresse du site : staging.cursus.gasshog.fr
#   Certificat et clé : ceux de *.cursus.gasshog.fr
#   nginx : hote ; ports locaux proposés 8001 / 3001 (libres, la prod a 8000 / 3000)
```

Ensuite, pour passer la staging sur un autre commit ou sur le dernier état de `dev` :

```bash
cd /opt/cursus-staging && ./deploy/update.sh 5e6f7a8    # ou : ./deploy/update.sh dev
```

La prod (`/opt/cursus`) ne change pas. La base de staging est vide au départ (créer un compte
dessus), ou bien on y copie les données de la prod pour tester sur du réel :

```bash
cd /opt/cursus-staging && ./deploy/copie-prod.sh /opt/cursus
```

La base de la staging est remplacée par une copie de celle de la prod (comptes, cours,
progression, documents importés). La prod n'est que lue (`pg_dump`). Les sessions ne sont pas
copiées : il faut se reconnecter sur la staging, avec le même mot de passe que sur la prod.
Les clés d'IA des comptes restent utilisables : la `SECRET_KEY` de la prod est reprise dans
`backend/.env` de la staging. Avec `--sans-cles`, elles sont effacées de la copie (à ressaisir
sur la staging). Options : `-y` (sans confirmation), `--no-start` (sans redémarrer). Le code
de la staging doit être au moins aussi récent que celui de la prod (les migrations ne reviennent
pas en arrière) : le script le vérifie avant de rien modifier, et demande sinon de mettre la
staging à jour (`update.sh`).
La copie est d'abord restaurée dans une base temporaire (`cursus_copie`) ; la staging ne bascule
dessus qu'une fois la copie complète. Si quelque chose échoue avant, sa base reste intacte.
L'ancienne base de la staging est gardée sous le nom `cursus_avant_copie` jusqu'à la copie
suivante. Pour y revenir :

```bash
DC="docker compose --env-file deploy/.env -f compose.prod.yaml"
$DC stop backend
$DC exec -T db psql -U cursus -d postgres -1 -c "ALTER DATABASE cursus RENAME TO cursus_copie_rejetee" \
  -c "ALTER DATABASE cursus_avant_copie RENAME TO cursus"
./deploy/install.sh --non-interactive
```

(La `SECRET_KEY` reprise de la prod reste dans `backend/.env` : remettre l'ancienne si les clés
d'IA de la staging doivent redevenir lisibles.)

### Reprendre sur la prod ce qu'on a fait sur la staging

```bash
cd /opt/cursus && ./deploy/importer-instance.sh /opt/cursus-staging
```

Le script demande le compte à importer, montre ce qui serait ajouté, puis demande l'accord avant
d'écrire (`--essai` : montre seulement). Il ajoute au compte du même nom sur la prod ses cours,
sa progression, son XP, ses documents, cartes, séances, exercices et coûts d'IA. Si l'adresse
n'est pas la même des deux côtés : `--compte adresse-staging --vers adresse-prod`.

- **Rien n'est perdu** : aucune suppression, et les données des autres comptes ne changent pas.
- **Même cours des deux côtés** : il est complété, et la version la plus récente de chaque leçon
  gagne (écriture, suggestion appliquée, atelier). Le meilleur score est gardé, comme dans l'app.
  Une carte, une erreur ou une séance de révision suit le dernier côté où elle a servi.
- **Cours régénéré ou réorganisé d'un côté** : les deux versions sont gardées, chacune avec sa
  progression ; la plus ancienne prend le titre « … (version d'avant) » et se supprime à la main.
- **Pas importés** : mot de passe, sessions, clés et réglages d'IA, partages, et ce qui concerne
  le cours d'un autre compte. Le compte doit déjà exister sur la prod.
- La prod doit être en marche et au moins aussi récente que la staging (sinon le script s'arrête
  sans rien modifier) : `./deploy/update.sh <version>` d'abord.
- Relancer le script n'ajoute rien en double. La staging n'est que lue.

La base de la prod est sauvegardée juste avant dans `deploy/sauvegardes/` (à supprimer à la main
quand tout va bien). Pour revenir à cet état (ce qui a été fait depuis sur la prod est perdu) :

```bash
DC="docker compose --env-file deploy/.env -f compose.prod.yaml"
$DC stop backend
$DC exec -T db pg_restore -U cursus -d cursus --clean --if-exists < deploy/sauvegardes/avant-import-….dump
$DC start backend
```

Supprimer la staging : `docker compose --env-file deploy/.env -f compose.prod.yaml down -v`
dans son dossier, puis retirer `cursus-staging.conf` de `sites-enabled` et
`sites-available`, et `sudo systemctl reload nginx`.

Le script refuse de prendre le nom d'une instance qui tourne depuis un autre dossier (sauf
réponse `oui` à la question de remplacement) : une staging mal nommée ne peut pas écraser la
prod.

## Instances OVH jetables (facultatif, administrateur)

Les scripts libres de l'IA tournent sur une instance OVH créée pour eux puis supprimée, jamais
sur ce serveur (conception : `docs/INSTANCES-PAYANTES.md`). Réservé au compte administrateur.
Sans réglage, la fonction est désactivée (`CLOUD_PROVIDER=off`).

1. **Projet Public Cloud séparé** : dans l'espace client OVH, crée un projet dédié (par exemple
   « cursus-jetables »), distinct de celui du VPS. Note son identifiant (`OVH_PROJECT_ID`).
2. **Clés d'API limitées à ce projet** : sur la page de création de jeton de l'API OVH
   (`createToken`), donne seulement les droits `GET`, `POST` et `DELETE` sur
   `/cloud/project/<identifiant>/*`, et `GET` sur `/auth/time`. Reporte les trois valeurs
   dans `OVH_APPLICATION_KEY`, `OVH_APPLICATION_SECRET` et `OVH_CONSUMER_KEY`.
3. **Object Storage** : dans ce projet, crée un utilisateur S3 et un conteneur (Standard, même
   région, par exemple GRA). Reporte `S3_BUCKET`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`,
   `S3_ENDPOINT` (`https://s3.gra.io.cloud.ovh.net`) et `S3_REGION` (`gra`).
4. **Gamme et image** : dans la console de l'API, `GET /cloud/project/<id>/flavor?region=GRA11`
   donne l'identifiant de `b3-8` (`OVH_FLAVOR_ID`), et
   `GET /cloud/project/<id>/image?region=GRA11&osType=linux` celui d'Ubuntu 24.04
   (`OVH_IMAGE_ID`). Garde `OVH_FLAVOR_EUR_PER_HOUR` égal au prix HT de la gamme.
5. **Plafonds** : `CLOUD_MONTHLY_CAP_EUR` (5 € HT par défaut), `CLOUD_MAX_MINUTES`,
   `CLOUD_MAX_RUNNING`.
6. `CLOUD_PROVIDER=ovh`, puis redémarre le backend. Dans Réglages, la section « Instances OVH
   jetables » lance un script d'essai et affiche son résultat et son coût.

**Session GPU (grosse IA open source)** : ajoute `OVH_GPU_IMAGE_ID` (une image avec les
pilotes NVIDIA), `GPU_MAX_HOURS`, et `HF_TOKEN` pour un modèle protégé sur Hugging Face.
Monte `CLOUD_MONTHLY_CAP_EUR` en conséquence. Le quota GPU d'un compte OVH récent est souvent
à demander au support. Les GPU proposés (L4, L40S, H100, 4 × H100, 8 × H200) et leurs prix
sont dans `backend/app/cloud/catalog.py` ; l'identifiant OVH de chacun est lu par l'API dans
la région. Dans Réglages > Instances OVH, coche les GPU autorisés ; dans Réglages > IA, ajoute
le fournisseur « Grand modèle open source sur GPU OVH » (modèle, GPU ou choix automatique,
durée). La session se lance seulement depuis ce fournisseur, par toi. Une IA peut en revanche
demander une instance pour un script (sur processeur, ou sur un GPU autorisé pour un calcul en
parallèle) : validation demandée, sauf validation automatique sous un montant choisi.

Sur le **staging**, mets `CLOUD_PROVIDER=fake` : tout se déroule (estimation, suivi, résultat)
sans créer d'instance ni rien payer. Le serveur supprime chaque minute toute instance
« cursus-job-* » finie ou trop vieille ; vérifie quand même de temps en temps la liste des
instances du projet dans l'espace client.

## Commandes utiles

```bash
DC="docker compose --env-file deploy/.env -f compose.prod.yaml"
$DC ps                 # état des conteneurs
$DC logs -f backend    # journaux de l'API
$DC exec backend .venv/bin/python -m scripts.seed_demo toi@exemple.fr  # cours de démo
$DC down               # arrêt (les données restent dans le volume db-data)
```

## Comptes et clés d'IA

- Aucune IA ne se configure sur le serveur. Chacun crée son compte sur le site (e-mail + mot de
  passe de 10 caractères au moins), puis ajoute **ses propres fournisseurs** dans Réglages :
  clé API Claude, Gemini, OpenAI, Mistral, OpenRouter, Ollama sur son ordinateur via un tunnel,
  ou tout service compatible OpenAI. Le bouton « Tester » vérifie la connexion. Les clés sont
  chiffrées en base (Fernet, avec `SECRET_KEY`), jamais renvoyées en clair, et ne servent qu'à
  leur compte. Chaque compte ne voit que ses cours, ses documents et sa progression.
- **Abonnement Claude** (token de `claude setup-token`) : proposé seulement au compte
  administrateur. Les [conditions d'Anthropic](https://code.claude.com/docs/en/legal-and-compliance)
  interdisent à une application de stocker les identifiants d'abonnement de ses utilisateurs ;
  les autres comptes utilisent une clé API. L'usage par le SDK consomme le crédit « Agent SDK »
  mensuel de l'abonnement.
- **Ollama via un tunnel** : exposer Ollama en https, par exemple
  `cloudflared tunnel --url http://localhost:11434 --http-host-header localhost:11434`, puis
  coller l'adresse `https://…` dans Réglages. Pour un compte normal, l'adresse doit être en https
  et publique ; l'administrateur peut aussi viser une adresse locale (`http://192.168.…`).
- Les cours et documents créés avant l'arrivée des comptes reviennent à l'administrateur dès
  la création de son compte.
- Connexion : cookie de session `HttpOnly`, `Secure`, `SameSite=Lax` (30 jours) ; 10 échecs
  de connexion par adresse IP bloquent les essais pendant 15 minutes.

## Connexion avec Google, GitHub ou Discord

Rien à faire sur le serveur : tout se règle sur le site, dans Administration > Connexion et
journal > Connexion avec un service. Chaque service y donne son adresse de retour à copier et ses
étapes. Le bouton apparaît sur la page de connexion dès que l'identifiant et le secret sont
enregistrés, et disparaît quand on les retire. Le secret est chiffré avec `SECRET_KEY`.

- Adresse de retour : `https://<site>/api/auth/external/<google|github|discord>/callback`.
- Production et staging : ajouter les deux adresses à la même application, puis saisir
  l'identifiant et le secret sur chaque site. Après `copie-prod.sh`, la staging a déjà ceux de la
  production (avec `--sans-cles`, le secret est à ressaisir).
- Google : tant que l'application est « en test », seuls les comptes de test ajoutés dans
  « Audience » peuvent se connecter. La publier suffit : l'e-mail n'est pas une donnée sensible.
  Un changement d'adresse peut prendre de cinq minutes à quelques heures.
- Le serveur doit pouvoir joindre `googleapis.com`, `github.com` et `discord.com`.

## Connecteur pour les apps d'IA

Rien à régler : l'adresse à donner à Claude, Codex, Gemini ou une autre app est `https://<site>/api/mcp` (affichée dans l'app). Claude appelle le site depuis ses serveurs (`160.79.104.0/21`), à travers Cloudflare : si la connexion échoue, regarder Cloudflare > Sécurité > Événements et laisser passer ces adresses (ChatGPT, Mistral et l'app Gemini appellent aussi depuis leurs serveurs ; Codex et Gemini CLI depuis l'ordinateur de l'élève) pour `/api/mcp`, `/api/oauth/` et `/.well-known/oauth-`. Le mot de passe nginx du site, s'il y en a un, ne s'applique pas aux adresses que Claude appelle (la page où l'on donne son accord, elle, reste derrière). Pas de blocage par adresse IP sur ces chemins : tous les élèves y arrivent depuis les mêmes adresses d'Anthropic. Les accords en attente et les écritures en cours sont en mémoire, comme les générations : garder un seul processus uvicorn.

Vérifier : `curl -i -X POST https://<site>/api/mcp` doit répondre `401` avec un en-tête `www-authenticate: Bearer resource_metadata=…`.

## Mot de passe du site (optionnel)

Avec `SITE_PASSWORD=oui`, nginx demande en plus un identifiant et un mot de passe avant toute
page (utile pour une instance privée). La limite de débit de nginx (20 requêtes/s par visiteur)
ne remplace pas un mot de passe long et aléatoire (`openssl rand -base64 24`) ; Cloudflare
Access ou une règle de limitation de débit Cloudflare sont des alternatives.
