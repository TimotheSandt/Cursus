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

instance() { # dossier nom version
  mkdir -p "$1/deploy"
  cp "$SRC/deploy/versions.sh" "$1/deploy/"
  printf 'CURSUS_INSTANCE=%s\nREGISTRY_IMAGES=docker.io/moi/cursus\nCURSUS_VERSION=%s\n' \
    "$2" "$3" >"$1/deploy/.env"
}
images() { # version date
  for c in backend frontend deploy; do echo "moi/cursus:$c-$1 $2 1000000000" >>"$T/images"; done
}
fail() {
  echo "ÉCHEC : $*" >&2
  exit 1
}
present() { grep -q "moi/cursus:backend-$1 " "$T/images"; }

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
moi/cursus:backend-v0.2.0 cursus-backend-1 $P
moi/cursus:frontend-v0.2.0 cursus-frontend-1 $P
moi/cursus:backend-c343a02 cursus-staging-backend-1 $S
moi/cursus:frontend-c343a02 cursus-staging-frontend-1 $S
pgvector/pgvector:pg16 autre-db-1 /opt/autre
C
printf '2026-12-18T11:05:00Z\tv0.1.0\n2026-12-19T10:05:00Z\tv0.2.0\n' >"$P/deploy/.versions"
printf '2026-12-20T10:05:00Z\tddddddd\n2026-12-21T05:05:00Z\tc343a02\n' >"$S/deploy/.versions"

# Liste : rien n'est supprimé, ce que ferait le nettoyage est dit.
out="$("$S/deploy/versions.sh")"
echo "$out"
grep -q '^c343a02 .*actuelle$' <<<"$out" || fail "actuelle"
grep -q '^v0.2.0 .*gardée par cursus$' <<<"$out" || fail "version de la prod protégée"
grep -q '^v0.1.0 .*gardée par cursus$' <<<"$out" || fail "ancienne version gardée par la prod"
grep -q '^eeeeeee .*gardée$' <<<"$out" || fail "plus récente gardée"
grep -q '^ddddddd .*gardée$' <<<"$out" || fail "deuxième plus récente gardée"
grep -q '^ccccccc .*à supprimer$' <<<"$out" || fail "trop ancienne"
[ ! -e "$T/rmi" ] || fail "la liste ne supprime rien"

# Nettoyage de la staging (2 gardées par défaut).
"$S/deploy/versions.sh" nettoyer
for v in c343a02 eeeeeee ddddddd v0.2.0 v0.1.0; do present "$v" || fail "$v supprimée"; done
for v in ccccccc bbbbbbb aaaaaaa; do ! present "$v" || fail "$v gardée"; done
grep -q '^moi/cursus:deploy-aaaaaaa$' "$T/rmi" || fail "image deploy supprimée aussi"
grep -q '^other:latest ' "$T/images" || fail "autre projet touché"

# Nombre changé : enregistré dans deploy/.env, puis appliqué.
"$S/deploy/versions.sh" garder 1
grep -q '^VERSIONS_GARDEES=1$' "$S/deploy/.env" || fail "réglage enregistré"
present eeeeeee || fail "eeeeeee (la plus récente) supprimée"
! present ddddddd || fail "ddddddd gardée avec 1"

# Suppression à la main : refus pour l'actuelle et ce que la prod garde.
if "$S/deploy/versions.sh" supprimer c343a02 v0.1.0 2>/dev/null; then fail "refus attendu"; fi
{ present c343a02 && present v0.1.0; } || fail "version protégée supprimée"
"$S/deploy/versions.sh" supprimer eeeeeee
! present eeeeeee || fail "suppression à la main"

# « tout » : plus rien n'est supprimé ; nombre invalide refusé.
images fffffff 2026-12-10T00:00:00Z
"$S/deploy/versions.sh" garder tout
present fffffff || fail "tout garder"
if "$S/deploy/versions.sh" garder beaucoup 2>/dev/null; then fail "nombre invalide accepté"; fi

# Prod, 0 gardée : sa précédente et l'image que personne n'a notée partent ; la version
# actuelle de la staging reste.
"$P/deploy/versions.sh" nettoyer 0
! present v0.1.0 || fail "prod : v0.1.0 gardée avec 0"
! present fffffff || fail "prod : image hors historique gardée avec 0"
present c343a02 || fail "prod a supprimé la version de la staging"
echo "versions.sh : OK"
