#!/usr/bin/env bash
# Installe ou met à jour Cursus sur un serveur (VPS) : nginx + certificat d'origine Cloudflare.
#
# Usage :
#   ./deploy/install.sh                 # questions interactives, puis démarrage
#   ./deploy/install.sh --no-start      # écrit la configuration sans lancer les conteneurs
#   ./deploy/install.sh --non-interactive
#       (réponses lues dans les variables d'environnement : CURSUS_DOMAIN, SSL_CERT_PATH,
#        SSL_KEY_PATH, CLOUDFLARE_ONLY (oui/non), ADMIN_EMAIL, ALLOW_REGISTRATION (oui/non),
#        SITE_PASSWORD (oui/non), CURSUS_USER, CURSUS_PASSWORD, DEFAULT_AI_PROVIDER,
#        CLAUDE_CODE_OAUTH_TOKEN, GEMINI_API_KEY)
#       HTTP_PORT / HTTPS_PORT (80 / 443 par défaut) : ports du serveur, sans question.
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
  { grep -E "^${key}=" "$file" || true; } | tail -n 1 | cut -d= -f2- | sed -e "s/^'//" -e "s/'$//"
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
echo "Comptes : chacun crée son compte sur le site et saisit ses propres clés d'IA."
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
  ask CURSUS_PASSWORD "Mot de passe (laisser vide pour garder l'actuel)" "" secret
  if [ -z "$CURSUS_PASSWORD" ] && ! grep -q "^$CURSUS_USER:" "$HTPASSWD" 2>/dev/null; then
    fail "Un mot de passe est nécessaire pour un nouvel identifiant."
  fi
else
  CURSUS_PASSWORD=""
fi

# --- IA du serveur (réservée à l'administrateur) -------------------------------------------
echo
echo "Clés d'IA du serveur, utilisables seulement par ton compte administrateur. Les autres"
echo "comptes saisissent leurs propres clés API dans Réglages. Le token d'abonnement Claude"
echo "est réservé à ton usage personnel (règles d'Anthropic)."
ask DEFAULT_AI_PROVIDER "Fournisseur par défaut de l'admin (claude, anthropic ou gemini)" \
  "$(get_kv "$BACKEND_ENV" DEFAULT_AI_PROVIDER)"
DEFAULT_AI_PROVIDER="${DEFAULT_AI_PROVIDER:-claude}"
[[ "$DEFAULT_AI_PROVIDER" =~ ^(claude|anthropic|gemini)$ ]] ||
  fail "Fournisseur inconnu : $DEFAULT_AI_PROVIDER"
ask CLAUDE_CODE_OAUTH_TOKEN "Ton token Claude (sortie de « claude setup-token », vide si aucun)" \
  "$(get_kv "$BACKEND_ENV" CLAUDE_CODE_OAUTH_TOKEN)" secret
ask GEMINI_API_KEY "Clé API Gemini du serveur (vide si aucune)" \
  "$(get_kv "$BACKEND_ENV" GEMINI_API_KEY)" secret
for value in "$CLAUDE_CODE_OAUTH_TOKEN" "$GEMINI_API_KEY"; do
  [[ "$value" =~ ^[A-Za-z0-9._~+/=-]*$ ]] || fail "Token ou clé avec des caractères inattendus."
done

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

cat >"$DEPLOY_ENV" <<ENV
# Généré par deploy/install.sh ; relancer le script pour modifier.
CURSUS_DOMAIN=$CURSUS_DOMAIN
SSL_CERT_PATH='$SSL_CERT_PATH'
SSL_KEY_PATH='$SSL_KEY_PATH'
POSTGRES_PASSWORD=$POSTGRES_PASSWORD
CLOUDFLARE_ONLY=$CLOUDFLARE_ONLY
SITE_PASSWORD=$SITE_PASSWORD
HTTP_PORT=$HTTP_PORT
HTTPS_PORT=$HTTPS_PORT
ENV
echo "  deploy/.env"

# backend/.env : on met à jour nos clés et on garde les autres lignes telles quelles.
# Clé de chiffrement des clés d'IA des comptes : générée une fois, jamais changée (sinon les
# clés déjà enregistrées deviennent illisibles).
SECRET_KEY="$(get_kv "$BACKEND_ENV" SECRET_KEY)"
SECRET_KEY="${SECRET_KEY:-$(openssl rand 32 | openssl base64 -A | tr '+/' '-_')}"
if [ "$ALLOW_REGISTRATION" = oui ]; then REGISTRATION=true; else REGISTRATION=false; fi

MANAGED='^(SECRET_KEY|ADMIN_EMAIL|ALLOW_REGISTRATION|DEFAULT_AI_PROVIDER|CLAUDE_CODE_OAUTH_TOKEN|GEMINI_API_KEY|DATABASE_URL|CORS_ORIGINS|COOKIE_SECURE)='
{
  if [ -f "$BACKEND_ENV" ]; then grep -Ev "$MANAGED" "$BACKEND_ENV" || true; fi
  echo "SECRET_KEY=$SECRET_KEY"
  echo "ADMIN_EMAIL=$ADMIN_EMAIL"
  echo "ALLOW_REGISTRATION=$REGISTRATION"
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
IPS="$(printf '%s\n' "$IPS" | grep -E '^[0-9a-f.:]+/[0-9]+$')"
printf '%s\n' "$IPS" | sed 's/.*/set_real_ip_from &;/' >"$NGINX_DIR/cloudflare-ips.inc"
printf '%s\n' "$IPS" | sed 's/.*/& 1;/' >"$NGINX_DIR/cloudflare-geo.inc"
if [ "$CLOUDFLARE_ONLY" = oui ]; then
  # 444 : nginx ferme la connexion sans rien répondre.
  # shellcheck disable=SC2016 # variable nginx, pas shell
  echo 'if ($from_cloudflare = 0) { return 444; }' >"$NGINX_DIR/cloudflare-only.inc"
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
  printf 'auth_basic "Cursus";\nauth_basic_user_file /etc/nginx/conf.d/htpasswd;\n' \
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
"${COMPOSE[@]}" exec -T nginx nginx -t -q || fail "configuration nginx refusée."
done_msg() {
  echo
  say "Cursus tourne : https://$CURSUS_DOMAIN"
  echo "Côté Cloudflare : enregistrement DNS A vers ce serveur (nuage orange, proxifié)"
  echo "et SSL/TLS en mode « Full (strict) »."
  echo "Mettre à jour plus tard : git pull && ./deploy/install.sh"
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
