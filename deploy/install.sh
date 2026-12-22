#!/usr/bin/env bash
# Installe ou met à jour Cursus sur un serveur (VPS) : nginx + certificat d'origine Cloudflare.
# nginx : celui déjà installé sur le serveur (il sert aussi tes autres sites), ou un conteneur.
#
# Usage :
#   ./deploy/install.sh                 # questions interactives, puis démarrage
#   ./deploy/install.sh --no-start      # écrit la configuration sans lancer les conteneurs
#   ./deploy/install.sh --keep          # garde sans les reposer les réponses déjà enregistrées ;
#                                       # seules les questions sans réponse sont posées
#   ./deploy/install.sh --non-interactive
#       (réponses lues dans les variables d'environnement : CURSUS_DOMAIN, SSL_CERT_PATH,
#        SSL_KEY_PATH, CLOUDFLARE_ONLY (oui/non), ADMIN_EMAIL, ALLOW_REGISTRATION (oui/non),
#        SITE_PASSWORD (oui/non), CURSUS_USER, CURSUS_PASSWORD, NGINX_MODE (hote/conteneur),
#        BACKEND_PORT, FRONTEND_PORT, CURSUS_INSTANCE, REPLACE_INSTANCE (oui/non))
#       HTTP_PORT / HTTPS_PORT (80 / 443 par défaut) : ports du serveur, sans question.
#       REGISTRY_IMAGES (dépôt d'images, ex. docker.io/moi/cursus, « aucun » pour construire ici),
#       REGISTRY_USERNAME / REGISTRY_TOKEN (connexion au registre, gardée par Docker),
#       CURSUS_VERSION (dev, main, v0.2.0... : version des images ; par défaut celle du code)
#       KEEP_VERSIONS (anciennes versions gardées en plus de l'actuelle : 2 par défaut, ou
#        « all » ; les autres sont supprimées après chaque mise en service, voir deploy/versions.sh)
#
# Instance : nom des conteneurs, de la base et du site nginx (« cursus » par défaut). Une
# deuxième instance (ex. « cursus-staging », dans un autre dossier) a sa propre base et ses
# propres ports, sans toucher à la première. Voir docs/DEPLOIEMENT.md.
#
# Relancer le script est sans risque : les réponses précédentes sont proposées par défaut et
# le mot de passe de la base est conservé.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEPLOY_ENV="$ROOT/deploy/.env"
BACKEND_ENV="$ROOT/backend/.env"
NGINX_DIR="$ROOT/deploy/nginx"
COMPOSE_BASE=(docker compose --env-file "$DEPLOY_ENV" -f "$ROOT/compose.prod.yaml")

INTERACTIVE=1
START=1
KEEP=0
for arg in "$@"; do
  case "$arg" in
    --non-interactive) INTERACTIVE=0 ;;
    --no-start) START=0 ;;
    --keep | -y) KEEP=1 ;;
    -h | --help)
      sed -n '2,/^[^#]/p' "${BASH_SOURCE[0]}" | sed '$d' | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      echo "Option inconnue : $arg (voir --help)" >&2
      exit 2
      ;;
  esac
done

say() { printf '\033[1m%s\033[0m\n' "$*"; }
fail() {
  printf '\033[31mErreur : %s\033[0m\n' "$*" >&2
  exit 1
}

# Avec --keep, seulement pour une installation existante (deploy/.env présent).
if [ "$KEEP" -eq 1 ] && [ ! -f "$DEPLOY_ENV" ]; then KEEP=0; fi

# Valeur d'une clé dans un fichier KEY=valeur (guillemets simples retirés), vide sinon.
get_kv() {
  local file="$1" key="$2"
  [ -f "$file" ] || return 0
  { grep -E "^${key}=" "$file" || true; } | tail -n 1 | cut -d= -f2- | sed -e "s/^'//" -e "s/'$//"
}

# ask VAR "Question" défaut [secret]
# Ordre de priorité : variable d'environnement, réponse saisie, défaut.
# ask VAR question [défaut] [secret] [vide_ok] : avec --keep, une réponse déjà connue
# (défaut non vide) est gardée sans question ; vide_ok : une réponse vide garde l'existant
# (mot de passe, connexion au registre), donc rien à demander non plus.
ask() {
  local var="$1" question="$2" default="${3:-}" secret="${4:-}" empty_ok="${5:-}" answer=""
  local current="${!var:-}"
  if [ -n "$current" ]; then default="$current"; fi
  if [ "$INTERACTIVE" -eq 1 ] && [ "$KEEP" -eq 1 ] && { [ -n "$default" ] || [ -n "$empty_ok" ]; }; then
    if [ -n "$secret" ] || [ -z "$default" ]; then
      echo "$question : inchangé"
    else
      echo "$question : $default"
    fi
  elif [ "$INTERACTIVE" -eq 1 ]; then
    local hint=""
    if [ -n "$default" ]; then
      if [ -n "$secret" ]; then hint=" [déjà défini, Entrée pour garder]"; else hint=" [$default]"; fi
    fi
    if [ -n "$secret" ]; then
      read -r -s -p "$question$hint : " answer
      echo
    else
      read -r -p "$question$hint : " answer
    fi
  fi
  printf -v "$var" '%s' "${answer:-$default}"
}

# --- Prérequis -----------------------------------------------------------------------------
command -v openssl >/dev/null || fail "openssl est requis (apt install openssl)."
if [ "$START" -eq 1 ]; then
  command -v docker >/dev/null || fail "Docker est requis : https://docs.docker.com/engine/install/"
  docker compose version >/dev/null 2>&1 || fail "Le plugin « docker compose » est requis."
fi

say "Installation de Cursus"
echo "Les réponses entre crochets sont les valeurs par défaut (Entrée pour les garder)."
echo

