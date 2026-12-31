#!/usr/bin/env bash
# Test de deploy/versions.sh avec un faux « docker » (aucun démon nécessaire) :
#   bash deploy/tests/versions.test.sh
# Deux instances (prod, staging) partagent le dépôt d'images ; images d'avant l'historique.
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT

# Faux docker : images dans $T/images (« dépôt:étiquette date taille »), conteneurs dans
# $T/conteneurs (« image nom dossier »), suppressions notées dans $T/rmi.
mkdir -p "$T/bin"
cat >"$T/bin/docker" <<'FAKE'
#!/usr/bin/env bash
set -euo pipefail
S="$FAUX_DOCKER"
case "$1 ${2:-}" in
  "images --format") awk '{ print $1 }' "$S/images" ;;
  "image inspect")
    ref="${*: -1}"
    line="$(awk -v r="$ref" '$1 == r' "$S/images")"
    [ -n "$line" ] || exit 1
    case "$4" in
      *Size*) echo "$line" | awk '{ print $3 }' ;;
      *Created*) echo "$line" | awk '{ print $2 }' ;;
    esac
    ;;
  "ps -a")
    case "$*" in
      *working_dir*) awk '{ print $3 }' "$S/conteneurs" ;;
      *) awk '{ print $1 "\t" $2 }' "$S/conteneurs" ;;
    esac
    ;;
  rmi*)
    ref="$2"
    if awk -v r="$ref" '$1 == r { f = 1 } END { exit !f }' "$S/conteneurs"; then
      echo "conflict: image is being used" >&2
      exit 1
    fi
    awk -v r="$ref" '$1 != r' "$S/images" >"$S/images.n" && mv "$S/images.n" "$S/images"
    echo "$ref" >>"$S/rmi"
    ;;
  *) echo "faux docker : $*" >&2; exit 1 ;;
esac
FAKE
chmod +x "$T/bin/docker"
export PATH="$T/bin:$PATH" FAUX_DOCKER="$T"
# Registre avec un port (« : » en plus dans le nom des images).
R=localhost:5000/cursus

instance() { # dossier nom version
  mkdir -p "$1/deploy"
  cp "$SRC/deploy/versions.sh" "$1/deploy/"
  printf 'CURSUS_INSTANCE=%s\nREGISTRY_IMAGES=%s\nCURSUS_VERSION=%s\n' \
    "$2" "$R" "$3" >"$1/deploy/.env"
}
images() { # version date
  for c in backend frontend deploy; do echo "$R:$c-$1 $2 1000000000" >>"$T/images"; done
}
fail() {
  echo "ÉCHEC : $*" >&2
  exit 1
}
present() { grep -q "$R:backend-$1 " "$T/images"; }

P="$T/prod" S="$T/staging"
instance "$P" cursus v0.2.0
instance "$S" cursus-staging c343a02
: >"$T/images"
images aaaaaaa 2026-12-17T10:00:00Z # avant tout historique
images bbbbbbb 2026-12-18T10:00:00Z
images v0.1.0 2026-12-18T11:00:00Z # ancienne version de la prod
images v0.2.0 2026-12-19T10:00:00Z # prod actuelle
images ccccccc 2026-12-19T12:00:00Z
images ddddddd 2026-12-20T10:00:00Z
images eeeeeee 2026-12-20T12:00:00Z
images c343a02 2026-12-21T05:00:00Z # staging actuelle
echo "other:latest 2026-01-01T00:00:00Z 5" >>"$T/images"
cat >"$T/conteneurs" <<C
$R:backend-v0.2.0 cursus-backend-1 $P
$R:frontend-v0.2.0 cursus-frontend-1 $P
$R:backend-c343a02 cursus-staging-backend-1 $S
$R:frontend-c343a02 cursus-staging-frontend-1 $S
pgvector/pgvector:pg16 autre-db-1 /opt/autre
C
printf '2026-12-18T11:05:00Z\tv0.1.0\n2026-12-19T10:05:00Z\tv0.2.0\n' >"$P/deploy/.versions"
# La staging a essayé v0.2.0 avant la prod : version des deux instances.
printf '%s\t%s\n' 2026-12-19T09:00:00Z v0.2.0 2026-12-19T12:05:00Z ccccccc \
  2026-12-20T10:05:00Z ddddddd 2026-12-20T12:05:00Z eeeeeee \
  2026-12-21T05:05:00Z c343a02 >"$S/deploy/.versions"

