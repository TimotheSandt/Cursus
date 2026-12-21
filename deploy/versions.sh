#!/usr/bin/env bash
# Versions de Cursus gardées sur ce serveur : historique des mises à jour et images Docker du
# registre (backend, frontend, deploy) encore présentes.
#
# Usage :
#   ./deploy/versions.sh                        # liste les versions et ce que le nettoyage ferait
#   ./deploy/versions.sh supprimer 1a2b3c4 ...  # supprime les images de ces versions
#   ./deploy/versions.sh nettoyer               # garde l'actuelle + les N plus récentes (N :
#                                               # VERSIONS_GARDEES de deploy/.env, 2 par défaut)
#   ./deploy/versions.sh nettoyer 0             # idem avec N donné ici (0 : l'actuelle seule)
#   ./deploy/versions.sh garder 3               # enregistre N (ou « tout » : rien n'est supprimé)
#                                               # puis nettoie
#
# Historique : deploy/.versions (date et version de chaque mise en service réussie), écrit par
# install.sh, qui nettoie ensuite de lui-même (donc update.sh aussi).
# Jamais supprimées : la version actuelle, une image utilisée par un conteneur (même arrêté) et
# les versions qu'une autre instance de Cursus du serveur garde (ex. la staging à côté de la prod).
# Pour revenir à une version gardée : ./deploy/update.sh <version>
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEPLOY_ENV="$ROOT/deploy/.env"
DEFAULT_KEEP=2
COMPONENTS=(backend frontend deploy)

get_kv() {
  local file="$1" key="$2"
  [ -f "$file" ] || return 0
  { grep -E "^${key}=" "$file" || true; } | tail -n 1 | cut -d= -f2- | sed -e "s/^'//" -e "s/'$//"
}

# Nombre de versions gardées en plus de l'actuelle, pour l'installation du dossier $1.
keep_of() {
  local n
  n="$(get_kv "$1/deploy/.env" VERSIONS_GARDEES)"
  if [[ "$n" =~ ^([0-9]+|tout)$ ]]; then echo "$n"; else echo "$DEFAULT_KEEP"; fi
}

# Versions de l'historique du dossier $1, de la plus récente à la plus ancienne, sans doublon :
# « date version » (date de la dernière mise en service).
history_of() {
  local file="$1/deploy/.versions"
  [ -r "$file" ] || return 0
  awk -F '\t' 'NF >= 2 && $2 ~ /^[A-Za-z0-9_][A-Za-z0-9_.-]*$/ { last[$2] = $1 }
    END { for (v in last) print last[v], v }' "$file" | sort -r
}

# Versions gardées par l'installation du dossier $1 : l'actuelle + ses N plus récentes.
kept_of() {
  local dir="$1" current n
  current="$(get_kv "$dir/deploy/.env" CURSUS_VERSION)"
  n="$(keep_of "$dir")"
  [ -n "$current" ] && echo "$current"
  if [ "$n" = tout ]; then
    history_of "$dir" | awk '{ print $2 }'
  else
    history_of "$dir" | awk -v c="$current" -v n="$n" '$2 != c && k < n { print $2; k++ }'
  fi
}

# Nom du dépôt d'images tel que « docker images » l'affiche (sans docker.io/ ni library/).
familiar() {
  local name="$1"
  name="${name#docker.io/}"
  name="${name#index.docker.io/}"
  name="${name#library/}"
  echo "$name"
}