# --- Instance ------------------------------------------------------------------------------
echo "Nom de l'instance : « cursus » pour le site principal ; un autre nom (ex. cursus-staging)"
echo "pour une instance de test séparée sur le même serveur (sa base, ses conteneurs, son site)."
INSTANCE_DEFAULT="$(get_kv "$DEPLOY_ENV" CURSUS_INSTANCE)"
ask CURSUS_INSTANCE "Nom de l'instance" "${INSTANCE_DEFAULT:-cursus}"
CURSUS_INSTANCE="$(printf '%s' "$CURSUS_INSTANCE" | tr '[:upper:]' '[:lower:]')"
[[ "$CURSUS_INSTANCE" =~ ^[a-z][a-z0-9-]{0,29}$ ]] ||
  fail "Nom d'instance : lettres minuscules, chiffres et tirets, 30 caractères au plus."
# Identifiant pour nginx (zones, variables) : les tirets y sont interdits.
NGINX_ID="${CURSUS_INSTANCE//-/_}"
# nginx du serveur : vhost et fichiers inclus, propres à l'instance.
HOST_INC="/etc/nginx/$CURSUS_INSTANCE"
if [ -d /etc/nginx/sites-available ]; then
  HOST_SITE="/etc/nginx/sites-available/$CURSUS_INSTANCE.conf"
  HOST_LINK="/etc/nginx/sites-enabled/$CURSUS_INSTANCE.conf"
else
  HOST_SITE="/etc/nginx/conf.d/$CURSUS_INSTANCE.conf"
  HOST_LINK=""
fi
# Jamais prendre sans le dire les conteneurs (et la base) d'une instance du même nom lancée
# depuis un autre dossier. Cas normal : réinstallation de la même instance dans un nouveau
# dossier, en gardant sa base.
if command -v docker >/dev/null 2>&1; then
  # Chemins résolus des deux côtés : un dossier atteint par un lien symbolique reste le même.
  ROOT_REAL="$(cd "$ROOT" && pwd -P)"
  OTHER_DIR=""
  while IFS= read -r dir; do
    [ -n "$dir" ] || continue
    if [ "$(realpath -m "$dir" 2>/dev/null || echo "$dir")" != "$ROOT_REAL" ]; then
      OTHER_DIR="$dir"
      break
    fi
  done < <(docker ps -a --filter "label=com.docker.compose.project=$CURSUS_INSTANCE" \
    --format '{{.Label "com.docker.compose.project.working_dir"}}' 2>/dev/null | sort -u || true)
  if [ -n "$OTHER_DIR" ]; then
    echo "L'instance « $CURSUS_INSTANCE » tourne déjà depuis $OTHER_DIR."
    echo "« oui » : ce dossier la remplace (mêmes conteneurs, même base de données)."
    echo "« non » : arrêt ; relance avec un autre nom d'instance pour une instance séparée."
    KEEP_SAVED="$KEEP"
    KEEP=0
    ask REPLACE_INSTANCE "Remplacer l'instance de $OTHER_DIR (oui/non)" "non"
    KEEP="$KEEP_SAVED"
    case "$(printf '%s' "$REPLACE_INSTANCE" | tr '[:upper:]' '[:lower:]')" in
      o | oui | y | yes) ;;
      *) fail "instance « $CURSUS_INSTANCE » déjà utilisée par $OTHER_DIR : choisis un autre nom." ;;
    esac
  fi
fi

echo
# --- Domaine -------------------------------------------------------------------------------
ask CURSUS_DOMAIN "Adresse du site (ex. cursus.mondomaine.fr)" "$(get_kv "$DEPLOY_ENV" CURSUS_DOMAIN)"
# Accepte aussi une URL complète : on garde seulement le nom d'hôte.
CURSUS_DOMAIN="${CURSUS_DOMAIN#http://}"
CURSUS_DOMAIN="${CURSUS_DOMAIN#https://}"
CURSUS_DOMAIN="${CURSUS_DOMAIN%%/*}"
CURSUS_DOMAIN="$(printf '%s' "$CURSUS_DOMAIN" | tr '[:upper:]' '[:lower:]')"
[[ "$CURSUS_DOMAIN" =~ ^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}$ ]] ||
  fail "« $CURSUS_DOMAIN » n'est pas un nom de domaine valide."

# --- Certificats Cloudflare ----------------------------------------------------------------
echo
echo "Certificat d'origine Cloudflare (SSL/TLS > Serveur d'origine > Créer un certificat)."
ask SSL_CERT_PATH "Chemin du certificat (.pem)" "$(get_kv "$DEPLOY_ENV" SSL_CERT_PATH)"
ask SSL_KEY_PATH "Chemin de la clé privée (.pem / .key)" "$(get_kv "$DEPLOY_ENV" SSL_KEY_PATH)"
SSL_CERT_PATH="$(realpath -e "${SSL_CERT_PATH/#\~/$HOME}" 2>/dev/null)" ||
  fail "Certificat introuvable."
SSL_KEY_PATH="$(realpath -e "${SSL_KEY_PATH/#\~/$HOME}" 2>/dev/null)" ||
  fail "Clé privée introuvable."
openssl x509 -in "$SSL_CERT_PATH" -noout 2>/dev/null ||
  fail "$SSL_CERT_PATH n'est pas un certificat PEM lisible."
openssl pkey -in "$SSL_KEY_PATH" -noout 2>/dev/null ||
  fail "$SSL_KEY_PATH n'est pas une clé privée PEM lisible."
[ "$(openssl x509 -in "$SSL_CERT_PATH" -noout -pubkey)" = "$(openssl pkey -in "$SSL_KEY_PATH" -pubout)" ] ||
  fail "Le certificat et la clé ne vont pas ensemble."
openssl x509 -in "$SSL_CERT_PATH" -noout -checkend 0 >/dev/null || fail "Le certificat a expiré."
if ! openssl x509 -in "$SSL_CERT_PATH" -noout -checkhost "$CURSUS_DOMAIN" 2>/dev/null | grep -q "does match"; then
  echo "Attention : le certificat ne couvre pas $CURSUS_DOMAIN (vérifie les noms choisis chez Cloudflare)."
fi

echo
echo "Réserver l'accès à Cloudflare : le serveur refuse toute connexion qui ne passe pas par"
echo "Cloudflare (recommandé ; « non » seulement pour tester sans Cloudflare)."
ask CLOUDFLARE_ONLY "Réserver l'accès à Cloudflare (oui/non)" \
  "$(get_kv "$DEPLOY_ENV" CLOUDFLARE_ONLY)"
CLOUDFLARE_ONLY="$(printf '%s' "${CLOUDFLARE_ONLY:-oui}" | tr '[:upper:]' '[:lower:]')"
case "$CLOUDFLARE_ONLY" in
  o | oui | y | yes) CLOUDFLARE_ONLY=oui ;;
  n | non | no) CLOUDFLARE_ONLY=non ;;
  *) fail "Répondre oui ou non (Réserver l'accès à Cloudflare)." ;;