# Liste de la staging : ses versions seulement, les images que personne n'a mises en service
# à part, celles de la prod ni listées ni touchées.
out="$("$S/deploy/versions.sh" list)"
echo "$out"
grep -q '^c343a02 .*current$' <<<"$out" || fail "actuelle"
grep -q '^eeeeeee .*kept$' <<<"$out" || fail "plus récente gardée"
grep -q '^ddddddd .*kept$' <<<"$out" || fail "deuxième plus récente gardée"
grep -q '^ccccccc .*to remove$' <<<"$out" || fail "trop ancienne"
grep -q '^v0.2.0 .*kept (also used by cursus)$' <<<"$out" || fail "version partagée protégée"
if grep -q '^v0.1.0 ' <<<"$out"; then fail "version de la prod listée dans la staging"; fi
grep -q '^Not shown: 1 version(s) of other instances (cursus)' <<<"$out" || fail "prod résumée"
grep -q '^aaaaaaa .*kept (clean --orphans removes it)$' <<<"$out" || fail "image orpheline"
[ ! -e "$T/rmi" ] || fail "la liste ne supprime rien"

# Nettoyage de la staging (2 gardées par défaut) : les images orphelines restent (elles
# peuvent être celles d'une instance arrêtée avec « down ») ; --orphans les supprime.
"$S/deploy/versions.sh" clean
for v in c343a02 eeeeeee ddddddd v0.2.0 v0.1.0 bbbbbbb aaaaaaa; do present "$v" || fail "$v supprimée"; done
! present ccccccc || fail "ccccccc gardée"
"$S/deploy/versions.sh" clean --orphans
for v in bbbbbbb aaaaaaa; do ! present "$v" || fail "$v gardée avec --orphans"; done
grep -qx "$R:deploy-aaaaaaa" "$T/rmi" || fail "image deploy supprimée aussi"
grep -q '^other:latest ' "$T/images" || fail "autre projet touché"

# Nombre changé : enregistré dans deploy/.env, puis appliqué.
"$S/deploy/versions.sh" keep 1
grep -q '^KEEP_VERSIONS=1$' "$S/deploy/.env" || fail "réglage enregistré"
present eeeeeee || fail "eeeeeee (la plus récente) supprimée"
! present ddddddd || fail "ddddddd gardée avec 1"
present v0.2.0 || fail "v0.2.0 (prod) supprimée par la staging"

# Suppression à la main : refus pour l'actuelle, une version de la prod et une version
# commune que la prod garde (message propre à ce cas).
if "$S/deploy/versions.sh" remove c343a02 v0.1.0 2>/dev/null; then fail "refus attendu"; fi
{ present c343a02 && present v0.1.0; } || fail "version protégée supprimée"
err="$("$S/deploy/versions.sh" remove v0.2.0 2>&1)" && fail "refus attendu (version commune)"
grep -q 'also kept by instance cursus' <<<"$err" || fail "message version commune : $err"
"$S/deploy/versions.sh" remove eeeeeee
! present eeeeeee || fail "suppression à la main"

# « all » : plus rien n'est supprimé ; nombre invalide refusé.
images fffffff 2026-12-10T00:00:00Z
"$S/deploy/versions.sh" keep all
present fffffff || fail "tout garder"
if "$S/deploy/versions.sh" keep many 2>/dev/null; then fail "nombre invalide accepté"; fi

# Prod, 0 gardée : ses versions seulement ; celles de la staging ne sont ni listées ni touchées.
out="$("$P/deploy/versions.sh" list)"
echo "$out"
if grep -q '^c343a02 ' <<<"$out"; then fail "version de la staging listée dans la prod"; fi
"$P/deploy/versions.sh" clean 0
present fffffff || fail "prod : image orpheline supprimée sans --orphans"
"$P/deploy/versions.sh" clean --orphans 0
! present v0.1.0 || fail "prod : v0.1.0 gardée avec 0"
! present fffffff || fail "prod : image orpheline gardée avec 0"
present c343a02 || fail "prod a supprimé la version de la staging"
echo "versions.sh : OK"
