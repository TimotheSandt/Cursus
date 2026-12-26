#!/usr/bin/env bash
# Versions de Cursus gardées sur ce serveur : historique des mises à jour et images Docker du
# registre (backend, frontend, deploy) encore présentes.
#
# Usage :
#   ./deploy/versions.sh list                # liste les versions et ce que le nettoyage ferait
#   ./deploy/versions.sh remove 1a2b3c4 ...  # supprime les images de ces versions
#   ./deploy/versions.sh clean               # garde l'actuelle + les N plus récentes (N :
#                                            # KEEP_VERSIONS de deploy/.env, 2 par défaut)
#   ./deploy/versions.sh clean 0             # idem avec N donné ici (0 : l'actuelle seule)
#   ./deploy/versions.sh clean --orphans     # supprime aussi les images qu'aucune instance n'a
#                                            # mises en service (jamais fait sans cette option)
#   ./deploy/versions.sh keep 3              # enregistre N (ou « all » : rien n'est supprimé)
#                                            # puis nettoie
#   ./deploy/versions.sh data                # taille des données de cette instance (volume de la
#                                            # base, base, 15 plus grosses tables)
# Sorties en anglais.
#
# Historique : deploy/.versions (date et version de chaque mise en service réussie), écrit par
# install.sh, qui nettoie ensuite de lui-même (donc update.sh aussi).
# Chaque instance (prod, staging) a sa liste et son nombre gardé : les versions d'une autre
# instance du serveur ne sont ni listées ni supprimées ici (une version mise en service par les
# deux reste tant que l'une la garde). Les autres instances sont trouvées par leurs conteneurs
# (même arrêtés) ; après un « docker compose down », leurs versions semblent n'appartenir à
# personne : ces images-là ne sont supprimées qu'avec « clean --orphans » ou « remove ».
# Jamais supprimées : la version actuelle et une image utilisée par un conteneur (même arrêté).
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
  n="$(get_kv "$1/deploy/.env" KEEP_VERSIONS)"
  if [[ "$n" =~ ^([0-9]+|all)$ ]]; then echo "$n"; else echo "$DEFAULT_KEEP"; fi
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
  if [ "$n" = all ]; then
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
    echo "Not installed here yet: run ./deploy/install.sh first" >&2
    exit 1
  fi
  IMAGES="$(get_kv "$DEPLOY_ENV" REGISTRY_IMAGES)"
  CURRENT="$(get_kv "$DEPLOY_ENV" CURSUS_VERSION)"
  INSTANCE="$(get_kv "$DEPLOY_ENV" CURSUS_INSTANCE)"
  INSTANCE="${INSTANCE:-cursus}"
  if [ -z "$IMAGES" ]; then
    echo "No image registry (REGISTRY_IMAGES): images are built here under a single tag," \
      "nothing to manage per version." >&2
    exit 0
  fi
  REPO="$(familiar "$IMAGES")"

  # Versions présentes : étiquettes <composant>-<version> du dépôt d'images.
  declare -gA PRESENT=() SIZE=() CREATED=() USED=() OTHER=() HDATE=() INHIST=()
  local line tag version comp
  while IFS= read -r line; do
    # Dernier « : » (un registre peut avoir un port : localhost:5000/cursus:backend-1a2b3c4).
    tag="${line##*:}"
    [ "$(familiar "${line%:*}")" = "$REPO" ] || continue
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

# Décision pour chaque version présente, et à qui elle appartient (OWNER) :
# - « own » : la version actuelle et celles de l'historique de cette instance ; les N plus
#   récentes après l'actuelle sont gardées, les suivantes supprimées sauf si une autre instance
#   les garde aussi ou si un conteneur les utilise ;
# - « other » : versions de l'historique d'une autre instance (ex. la prod vue depuis la
#   staging) : ni listées ni touchées ici, elles se gèrent depuis le dossier de cette instance ;
# - « orphan » : images qu'aucune instance trouvée n'a mises en service (téléchargées à la
#   main, antérieures à l'historique, instance arrêtée avec « down ») : supprimées seulement si
#   $2 vaut 1 (« clean --orphans »).
plan() {
  local n="$1" orphans="${2:-0}" version date kept=0
  declare -gA DECISION=() OWNER=()
  while read -r date version; do
    if [ "$version" = "$CURRENT" ]; then
      OWNER[$version]=own
      DECISION[$version]="current"
    elif [ -n "${HDATE[$version]:-}" ]; then
      OWNER[$version]=own
      if [ "$n" = all ] || [ "$kept" -lt "$n" ]; then
        DECISION[$version]="kept"
        kept=$((kept + 1))
      elif [ -n "${OTHER[$version]:-}" ]; then
        DECISION[$version]="kept (also used by ${OTHER[$version]% })"
      elif [ -n "${USED[$version]:-}" ]; then
        DECISION[$version]="kept (container ${USED[$version]% })"
      else
        DECISION[$version]="remove"
      fi
    elif [ -n "${INHIST[$version]:-}" ] || [ -n "${OTHER[$version]:-}" ]; then
      OWNER[$version]=other
      DECISION[$version]="other"
    else
      OWNER[$version]=orphan
      if [ -n "${USED[$version]:-}" ]; then
        DECISION[$version]="kept (container ${USED[$version]% })"
      elif [ "$orphans" -eq 1 ]; then
        DECISION[$version]="remove"
      else
        DECISION[$version]="kept (clean --orphans removes it)"
      fi
    fi
  done < <(for version in "${!PRESENT[@]}"; do
    echo "${HDATE[$version]:-${CREATED[$version]}} $version"
  done | sort -r)
}