esac

# --- nginx ---------------------------------------------------------------------------------
echo
HOST_NGINX=0
if command -v nginx >/dev/null 2>&1 && [ -d /etc/nginx ]; then HOST_NGINX=1; fi
NGINX_DEFAULT="$(get_kv "$DEPLOY_ENV" NGINX_MODE)"
if [ -z "$NGINX_DEFAULT" ]; then
  if [ "$HOST_NGINX" -eq 1 ]; then NGINX_DEFAULT=hote; else NGINX_DEFAULT=conteneur; fi
fi
if [ "$HOST_NGINX" -eq 1 ]; then
  echo "nginx est déjà installé sur ce serveur. « hote » : Cursus devient un site de plus de"
  echo "ce nginx (tes autres sites ne changent pas). « conteneur » : Cursus lance son propre"
  echo "nginx, seulement si les ports 80 et 443 sont libres."
else
  echo "Pas de nginx sur ce serveur : Cursus lance le sien dans un conteneur (« conteneur »)."
fi
ask NGINX_MODE "nginx à utiliser (hote/conteneur)" "$NGINX_DEFAULT"
case "$(printf '%s' "$NGINX_MODE" | tr '[:upper:]' '[:lower:]')" in
  hote | hôte | host) NGINX_MODE=hote ;;
  conteneur | container | docker) NGINX_MODE=conteneur ;;
  *) fail "Répondre hote ou conteneur (nginx à utiliser)." ;;
esac
if [ "$NGINX_MODE" = hote ]; then
  [ "$HOST_NGINX" -eq 1 ] || fail "nginx n'est pas installé sur ce serveur : choisir conteneur."
  echo "Ports locaux (127.0.0.1) des conteneurs, à choisir libres sur ce serveur."
  # Autre instance : ports suivants par défaut, ceux de l'instance principale étant pris.
  if [ "$CURSUS_INSTANCE" = cursus ]; then PORTS=(8000 3000); else PORTS=(8001 3001); fi
  SAVED_PORT="$(get_kv "$DEPLOY_ENV" BACKEND_PORT)"
  ask BACKEND_PORT "Port local de l'API" "${SAVED_PORT:-${PORTS[0]}}"
  SAVED_PORT="$(get_kv "$DEPLOY_ENV" FRONTEND_PORT)"
  ask FRONTEND_PORT "Port local du site" "${SAVED_PORT:-${PORTS[1]}}"
  [[ "$BACKEND_PORT$FRONTEND_PORT" =~ ^[0-9]+$ ]] || fail "Les ports doivent être des nombres."
  [ "$BACKEND_PORT" != "$FRONTEND_PORT" ] || fail "L'API et le site ont besoin de deux ports."
  if [ "$(id -u)" -eq 0 ]; then SUDO=(); else SUDO=(sudo); fi
fi

# --- Images ---------------------------------------------------------------------------------
# Version des images : celle du code présent ici, comme la CI les nomme : le tag de version
# s'il y en a un sur ce commit, sinon le commit (7 premiers caractères).
# Sans dépôt git (fichiers de déploiement seuls) : la version notée dans deploy/VERSION.
code_version() {
  local ref=""
  if [ -d "$ROOT/.git" ]; then
    # Échec de git (absent, dossier d'un autre utilisateur : « dubious ownership »...) : arrêt,
    # jamais de repli silencieux sur des images « local » qui n'existent pas sur le registre.
    ref="$(git -C "$ROOT" describe --tags --exact-match --match 'v*' 2>/dev/null ||
      git -C "$ROOT" rev-parse HEAD | cut -c1-7)" ||
      fail "version du code illisible avec git dans $ROOT (voir l'erreur ci-dessus) ; ou donner CURSUS_VERSION."
  elif [ -f "$ROOT/deploy/VERSION" ]; then
    ref="$(tr -d '[:space:]' <"$ROOT/deploy/VERSION")"
  fi
  printf '%s' "${ref:-local}"
}

echo
echo "Images : la CI peut les construire et les publier sur ton registre ; ce serveur les"
echo "télécharge alors au lieu de les construire (ou « aucun » : construction ici)."
# Réponse vide enregistrée (« aucun » : construction ici) : c'est une réponse, gardée aussi.
SAVED_IMAGES="$(get_kv "$DEPLOY_ENV" REGISTRY_IMAGES)"
SAVED_REGISTRY=""
if grep -q '^REGISTRY_IMAGES=' "$DEPLOY_ENV" 2>/dev/null; then SAVED_REGISTRY=1; fi

# Registres connus : nom proposé → hôte. L'adresse du dépôt d'images est recréée à partir de
# l'identifiant (compte ou organisation) et du nom du dépôt : <hôte>/<identifiant>/<dépôt>.
registry_host() {
  case "$1" in
    dockerhub) echo docker.io ;;
    github) echo ghcr.io ;;
    gitlab) echo registry.gitlab.com ;;
    quay) echo quay.io ;;
  esac
}
registry_kind() {
  case "${1%%/*}" in
    docker.io | index.docker.io) echo dockerhub ;;
    ghcr.io) echo github ;;
    registry.gitlab.com) echo gitlab ;;
    quay.io) echo quay ;;
    *) echo autre ;;
  esac
}