load() {
  if [ ! -f "$DEPLOY_ENV" ]; then
    echo "Pas encore installé ici : lance d'abord ./deploy/install.sh" >&2
    exit 1
  fi
  IMAGES="$(get_kv "$DEPLOY_ENV" REGISTRY_IMAGES)"
  CURRENT="$(get_kv "$DEPLOY_ENV" CURSUS_VERSION)"
  INSTANCE="$(get_kv "$DEPLOY_ENV" CURSUS_INSTANCE)"
  INSTANCE="${INSTANCE:-cursus}"
  if [ -z "$IMAGES" ]; then
    echo "Pas de registre d'images (REGISTRY_IMAGES) : les images sont construites ici sous une" \
      "seule étiquette, rien à gérer par version." >&2
    exit 0
  fi
  REPO="$(familiar "$IMAGES")"

  # Versions présentes : étiquettes <composant>-<version> du dépôt d'images.
  declare -gA PRESENT=() SIZE=() CREATED=() USED=() OTHER=() HDATE=() INHIST=()
  local line tag version comp
  while IFS= read -r line; do
    tag="${line#*:}"
    [ "$(familiar "${line%%:*}")" = "$REPO" ] || continue
    for comp in "${COMPONENTS[@]}"; do
      if [[ "$tag" == "$comp-"* ]]; then
        version="${tag#"$comp-"}"
        PRESENT[$version]+="$comp "
      fi
    done
  done < <(docker images --format '{{.Repository}}:{{.Tag}}' | grep -v ':<none>$' || true)

  for version in "${!PRESENT[@]}"; do
    local bytes=0 b created="" c
    for comp in ${PRESENT[$version]}; do
      b="$(docker image inspect -f '{{.Size}}' "$REPO:$comp-$version" 2>/dev/null || echo 0)"
      bytes=$((bytes + b))
      c="$(docker image inspect -f '{{.Created}}' "$REPO:$comp-$version" 2>/dev/null || true)"
      if [[ "$c" > "$created" ]]; then created="$c"; fi
    done
    SIZE[$version]="$bytes"
    CREATED[$version]="${created:-0000-00-00T00:00:00}"
    CREATED[$version]="${CREATED[$version]:0:19}"
  done

  # Images utilisées par un conteneur (même arrêté) : docker refuserait de les supprimer.
  local image name
  while IFS=$'\t' read -r image name; do
    [ "$(familiar "${image%:*}")" = "$REPO" ] || continue
    tag="${image##*:}"
    for comp in "${COMPONENTS[@]}"; do
      if [[ "$tag" == "$comp-"* ]]; then USED[${tag#"$comp-"}]+="$name "; fi
    done
  done < <(docker ps -a --format '{{.Image}}{{"\t"}}{{.Names}}' || true)

  # Autres installations de Cursus du serveur (dossiers des projets compose) : leurs versions
  # gardées sont protégées, et leur historique sort les versions qu'elles ont connues du
  # nettoyage de celle-ci.
  local dir self other_inst
  self="$(readlink -f "$ROOT")"
  while IFS= read -r dir; do
    [ -n "$dir" ] && [ -f "$dir/deploy/.env" ] || continue
    [ "$(readlink -f "$dir")" != "$self" ] || continue
    other_inst="$(get_kv "$dir/deploy/.env" CURSUS_INSTANCE)"
    other_inst="${other_inst:-$dir}"
    while IFS= read -r version; do OTHER[$version]+="$other_inst "; done < <(kept_of "$dir")
    while read -r _ version; do INHIST[$version]+="$other_inst "; done < <(history_of "$dir")
  done < <(docker ps -a --format '{{.Label "com.docker.compose.project.working_dir"}}' | sort -u || true)

  local date
  while read -r date version; do HDATE[$version]="$date"; done < <(history_of "$ROOT")
}

# Décision pour chaque version présente : « garder <raison> » ou « supprimer ».
# Versions de cette instance (historique) et versions que personne n'a notées (images
# antérieures à l'historique), de la plus récente à la plus ancienne ; les N premières après
# l'actuelle sont gardées.
plan() {
  local n="$1" version date kept=0
  declare -gA DECISION=()
  while read -r date version; do
    if [ "$version" = "$CURRENT" ]; then
      DECISION[$version]="actuelle"
    elif [ -n "${OTHER[$version]:-}" ]; then
      DECISION[$version]="gardée par ${OTHER[$version]% }"
    elif [ -n "${USED[$version]:-}" ]; then
      DECISION[$version]="utilisée par ${USED[$version]% }"
    elif [ -z "${HDATE[$version]:-}" ] && [ -n "${INHIST[$version]:-}" ]; then
      DECISION[$version]="historique de ${INHIST[$version]% }"
    elif [ "$n" = tout ] || [ "$kept" -lt "$n" ]; then
      DECISION[$version]="gardée"
      kept=$((kept + 1))
    else
      DECISION[$version]="supprimer"
    fi
  done < <(for version in "${!PRESENT[@]}"; do
    echo "${HDATE[$version]:-${CREATED[$version]}} $version"
  done | sort -r)
}

human() {
  awk -v b="$1" 'BEGIN { split("o Ko Mo Go To", u, " "); i = 1
    while (b >= 1000 && i < 5) { b /= 1000; i++ } printf (i == 1 ? "%d %s" : "%.1f %s"), b, u[i] }'
}

list() {
  local n="$1" version date total=0 freed=0
  plan "$n"
  echo "Instance $INSTANCE, images $REPO, version actuelle : ${CURRENT:-?}"
  echo "Versions gardées en plus de l'actuelle : $n (changer : ./deploy/versions.sh garder N)"
  echo
  printf '%-16s %-20s %-10s %s\n' VERSION "MISE EN SERVICE" TAILLE "AU NETTOYAGE"
  while read -r date version; do
    local when="${HDATE[$version]:-}" what="${DECISION[$version]}"
    if [ -n "$when" ]; then when="${when:0:16}"; else when="(image ${CREATED[$version]:0:10})"; fi
    when="${when/T/ }"
    if [ "$what" = supprimer ]; then
      what="à supprimer"
      freed=$((freed + SIZE[$version]))
    fi
    total=$((total + SIZE[$version]))
    printf '%-16s %-20s %-10s %s\n' "$version" "$when" "$(human "${SIZE[$version]}")" "$what"
  done < <(for version in "${!PRESENT[@]}"; do
    echo "${HDATE[$version]:-${CREATED[$version]}} $version"
  done | sort -r)
  [ "${#PRESENT[@]}" -gt 0 ] || echo "(aucune image de $REPO)"
  echo
  echo "Tailles avec les couches partagées entre versions : la place libérée est plus petite."
  if [ "$freed" -gt 0 ]; then echo "Nettoyer : ./deploy/versions.sh nettoyer"; fi
  echo "Revenir à une version gardée : ./deploy/update.sh <version>"
}

# Supprime les images d'une version ; docker refuse celles qu'un conteneur utilise.
remove_version() {
  local version="$1" comp ok=0
  for comp in ${PRESENT[$version]}; do
    if docker rmi "$REPO:$comp-$version" >/dev/null; then ok=1; fi
  done
  if [ "$ok" -eq 1 ]; then echo "  supprimée : $version"; fi
}

clean() {
  local n="$1" version count=0
  plan "$n"
  for version in "${!DECISION[@]}"; do
    if [ "${DECISION[$version]}" = supprimer ]; then
      remove_version "$version"
      count=$((count + 1))
    fi
  done
  if [ "$count" -eq 0 ]; then
    echo "Anciennes versions : rien à supprimer (gardées en plus de l'actuelle : $n)."
  else
    echo "Anciennes versions : $count supprimée(s) (gardées en plus de l'actuelle : $n)."
  fi
}

remove() {
  local version status=0
  for version in "$@"; do
    if [ -z "${PRESENT[$version]:-}" ]; then
      echo "  $version : aucune image de cette version ici." >&2
      status=1
    elif [ "$version" = "$CURRENT" ]; then
      echo "  $version : version actuelle, gardée." >&2
      status=1
    elif [ -n "${OTHER[$version]:-}" ]; then
      echo "  $version : gardée par l'instance ${OTHER[$version]% } (à supprimer depuis son dossier)." >&2
      status=1
    elif [ -n "${USED[$version]:-}" ]; then
      echo "  $version : utilisée par ${USED[$version]% }, gardée." >&2
      status=1
    else
      remove_version "$version"
    fi
  done
  return "$status"
}

set_keep() {
  local n="$1" tmp
  [[ "$n" =~ ^([0-9]+|tout)$ ]] || {
    echo "Nombre invalide : « $n » (un nombre, ou « tout »)." >&2
    exit 2
  }
  tmp="$(mktemp "$DEPLOY_ENV.XXXXXX")"
  { grep -v '^VERSIONS_GARDEES=' "$DEPLOY_ENV" || true; } >"$tmp"
  echo "VERSIONS_GARDEES=$n" >>"$tmp"
  chmod --reference="$DEPLOY_ENV" "$tmp" 2>/dev/null || true
  mv -f "$tmp" "$DEPLOY_ENV"
  echo "Versions gardées en plus de l'actuelle : $n (deploy/.env)"
}

main() {
  local cmd="${1:-liste}" n
  [ "$#" -eq 0 ] || shift
  case "$cmd" in
    -h | --help)
      sed -n '2,/^[^#]/p' "${BASH_SOURCE[0]}" | sed '$d' | sed 's/^# \{0,1\}//'
      return 0
      ;;
    liste | list)
      load
      list "$(keep_of "$ROOT")"
      ;;
    nettoyer)
      n="${1:-$(keep_of "$ROOT")}"
      [[ "$n" =~ ^([0-9]+|tout)$ ]] || {
        echo "Nombre invalide : « $n » (un nombre, ou « tout »)." >&2
        return 2
      }
      load
      clean "$n"
      ;;
    garder)
      [ "$#" -eq 1 ] || {
        echo "Usage : ./deploy/versions.sh garder N (ou « tout »)" >&2
        return 2
      }
      load
      set_keep "$1"
      clean "$1"
      ;;
    supprimer)
      [ "$#" -gt 0 ] || {
        echo "Usage : ./deploy/versions.sh supprimer <version>... (voir ./deploy/versions.sh)" >&2
        return 2
      }
      load
      remove "$@"
      ;;
    *)
      echo "Commande inconnue : $cmd (voir --help)" >&2
      return 2
      ;;
  esac
}

main "$@"
