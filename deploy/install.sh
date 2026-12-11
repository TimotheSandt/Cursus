#!/usr/bin/env bash
# Installe ou met à jour Cursus sur un serveur (VPS) : nginx + certificat d'origine Cloudflare.
#
# Usage :
#   ./deploy/install.sh                 # questions interactives, puis démarrage
#   ./deploy/install.sh --no-start      # écrit la configuration sans lancer les conteneurs
#   ./deploy/install.sh --non-interactive
#       (réponses lues dans les variables d'environnement : CURSUS_DOMAIN, SSL_CERT_PATH,
#        SSL_KEY_PATH, CURSUS_USER, CURSUS_PASSWORD, DEFAULT_AI_PROVIDER,
#        CLAUDE_CODE_OAUTH_TOKEN, GEMINI_API_KEY)
#
# Relancer le script est sans risque : les réponses précédentes sont proposées par défaut et
# le mot de passe de la base est conservé.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEPLOY_ENV="$ROOT/deploy/.env"
BACKEND_ENV="$ROOT/backend/.env"
NGINX_DIR="$ROOT/deploy/nginx"
COMPOSE=(docker compose --env-file "$DEPLOY_ENV" -f "$ROOT/compose.prod.yaml")

INTERACTIVE=1
START=1
for arg in "$@"; do
  case "$arg" in
    --non-interactive) INTERACTIVE=0 ;;
    --no-start) START=0 ;;
    -h | --help)
      sed -n '2,13p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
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

# Valeur d'une clé dans un fichier KEY=valeur (guillemets simples retirés), vide sinon.
get_kv() {
  local file="$1" key="$2"
  [ -f "$file" ] || return 0
  grep -E "^${key}=" "$file" | tail -n 1 | cut -d= -f2- | sed -e "s/^'//" -e "s/'$//"
}