if [ -n "${REGISTRY_IMAGES:-}" ] || [ "$INTERACTIVE" -eq 0 ] ||
  { [ "$KEEP" -eq 1 ] && [ -n "$SAVED_REGISTRY" ]; }; then
  # Adresse complète donnée (variable, --non-interactive) ou réponse gardée (--keep).
  ask REGISTRY_IMAGES "Dépôt des images (ex. docker.io/moi/cursus)" "$SAVED_IMAGES" "" \
    "$SAVED_REGISTRY"
else
  if [ -n "$SAVED_IMAGES" ]; then
    KIND_DEFAULT="$(registry_kind "$SAVED_IMAGES")"
  elif [ -n "$SAVED_REGISTRY" ]; then
    KIND_DEFAULT=aucun
  else
    KIND_DEFAULT=dockerhub
  fi
  echo "  dockerhub : Docker Hub (hub.docker.com)      github : GitHub (ghcr.io)"
  echo "  gitlab    : GitLab (registry.gitlab.com)     quay   : Quay (quay.io)"
  echo "  autre     : un autre registre (adresse complète)"
  echo "  aucun     : pas de registre, images construites sur ce serveur"
  ask REGISTRY_KIND "Registre des images" "$KIND_DEFAULT"
  REGISTRY_KIND="$(printf '%s' "$REGISTRY_KIND" | tr '[:upper:]' '[:lower:]')"
  case "$REGISTRY_KIND" in
    docker | "docker hub" | hub) REGISTRY_KIND=dockerhub ;;
    ghcr) REGISTRY_KIND=github ;;
    non | none | -) REGISTRY_KIND=aucun ;;
  esac
  case "$REGISTRY_KIND" in
    dockerhub | github | gitlab | quay)
      HOST="$(registry_host "$REGISTRY_KIND")"
      OWNER_DEFAULT="" REPO_DEFAULT=cursus
      if [ "$(registry_kind "$SAVED_IMAGES")" = "$REGISTRY_KIND" ]; then
        REST="${SAVED_IMAGES#*/}"
        OWNER_DEFAULT="${REST%%/*}"
        REPO_DEFAULT="${REST#*/}"
      fi
      ask REGISTRY_OWNER "Identifiant sur ce registre (compte ou organisation)" "$OWNER_DEFAULT"
      [ -n "$REGISTRY_OWNER" ] || fail "Identifiant du registre manquant."
      ask REGISTRY_REPO "Nom du dépôt d'images" "$REPO_DEFAULT"
      REGISTRY_IMAGES="$HOST/$REGISTRY_OWNER/$REGISTRY_REPO"
      REGISTRY_IMAGES="$(printf '%s' "$REGISTRY_IMAGES" | tr '[:upper:]' '[:lower:]')"
      echo "  Dépôt d'images : $REGISTRY_IMAGES"
      ;;
    autre)
      URL_DEFAULT=""
      if [ "$(registry_kind "$SAVED_IMAGES")" = autre ]; then URL_DEFAULT="$SAVED_IMAGES"; fi
      ask REGISTRY_IMAGES "Adresse complète du dépôt d'images (ex. registre.mondomaine.fr/cursus)" \
        "$URL_DEFAULT"
      [ -n "$REGISTRY_IMAGES" ] || fail "Adresse du dépôt d'images manquante (ou choisir « aucun »)."
      ;;
    aucun) REGISTRY_IMAGES="" ;;
    *) fail "Registre inconnu : $REGISTRY_KIND (dockerhub, github, gitlab, quay, autre ou aucun)." ;;
  esac
fi
case "$(printf '%s' "$REGISTRY_IMAGES" | tr '[:upper:]' '[:lower:]')" in
  aucun | non | none | -) REGISTRY_IMAGES="" ;;
esac
REGISTRY_IMAGES="${REGISTRY_IMAGES#https://}"
REGISTRY_IMAGES="${REGISTRY_IMAGES%/}"
if [ -n "$REGISTRY_IMAGES" ]; then
  [[ "$REGISTRY_IMAGES" =~ ^[a-z0-9.:-]+(/[a-z0-9._-]+)+$ ]] ||
    fail "Dépôt d'images invalide (forme attendue : docker.io/moi/cursus) : $REGISTRY_IMAGES"
  # Un seul dépôt : backend, frontend et deploy y sont des étiquettes (backend-v0.2.0...).
  # Hôte : la première partie si c'est un nom de serveur, sinon Docker Hub (moi/cursus).
  REGISTRY_HOST="${REGISTRY_IMAGES%%/*}"
  if [[ "$REGISTRY_HOST" != *.* && "$REGISTRY_HOST" != *:* && "$REGISTRY_HOST" != localhost ]]; then
    REGISTRY_HOST=docker.io
  fi
  if [ "$INTERACTIVE" -eq 1 ] && [ -z "${REGISTRY_USERNAME:-}" ]; then
    echo "Connexion au registre (gardée par Docker sur ce serveur ; vide pour garder l'actuelle)."
  fi
  # Même registre qu'avant : la connexion gardée par Docker reste valable.
  SAME_REGISTRY=""
  if [ "$REGISTRY_IMAGES" = "$(get_kv "$DEPLOY_ENV" REGISTRY_IMAGES)" ]; then SAME_REGISTRY=1; fi
  ask REGISTRY_USERNAME "Identifiant du registre" "" "" "$SAME_REGISTRY"
  if [ -n "$REGISTRY_USERNAME" ]; then
    ask REGISTRY_TOKEN "Mot de passe ou jeton du registre" "" secret
    [ -n "$REGISTRY_TOKEN" ] || fail "Jeton du registre manquant."
  fi
fi
if [ -z "$REGISTRY_IMAGES" ] && [ ! -d "$ROOT/backend/app" ]; then
  fail "Pas de code source ici (fichiers de déploiement seuls) : un registre d'images est nécessaire."
fi
CURSUS_VERSION="${CURSUS_VERSION:-$(code_version)}"
[[ "$CURSUS_VERSION" =~ ^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$ ]] ||
  fail "Version d'image invalide : $CURSUS_VERSION"