human() {
  awk -v b="$1" 'BEGIN { split("B KB MB GB TB", u, " "); i = 1
    while (b >= 1000 && i < 5) { b /= 1000; i++ } printf (i == 1 ? "%d %s" : "%.1f %s"), b, u[i] }'
}

# Lignes du tableau pour les versions d'un propriétaire (own / orphan), plus récentes d'abord.
# Ajoute à FREED la taille de celles que le nettoyage supprimerait.
rows() {
  local owner="$1" version date when what
  while read -r date version; do
    [ "${OWNER[$version]}" = "$owner" ] || continue
    when="${HDATE[$version]:-}"
    if [ -n "$when" ]; then when="${when:0:16}"; else when="(built ${CREATED[$version]:0:10})"; fi
    when="${when/T/ }"
    what="${DECISION[$version]}"
    if [ "$what" = remove ]; then
      what="to remove"
      FREED=$((FREED + SIZE[$version]))
    fi
    printf '%-16s %-20s %-10s %s\n' "$version" "$when" "$(human "${SIZE[$version]}")" "$what"
  done < <(for version in "${!PRESENT[@]}"; do
    echo "${HDATE[$version]:-${CREATED[$version]}} $version"
  done | sort -r)
}

count_owner() {
  local version count=0
  for version in "${!OWNER[@]}"; do
    if [ "${OWNER[$version]}" = "$1" ]; then count=$((count + 1)); fi
  done
  echo "$count"
}

list() {
  local n="$1" others orphans instances
  FREED=0
  plan "$n"
  echo "Instance $INSTANCE, images $REPO, current version: ${CURRENT:-?}"
  echo "Versions kept besides the current one: $n (change: ./deploy/versions.sh keep N)"
  echo
  printf '%-16s %-20s %-10s %s\n' VERSION DEPLOYED SIZE "ON CLEAN"
  rows own
  [ "$(count_owner own)" -gt 0 ] || echo "(no version deployed by this instance yet)"
  orphans="$(count_owner orphan)"
  if [ "$orphans" -gt 0 ]; then
    echo
    echo "Not deployed by any running or stopped instance (downloaded by hand, older than the"
    echo "history, or an instance taken down):"
    rows orphan
  fi
  others="$(count_owner other)"
  if [ "$others" -gt 0 ]; then
    instances="$(for version in "${!OWNER[@]}"; do
      if [ "${OWNER[$version]}" = other ]; then echo "${INHIST[$version]:-${OTHER[$version]}}"; fi
    done | tr ' ' '\n' | sed '/^$/d' | sort -u | paste -sd ' ')"
    echo
    echo "Not shown: $others version(s) of other instances ($instances), managed from their folder."
  fi
  echo
  echo "Sizes include layers shared between versions: the space freed is smaller."
  if [ "$FREED" -gt 0 ]; then echo "Clean up: ./deploy/versions.sh clean"; fi
  echo "Roll back to a kept version: ./deploy/update.sh <version>"
}

# Supprime les images d'une version ; docker refuse celles qu'un conteneur utilise.
remove_version() {
  local version="$1" comp ok=0
  for comp in ${PRESENT[$version]}; do
    if docker rmi "$REPO:$comp-$version" >/dev/null; then ok=1; fi
  done
  if [ "$ok" -eq 1 ]; then echo "  removed: $version"; fi
}

clean() {
  local n="$1" version count=0
  plan "$n" "${2:-0}"
  for version in "${!DECISION[@]}"; do
    if [ "${DECISION[$version]}" = remove ]; then
      remove_version "$version"
      count=$((count + 1))
    fi
  done
  if [ "$count" -eq 0 ]; then
    echo "Old versions: nothing to remove (kept besides the current one: $n)."
  else
    echo "Old versions: $count removed (kept besides the current one: $n)."
  fi
}