# ask VAR "Question" défaut [secret]
# Ordre de priorité : variable d'environnement, réponse saisie, défaut.
ask() {
  local var="$1" question="$2" default="${3:-}" secret="${4:-}" answer=""
  local current="${!var:-}"
  if [ -n "$current" ]; then default="$current"; fi
  if [ "$INTERACTIVE" -eq 1 ]; then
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

# --- Accès protégé -------------------------------------------------------------------------
echo
echo "Accès au site : identifiant et mot de passe demandés par le navigateur."
echo "(L'app utilise ton abonnement Claude : elle ne doit pas être ouverte à tout le monde.)"
HTPASSWD="$NGINX_DIR/htpasswd"
ask CURSUS_USER "Identifiant" "$(cut -d: -f1 "$HTPASSWD" 2>/dev/null | head -n 1)"
[[ "$CURSUS_USER" =~ ^[A-Za-z0-9._-]+$ ]] || fail "Identifiant invalide (lettres, chiffres, . _ -)."
ask CURSUS_PASSWORD "Mot de passe (laisser vide pour garder l'actuel)" "" secret
if [ -z "$CURSUS_PASSWORD" ] && ! grep -q "^$CURSUS_USER:" "$HTPASSWD" 2>/dev/null; then
  fail "Un mot de passe est nécessaire pour un nouvel identifiant."
fi

# --- IA ------------------------------------------------------------------------------------
echo
echo "Fournisseurs IA (modifiables plus tard dans backend/.env, puis relancer ce script)."
ask DEFAULT_AI_PROVIDER "Fournisseur par défaut (claude ou gemini)" \
  "$(get_kv "$BACKEND_ENV" DEFAULT_AI_PROVIDER)"
DEFAULT_AI_PROVIDER="${DEFAULT_AI_PROVIDER:-claude}"
[[ "$DEFAULT_AI_PROVIDER" =~ ^(claude|gemini)$ ]] || fail "Fournisseur inconnu : $DEFAULT_AI_PROVIDER"
ask CLAUDE_CODE_OAUTH_TOKEN "Token Claude (sortie de « claude setup-token », vide si aucun)" \
  "$(get_kv "$BACKEND_ENV" CLAUDE_CODE_OAUTH_TOKEN)" secret
ask GEMINI_API_KEY "Clé API Gemini (vide si aucune)" "$(get_kv "$BACKEND_ENV" GEMINI_API_KEY)" secret
for value in "$CLAUDE_CODE_OAUTH_TOKEN" "$GEMINI_API_KEY"; do
  [[ "$value" =~ ^[A-Za-z0-9._~+/=-]*$ ]] || fail "Token ou clé avec des caractères inattendus."
done
if [ -z "$CLAUDE_CODE_OAUTH_TOKEN" ] && [ -z "$GEMINI_API_KEY" ]; then
  echo "Attention : aucun fournisseur IA configuré, seuls les cours existants seront lisibles."
fi

# --- Écriture des fichiers -----------------------------------------------------------------
echo
say "Écriture de la configuration"
umask 077

POSTGRES_PASSWORD="$(get_kv "$DEPLOY_ENV" POSTGRES_PASSWORD)"
# Généré une seule fois : la base est initialisée avec ce mot de passe.
POSTGRES_PASSWORD="${POSTGRES_PASSWORD:-$(openssl rand -hex 24)}"

cat >"$DEPLOY_ENV" <<ENV
# Généré par deploy/install.sh ; relancer le script pour modifier.
CURSUS_DOMAIN=$CURSUS_DOMAIN
SSL_CERT_PATH='$SSL_CERT_PATH'
SSL_KEY_PATH='$SSL_KEY_PATH'
POSTGRES_PASSWORD=$POSTGRES_PASSWORD
ENV
echo "  deploy/.env"

# backend/.env : on met à jour nos clés et on garde les autres lignes telles quelles.
MANAGED='^(DEFAULT_AI_PROVIDER|CLAUDE_CODE_OAUTH_TOKEN|GEMINI_API_KEY|DATABASE_URL|CORS_ORIGINS)='
{
  if [ -f "$BACKEND_ENV" ]; then grep -Ev "$MANAGED" "$BACKEND_ENV" || true; fi
  echo "DEFAULT_AI_PROVIDER=$DEFAULT_AI_PROVIDER"
  echo "CLAUDE_CODE_OAUTH_TOKEN=$CLAUDE_CODE_OAUTH_TOKEN"
  echo "GEMINI_API_KEY=$GEMINI_API_KEY"
} >"$BACKEND_ENV.tmp"
mv "$BACKEND_ENV.tmp" "$BACKEND_ENV"
echo "  backend/.env"

sed "s/__DOMAIN__/$CURSUS_DOMAIN/g" "$NGINX_DIR/cursus.conf.template" >"$NGINX_DIR/cursus.conf"
echo "  deploy/nginx/cursus.conf (domaine : $CURSUS_DOMAIN)"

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
printf '%s\n' "$IPS" | grep -E '^[0-9a-f.:]+/[0-9]+$' | sed 's/.*/set_real_ip_from &;/' \
  >"$NGINX_DIR/cloudflare-ips.inc"
echo "  deploy/nginx/cloudflare-ips.inc"

if [ -n "$CURSUS_PASSWORD" ]; then
  HASH="$(printf '%s' "$CURSUS_PASSWORD" | openssl passwd -apr1 -stdin)"
  echo "$CURSUS_USER:$HASH" >"$HTPASSWD"
else
  grep "^$CURSUS_USER:" "$HTPASSWD" >"$HTPASSWD.tmp"
  mv "$HTPASSWD.tmp" "$HTPASSWD"
fi
# nginx tourne sous un autre utilisateur dans son conteneur : fichier lisible, pas modifiable.
chmod 644 "$HTPASSWD" "$NGINX_DIR/cursus.conf" "$NGINX_DIR/cloudflare-ips.inc"
echo "  deploy/nginx/htpasswd (identifiant : $CURSUS_USER)"

if [ "$START" -eq 0 ]; then
  echo
  say "Configuration prête. Pour lancer :"
  echo "  ${COMPOSE[*]} up -d --build"
  exit 0
fi

# --- Démarrage -----------------------------------------------------------------------------
echo
say "Construction et démarrage des conteneurs (quelques minutes la première fois)"
"${COMPOSE[@]}" up -d --build --remove-orphans
"${COMPOSE[@]}" exec -T nginx nginx -s reload >/dev/null 2>&1 || true

say "Vérification"
for _ in $(seq 1 60); do
  if [ -n "$CURSUS_PASSWORD" ]; then AUTH=(-u "$CURSUS_USER:$CURSUS_PASSWORD"); else AUTH=(); fi
  CODE="$(curl -sk --noproxy '*' -o /dev/null -w '%{http_code}' "${AUTH[@]}" \
    --resolve "$CURSUS_DOMAIN:443:127.0.0.1" "https://$CURSUS_DOMAIN/api/health" || true)"
  if [ "$CODE" = "200" ] || { [ -z "$CURSUS_PASSWORD" ] && [ "$CODE" = "401" ]; }; then
    echo
    say "Cursus tourne : https://$CURSUS_DOMAIN"
    echo "Côté Cloudflare : enregistrement DNS A vers ce serveur (nuage orange, proxifié)"
    echo "et SSL/TLS en mode « Full (strict) »."
    echo "Mettre à jour plus tard : git pull && ./deploy/install.sh"
    exit 0
  fi
  sleep 2
done
"${COMPOSE[@]}" ps
fail "le site ne répond pas (dernier code HTTP : ${CODE:-aucun}). Journaux : ${COMPOSE[*]} logs"