# Images téléchargées AVANT d'écrire la moindre configuration : une version absente arrête le
# script sans rien changer (ni fichiers, ni conteneurs).
if [ -n "$REGISTRY_IMAGES" ] && [ "$START" -eq 1 ]; then
  if [ -n "${REGISTRY_USERNAME:-}" ]; then
    say "Connexion au registre $REGISTRY_HOST"
    printf '%s' "$REGISTRY_TOKEN" |
      docker login "$REGISTRY_HOST" --username "$REGISTRY_USERNAME" --password-stdin >/dev/null ||
      fail "connexion au registre $REGISTRY_HOST refusée (identifiant ou jeton)."
  fi
  say "Téléchargement des images $REGISTRY_IMAGES (version $CURSUS_VERSION)"
  for image in backend frontend; do
    docker pull -q "$REGISTRY_IMAGES:$image-$CURSUS_VERSION" >/dev/null ||
      fail "image $REGISTRY_IMAGES:$image-$CURSUS_VERSION introuvable : la CI l'a-t-elle publiée (onglet Actions) ? Connexion : relance ./deploy/install.sh. Pour construire ici : REGISTRY_IMAGES=aucun ./deploy/install.sh. Rien n'a été modifié."
  done
fi

# oui_non VAR : normalise une réponse oui/non (fail sinon).
oui_non() {
  local var="$1" value
  value="$(printf '%s' "${!var}" | tr '[:upper:]' '[:lower:]')"
  case "$value" in
    o | oui | y | yes | true) printf -v "$var" oui ;;
    n | non | no | false) printf -v "$var" non ;;
    *) fail "Répondre oui ou non ($var)." ;;
  esac
}

# --- Comptes -------------------------------------------------------------------------------
echo
echo "Comptes : chacun crée son compte sur le site et configure ses fournisseurs d'IA dans"
echo "Réglages (rien à configurer ici)."
ask ADMIN_EMAIL "E-mail de ton compte administrateur (à créer ensuite sur le site)" \
  "$(get_kv "$BACKEND_ENV" ADMIN_EMAIL)"
ADMIN_EMAIL="$(printf '%s' "$ADMIN_EMAIL" | tr '[:upper:]' '[:lower:]')"
[[ "$ADMIN_EMAIL" =~ ^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$ ]] ||
  fail "E-mail administrateur invalide."
REGISTRATION_DEFAULT="$(get_kv "$BACKEND_ENV" ALLOW_REGISTRATION)"
case "$REGISTRATION_DEFAULT" in false) REGISTRATION_DEFAULT=non ;; *) REGISTRATION_DEFAULT=oui ;; esac
ask ALLOW_REGISTRATION "Inscriptions ouvertes à tous (oui/non)" "$REGISTRATION_DEFAULT"
oui_non ALLOW_REGISTRATION

# --- Mot de passe du site (optionnel) ------------------------------------------------------
echo
echo "Mot de passe du site (nginx) : une barrière en plus des comptes, demandée par le"
echo "navigateur avant toute page. Inutile si le site est ouvert à tous."
HTPASSWD="$NGINX_DIR/htpasswd"
SITE_DEFAULT="$(get_kv "$DEPLOY_ENV" SITE_PASSWORD)"
ask SITE_PASSWORD "Protéger le site par un mot de passe nginx (oui/non)" "${SITE_DEFAULT:-non}"
oui_non SITE_PASSWORD
if [ "$SITE_PASSWORD" = oui ]; then
  ask CURSUS_USER "Identifiant" "$(cut -d: -f1 "$HTPASSWD" 2>/dev/null | head -n 1)"
  [[ "$CURSUS_USER" =~ ^[A-Za-z0-9._-]+$ ]] || fail "Identifiant invalide (lettres, chiffres, . _ -)."
  KNOWN_USER=""
  if grep -q "^$CURSUS_USER:" "$HTPASSWD" 2>/dev/null; then KNOWN_USER=1; fi
  ask CURSUS_PASSWORD "Mot de passe (laisser vide pour garder l'actuel)" "" secret "$KNOWN_USER"
  if [ -z "$CURSUS_PASSWORD" ] && ! grep -q "^$CURSUS_USER:" "$HTPASSWD" 2>/dev/null; then
    fail "Un mot de passe est nécessaire pour un nouvel identifiant."
  fi
else
  CURSUS_PASSWORD=""
fi

# --- Écriture des fichiers -----------------------------------------------------------------
echo
say "Écriture de la configuration"
umask 077

HTTP_PORT="${HTTP_PORT:-$(get_kv "$DEPLOY_ENV" HTTP_PORT)}"
HTTPS_PORT="${HTTPS_PORT:-$(get_kv "$DEPLOY_ENV" HTTPS_PORT)}"
HTTP_PORT="${HTTP_PORT:-80}"
HTTPS_PORT="${HTTPS_PORT:-443}"
[[ "$HTTP_PORT$HTTPS_PORT" =~ ^[0-9]+$ ]] || fail "HTTP_PORT et HTTPS_PORT doivent être des nombres."

POSTGRES_PASSWORD="$(get_kv "$DEPLOY_ENV" POSTGRES_PASSWORD)"
# Généré une seule fois : la base est initialisée avec ce mot de passe.
POSTGRES_PASSWORD="${POSTGRES_PASSWORD:-$(openssl rand -hex 24)}"
# Anciennes versions gardées (images) : réglage sans question, changé par deploy/versions.sh.
KEEP_VERSIONS="${KEEP_VERSIONS:-$(get_kv "$DEPLOY_ENV" KEEP_VERSIONS)}"
KEEP_VERSIONS="${KEEP_VERSIONS:-2}"
[[ "$KEEP_VERSIONS" =~ ^([0-9]+|all)$ ]] ||
  fail "KEEP_VERSIONS invalide (un nombre, ou « all ») : $KEEP_VERSIONS"