remove() {
  local version status=0
  for version in "$@"; do
    if [ -z "${PRESENT[$version]:-}" ]; then
      echo "  $version: no image of this version here." >&2
      status=1
    elif [ "$version" = "$CURRENT" ]; then
      echo "  $version: current version, kept." >&2
      status=1
    elif [ -n "${HDATE[$version]:-}" ] && [ -n "${OTHER[$version]:-}" ]; then
      echo "  $version: also kept by instance ${OTHER[$version]% }, kept." >&2
      status=1
    elif [ -n "${OTHER[$version]:-}" ] ||
      { [ -z "${HDATE[$version]:-}" ] && [ -n "${INHIST[$version]:-}" ]; }; then
      local owner="${OTHER[$version]:-${INHIST[$version]}}"
      echo "  $version: version of instance ${owner% } (remove it from that instance's folder)." >&2
      status=1
    elif [ -n "${USED[$version]:-}" ]; then
      echo "  $version: used by ${USED[$version]% }, kept." >&2
      status=1
    else
      remove_version "$version"
    fi
  done
  return "$status"
}

set_keep() {
  local n="$1" tmp
  [[ "$n" =~ ^([0-9]+|all)$ ]] || {
    echo "Invalid number: '$n' (a number, or 'all')." >&2
    exit 2
  }
  tmp="$(mktemp "$DEPLOY_ENV.XXXXXX")"
  { grep -v '^KEEP_VERSIONS=' "$DEPLOY_ENV" || true; } >"$tmp"
  echo "KEEP_VERSIONS=$n" >>"$tmp"
  chmod --reference="$DEPLOY_ENV" "$tmp" 2>/dev/null || true
  mv -f "$tmp" "$DEPLOY_ENV"
  echo "Versions kept besides the current one: $n (deploy/.env)"
}

# Taille des données de l'instance de ce dossier (prod ou staging selon le dossier).
data() {
  [ -f "$DEPLOY_ENV" ] || {
    echo "Not installed here yet: run ./deploy/install.sh first" >&2
    exit 1
  }
  local dc=(docker compose --env-file "$DEPLOY_ENV" -f "$ROOT/compose.prod.yaml") instance
  instance="$(get_kv "$DEPLOY_ENV" CURSUS_INSTANCE)"
  echo "Instance ${instance:-cursus} ($ROOT)"
  echo
  echo "Database volume (${instance:-cursus}_db-data):"
  "${dc[@]}" exec -T db du -sh /var/lib/postgresql/data | awk '{ print "  " $1 }' || {
    echo "Database container not running: ${dc[*]} up -d db" >&2
    exit 1
  }
  echo
  "${dc[@]}" exec -T db psql -U cursus -d cursus -q -P footer=off -c \
    "select pg_size_pretty(pg_database_size('cursus')) as \"database size\";" -c \
    "select relname as \"table\", pg_size_pretty(pg_total_relation_size(relid)) as size,
       n_live_tup as \"rows (approx.)\"
     from pg_stat_user_tables order by pg_total_relation_size(relid) desc limit 15;"
  echo "Uploaded files are not kept as files: their text is stored in the database."
  echo "Docker images of this instance: ./deploy/versions.sh list"
}

main() {
  local cmd="${1:-list}" n
  [ "$#" -eq 0 ] || shift
  case "$cmd" in
    -h | --help)
      sed -n '2,/^[^#]/p' "${BASH_SOURCE[0]}" | sed '$d' | sed 's/^# \{0,1\}//'
      return 0
      ;;
    list)
      load
      list "$(keep_of "$ROOT")"
      ;;
    clean)
      local orphans=0
      if [ "${1:-}" = --orphans ]; then
        orphans=1
        shift
      fi
      n="${1:-$(keep_of "$ROOT")}"
      [[ "$n" =~ ^([0-9]+|all)$ ]] || {
        echo "Invalid number: '$n' (a number, or 'all')." >&2
        return 2
      }
      load
      clean "$n" "$orphans"
      ;;
    keep)
      [ "$#" -eq 1 ] || {
        echo "Usage: ./deploy/versions.sh keep N (or 'all')" >&2
        return 2
      }
      load
      set_keep "$1"
      clean "$1"
      ;;
    data)
      data
      ;;
    remove)
      [ "$#" -gt 0 ] || {
        echo "Usage: ./deploy/versions.sh remove <version>... (see ./deploy/versions.sh list)" >&2
        return 2
      }
      load
      remove "$@"
      ;;
    *)
      echo "Unknown command: $cmd (see --help)" >&2
      return 2
      ;;
  esac
}

main "$@"