cat >"$DEPLOY_ENV" <<ENV
# Généré par deploy/install.sh ; relancer le script pour modifier.
CURSUS_INSTANCE=$CURSUS_INSTANCE
CURSUS_DOMAIN=$CURSUS_DOMAIN
SSL_CERT_PATH='$SSL_CERT_PATH'
SSL_KEY_PATH='$SSL_KEY_PATH'
POSTGRES_PASSWORD=$POSTGRES_PASSWORD
CLOUDFLARE_ONLY=$CLOUDFLARE_ONLY
SITE_PASSWORD=$SITE_PASSWORD
HTTP_PORT=$HTTP_PORT
HTTPS_PORT=$HTTPS_PORT
NGINX_MODE=$NGINX_MODE
BACKEND_PORT=${BACKEND_PORT:-8000}
FRONTEND_PORT=${FRONTEND_PORT:-3000}
REGISTRY_IMAGES=$REGISTRY_IMAGES
CURSUS_VERSION=$CURSUS_VERSION
KEEP_VERSIONS=$KEEP_VERSIONS
ENV
echo "  deploy/.env"

# backend/.env : on met à jour nos clés et on garde les autres lignes telles quelles. Les
# anciennes clés d'IA du serveur sont retirées : chaque compte configure les siennes dans
# Réglages.
# Clé de chiffrement des clés d'IA des comptes : générée une fois, jamais changée (sinon les
# clés déjà enregistrées deviennent illisibles).
SECRET_KEY="$(get_kv "$BACKEND_ENV" SECRET_KEY)"
SECRET_KEY="${SECRET_KEY:-$(openssl rand 32 | openssl base64 -A | tr '+/' '-_')}"
if [ "$ALLOW_REGISTRATION" = oui ]; then REGISTRATION=true; else REGISTRATION=false; fi

mkdir -p "$(dirname "$BACKEND_ENV")" # absent sans le dépôt (fichiers de déploiement seuls)
MANAGED='^(SECRET_KEY|ADMIN_EMAIL|ALLOW_REGISTRATION|DATABASE_URL|CORS_ORIGINS|COOKIE_SECURE'
# Anciennes variables d'IA du serveur, retirées du fichier.
MANAGED+='|DEFAULT_AI_PROVIDER|CLAUDE_CODE_OAUTH_TOKEN|CLAUDE_MODEL|GEMINI_API_KEY|GEMINI_MODEL)='
{
  if [ -f "$BACKEND_ENV" ]; then grep -Ev "$MANAGED" "$BACKEND_ENV" || true; fi
  echo "SECRET_KEY=$SECRET_KEY"
  echo "ADMIN_EMAIL=$ADMIN_EMAIL"
  echo "ALLOW_REGISTRATION=$REGISTRATION"
} >"$BACKEND_ENV.tmp"
mv "$BACKEND_ENV.tmp" "$BACKEND_ENV"
echo "  backend/.env"

# Même modèle pour les deux nginx ; seuls les chemins, adresses et ports changent.
if [ "$NGINX_MODE" = hote ]; then
  INC="$HOST_INC"
  BACKEND_ADDR="127.0.0.1:$BACKEND_PORT"
  FRONTEND_ADDR="127.0.0.1:$FRONTEND_PORT"
  CERT="\"$SSL_CERT_PATH\""
  KEY="\"$SSL_KEY_PATH\""
  LISTEN_HTTP="$HTTP_PORT"
  LISTEN_HTTPS="$HTTPS_PORT"
  NGINX_VERSION="$(nginx -v 2>&1 | sed -n 's|.*nginx/\([0-9.]*\).*|\1|p')"
else
  INC=/etc/nginx/conf.d
  BACKEND_ADDR=backend:8000
  FRONTEND_ADDR=frontend:3000
  CERT=/etc/nginx/ssl/cert.pem
  KEY=/etc/nginx/ssl/key.pem
  LISTEN_HTTP=80
  LISTEN_HTTPS=443
  NGINX_VERSION=1.29.0
fi
# « http2 on; » existe depuis nginx 1.25.1 ; avant, HTTP/2 se déclare sur « listen ».
if [ "$(printf '%s\n' 1.25.1 "${NGINX_VERSION:-0}" | sort -V | head -n 1)" = 1.25.1 ]; then
  HTTP2_LISTEN=""
  HTTP2_ON="http2 on;"
else
  HTTP2_LISTEN=" http2"
  HTTP2_ON=""
fi
for value in "$SSL_CERT_PATH" "$SSL_KEY_PATH"; do
  if [[ "$value" =~ [|\"\;\&] ]]; then
    fail "Chemin de certificat avec un caractère non pris en charge (| \" ; &) : $value"
  fi
done
sed -e "s|__DOMAIN__|$CURSUS_DOMAIN|g" -e "s|__INC__|$INC|g" \
  -e "s|__BACKEND__|$BACKEND_ADDR|g" -e "s|__FRONTEND__|$FRONTEND_ADDR|g" \
  -e "s|__SSL_CERT__|$CERT|g" -e "s|__SSL_KEY__|$KEY|g" \
  -e "s|__LISTEN_HTTP__|$LISTEN_HTTP|g" -e "s|__LISTEN_HTTPS__|$LISTEN_HTTPS|g" \
  -e "s|__HTTP2_LISTEN__|$HTTP2_LISTEN|g" -e "s|__HTTP2_ON__|$HTTP2_ON|g" \
  -e "s|__ID__|$NGINX_ID|g" \
  "$NGINX_DIR/cursus.conf.template" >"$NGINX_DIR/cursus.conf"
echo "  deploy/nginx/cursus.conf (instance : $CURSUS_INSTANCE, domaine : $CURSUS_DOMAIN, nginx : $NGINX_MODE)"

# Plages Cloudflare à jour si possible, sinon la liste fournie.
IPS="$(
  {
    curl -fsS --max-time 10 https://www.cloudflare.com/ips-v4 && echo &&
      curl -fsS --max-time 10 https://www.cloudflare.com/ips-v6
  } 2>/dev/null || true
)"
if ! printf '%s' "$IPS" | grep -qE '^[0-9a-f.:]+/[0-9]+$'; then
  IPS="$(grep -v '^#' "$NGINX_DIR/cloudflare-ips.default")"
fi
IPS="$(printf '%s\n' "$IPS" | grep -E '^[0-9a-f.:]+/[0-9]+$')"
printf '%s\n' "$IPS" | sed 's/.*/set_real_ip_from &;/' >"$NGINX_DIR/cloudflare-ips.inc"
printf '%s\n' "$IPS" | sed 's/.*/& 1;/' >"$NGINX_DIR/cloudflare-geo.inc"
if [ "$CLOUDFLARE_ONLY" = oui ]; then
  # 444 : nginx ferme la connexion sans rien répondre.
  echo "if (\$${NGINX_ID}_from_cloudflare = 0) { return 444; }" >"$NGINX_DIR/cloudflare-only.inc"
else
  echo '# Accès direct autorisé (CLOUDFLARE_ONLY=non).' >"$NGINX_DIR/cloudflare-only.inc"
fi
echo "  deploy/nginx/cloudflare-*.inc (accès réservé à Cloudflare : $CLOUDFLARE_ONLY)"

if [ "$SITE_PASSWORD" = oui ]; then
  if [ -n "$CURSUS_PASSWORD" ]; then
    HASH="$(printf '%s' "$CURSUS_PASSWORD" | openssl passwd -apr1 -stdin)"
    echo "$CURSUS_USER:$HASH" >"$HTPASSWD"
  else
    grep "^$CURSUS_USER:" "$HTPASSWD" >"$HTPASSWD.tmp"
    mv "$HTPASSWD.tmp" "$HTPASSWD"
  fi
  printf 'auth_basic "Cursus";\nauth_basic_user_file %s/htpasswd;\n' "$INC" \
    >"$NGINX_DIR/basic-auth.inc"
  ACCESS_MSG="identifiant : $CURSUS_USER"
else
  : >"$HTPASSWD" # fichier vide, pour le montage de nginx
  echo "# Pas de mot de passe nginx (SITE_PASSWORD=non) : les comptes protègent l'app." \
    >"$NGINX_DIR/basic-auth.inc"
  ACCESS_MSG="pas de mot de passe nginx"
fi
# nginx tourne sous un autre utilisateur dans son conteneur : fichier lisible, pas modifiable.
chmod 644 "$HTPASSWD" "$NGINX_DIR"/cursus.conf "$NGINX_DIR"/cloudflare-*.inc \
  "$NGINX_DIR/basic-auth.inc"
echo "  deploy/nginx/htpasswd, basic-auth.inc ($ACCESS_MSG)"

if [ "$NGINX_MODE" = hote ]; then
  COMPOSE=("${COMPOSE_BASE[@]}" -f "$ROOT/compose.host-nginx.yaml")
else
  COMPOSE=("${COMPOSE_BASE[@]}" --profile nginx)
fi
# Sans registre : construction ici, depuis le code du dépôt.
if [ -z "$REGISTRY_IMAGES" ]; then COMPOSE+=(-f "$ROOT/compose.build.yaml"); fi

if [ "$START" -eq 0 ]; then
  echo
  say "Configuration prête. Pour lancer :"
  if [ -n "$REGISTRY_IMAGES" ]; then
    echo "  ${COMPOSE[*]} pull backend frontend && ${COMPOSE[*]} up -d --no-build"
  else
    echo "  ${COMPOSE[*]} up -d --build"
  fi
  [ "$NGINX_MODE" = conteneur ] || echo "puis relancer ce script pour installer le site dans nginx."
  exit 0
fi

# Installe le site dans le nginx du serveur ; en cas de refus de « nginx -t », remet l'ancienne
# configuration pour ne jamais casser les autres sites.
# Jamais écraser le fichier ou le lien d'un autre service qui porterait le même nom.
check_host_site() {
  if [ -e "$HOST_SITE" ] && ! grep -qF "$(head -n 1 "$NGINX_DIR/cursus.conf.template")" "$HOST_SITE"; then
    fail "$HOST_SITE existe déjà sans l'en-tête du modèle Cursus (première ligne de deploy/nginx/cursus.conf.template) : s'il appartient à un autre service, renomme-le ; sinon remets cette ligne, puis relance."
  fi
  if [ -n "$HOST_LINK" ] && { [ -e "$HOST_LINK" ] || [ -L "$HOST_LINK" ]; } &&
    [ "$(readlink -f "$HOST_LINK")" != "$(readlink -f "$HOST_SITE")" ]; then
    fail "$HOST_LINK existe déjà et ne pointe pas vers $HOST_SITE : renomme-le, puis relance."
  fi
}

install_host_site() {
  local backup site_existed=0 inc_existed=0
  say "Installation du site dans le nginx du serveur ($HOST_SITE)"
  check_host_site
  # Sauvegarde du site et de ses fichiers inclus, remis tels quels si nginx -t échoue.
  backup="$(mktemp -d)"
  # shellcheck disable=SC2064 # chemin figé maintenant : la sauvegarde contient htpasswd
  trap "rm -rf '$backup'" EXIT
  if [ -f "$HOST_SITE" ]; then site_existed=1 && cp "$HOST_SITE" "$backup/site.conf"; fi
  if [ -d "$HOST_INC" ]; then inc_existed=1 && cp -a "$HOST_INC" "$backup/inc"; fi

  "${SUDO[@]}" install -d -m 755 "$HOST_INC"
  "${SUDO[@]}" install -m 644 "$NGINX_DIR"/cloudflare-*.inc "$NGINX_DIR/basic-auth.inc" \
    "$NGINX_DIR/htpasswd" "$HOST_INC/"
  "${SUDO[@]}" install -m 644 "$NGINX_DIR/cursus.conf" "$HOST_SITE"
  if [ -n "$HOST_LINK" ]; then "${SUDO[@]}" ln -sfn "$HOST_SITE" "$HOST_LINK"; fi

  if ! "${SUDO[@]}" nginx -t; then
    "${SUDO[@]}" rm -rf "$HOST_INC"
    if [ "$inc_existed" -eq 1 ]; then "${SUDO[@]}" cp -a "$backup/inc" "$HOST_INC"; fi
    if [ "$site_existed" -eq 1 ]; then
      "${SUDO[@]}" install -m 644 "$backup/site.conf" "$HOST_SITE"
    else
      "${SUDO[@]}" rm -f "$HOST_SITE" ${HOST_LINK:+"$HOST_LINK"}
    fi
    rm -rf "$backup"
    fail "nginx refuse la configuration (voir ci-dessus) ; ancienne configuration remise."
  fi
  rm -rf "$backup"
  if ! "${SUDO[@]}" systemctl reload nginx 2>/dev/null && ! "${SUDO[@]}" nginx -s reload; then
    fail "configuration installée et valide, mais rechargement de nginx impossible (sudo systemctl reload nginx)."
  fi
  # Le rechargement est asynchrone : laisser les anciens processus finir.
  sleep 3
  echo "  nginx rechargé"
}

# --- Démarrage -----------------------------------------------------------------------------
echo
if [ -n "$REGISTRY_IMAGES" ]; then
  BUILD=(--no-build) # images déjà téléchargées avant l'écriture de la configuration
else
  say "Construction des images (quelques minutes la première fois)"
  BUILD=(--build)
fi
say "Démarrage des conteneurs"
if [ "$NGINX_MODE" = hote ]; then
  check_host_site
  # Passage du nginx en conteneur au nginx du serveur : libère les ports 80 et 443.
  "${COMPOSE_BASE[@]}" --profile nginx rm -sf nginx >/dev/null 2>&1 || true
fi
"${COMPOSE[@]}" up -d "${BUILD[@]}" --remove-orphans

say "Vérification"
if [ "$NGINX_MODE" = hote ]; then
  install_host_site
else
  "${COMPOSE[@]}" exec -T nginx nginx -s reload >/dev/null 2>&1 || true
  "${COMPOSE[@]}" exec -T nginx nginx -t -q || fail "configuration nginx refusée."
fi
# Anciens cours (chapitres avec leçons, tests et examens) passés à la nouvelle forme : petits
# chapitres regroupés en grands chapitres, séances de l'assistant gardées. Sans effet ensuite.
convert_courses() {
  say "Conversion des anciens cours"
  "${COMPOSE[@]}" exec -T backend .venv/bin/python -m app.courses.convert ||
    echo "Conversion non terminée : relancer ./deploy/update.sh (les cours déjà convertis restent)." >&2
}
done_msg() {
  convert_courses
  # Historique des versions mises en service, puis anciennes images supprimées (un échec du
  # nettoyage n'empêche pas l'installation d'être réussie).
  printf '%s\t%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$CURSUS_VERSION" >>"$ROOT/deploy/.versions"
  if [ -n "$REGISTRY_IMAGES" ] && [ -x "$ROOT/deploy/versions.sh" ]; then
    "$ROOT/deploy/versions.sh" clean ||
      echo "Nettoyage des anciennes versions impossible (voir ci-dessus) : ./deploy/versions.sh list"
  fi
  echo
  say "Cursus tourne : https://$CURSUS_DOMAIN"
  echo "Côté Cloudflare : enregistrement DNS A vers ce serveur (nuage orange, proxifié)"
  echo "et SSL/TLS en mode « Full (strict) »."
  echo "Ensuite : crée ton compte ($ADMIN_EMAIL) sur le site et configure ton IA dans Réglages."
  echo "Mettre à jour plus tard, sans questions : ./deploy/update.sh"
  echo "Versions gardées sur ce serveur : ./deploy/versions.sh list"
  exit 0
}
# Requête locale à travers nginx ; affiche le code HTTP (000 si la connexion est coupée).
local_request() {
  local auth=()
  if [ -n "$CURSUS_PASSWORD" ]; then auth=(-u "$CURSUS_USER:$CURSUS_PASSWORD"); fi
  curl -sk --noproxy '*' --max-time 10 -o /dev/null -w '%{http_code}' "${auth[@]}" \
    --resolve "$CURSUS_DOMAIN:$HTTPS_PORT:127.0.0.1" "https://$CURSUS_DOMAIN:$HTTPS_PORT/api/health" || true
}
for _ in $(seq 1 60); do
  # L'API (et sa base) répond-elle ? Vérifié depuis son conteneur, sans passer par nginx.
  if "${COMPOSE[@]}" exec -T backend .venv/bin/python -c \
    "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health', timeout=5)" \
    >/dev/null 2>&1; then
    if [ "$CLOUDFLARE_ONLY" = oui ]; then
      # Une requête directe (hors Cloudflare) doit être coupée par nginx APRÈS la poignée de
      # main TLS (preuve que nginx et le certificat fonctionnent) : curl sort en 52 (réponse
      # vide) ou 56 (connexion réinitialisée, selon le proxy de Docker). Connexion refusée
      # (7), TLS cassé (35, 58…) ou délai dépassé (28) signalent un nginx en panne.
      STATUS=0
      TRACE="$(curl -skv --http1.1 --noproxy '*' --max-time 10 -o /dev/null \
        --resolve "$CURSUS_DOMAIN:$HTTPS_PORT:127.0.0.1" \
        "https://$CURSUS_DOMAIN:$HTTPS_PORT/api/health" 2>&1)" || STATUS=$?
      if [[ "$STATUS" =~ ^(52|56)$ ]] && grep -Eq "SSL connection using|TLS handshake, Finished" <<<"$TRACE"; then
        echo "Accès direct au serveur bloqué : seul Cloudflare peut joindre le site."
        done_msg
      fi
      [ "$STATUS" = 0 ] && fail "l'accès direct n'est pas bloqué."
      CODE="curl $STATUS"
      sleep 2
      continue
    fi
    CODE="$(local_request)"
    if [ "$CODE" = "200" ] || { [ "$SITE_PASSWORD" = oui ] && [ -z "$CURSUS_PASSWORD" ] &&
      [ "$CODE" = "401" ]; }; then
      done_msg
    fi
  fi
  sleep 2
done
"${COMPOSE[@]}" ps
fail "le site ne répond pas (dernier code HTTP : ${CODE:-aucun}). Journaux : ${COMPOSE[*]} logs"
