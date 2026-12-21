#!/usr/bin/env bash
# Met à jour Cursus sur le serveur sans reposer de questions : récupère le code, puis relance
# l'installation avec les réponses déjà enregistrées (deploy/.env, backend/.env, htpasswd).
# Avec un registre (REGISTRY_IMAGES), les images de la version sont téléchargées ; sinon elles
# sont construites ici. Les migrations passent au démarrage de l'API et nginx est rechargé.
#
# Usage :
#   ./deploy/update.sh            # version actuelle (branche : dernier état ; tag : inchangé)
#   ./deploy/update.sh dev        # dernier commit de la branche « dev » (son code et ses images)
#   ./deploy/update.sh v0.2.0     # passe sur la version publiée v0.2.0 (tag)
#   ./deploy/update.sh 1a2b3c4    # passe sur un commit précis (pour tester)
#   ./deploy/update.sh --no-pull  # sans téléchargement (fichiers déjà à jour)
#   ./deploy/update.sh --keep   # réponses déjà enregistrées gardées sans question ; seules
#                                 # celles qui manquent (nouvelle question d'une version) sont posées
#
# Sans dépôt git (fichiers de déploiement seuls, voir docs/DEPLOIEMENT.md) : les fichiers de
# déploiement de la version sont tirés de l'image <REGISTRY_IMAGES>:deploy-<version>.
#
# Anciennes versions : seules l'actuelle et les plus récentes sont gardées (KEEP_VERSIONS,
# 2 par défaut). Les lister, en supprimer, changer ce nombre : ./deploy/versions.sh list
#
# Pour changer une réponse (domaine, certificats, ports...) : ./deploy/install.sh
set -euo pipefail

# Tout est dans une fonction : bash la lit en entier avant de l'exécuter, donc un « git pull »
# qui modifie ce fichier en cours de route ne perturbe pas la suite.
main() {
  local root branch="" pull=1 mode=--non-interactive
  root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
  for arg in "$@"; do
    case "$arg" in
      --no-pull) pull=0 ;;
      --keep | -y) mode=--keep ;;
      -h | --help)
        # En-tête du fichier, jusqu'à la première ligne qui n'est pas un commentaire.
        sed -n '2,/^[^#]/p' "${BASH_SOURCE[0]}" | sed '$d' | sed 's/^# \{0,1\}//'
        return 0
        ;;
      -*)
        echo "Option inconnue : $arg (voir --help)" >&2
        return 2
        ;;
      *) branch="$arg" ;;
    esac
  done

  if [ ! -f "$root/deploy/.env" ] || [ ! -f "$root/backend/.env" ]; then
    echo "Pas encore installé ici : lance d'abord ./deploy/install.sh" >&2
    return 1
  fi

  if [ "$pull" -eq 1 ] && [ ! -d "$root/.git" ]; then
    bundle_update "$root" "$branch" || return 1
  elif [ "$pull" -eq 1 ]; then
    cd "$root"
    if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
      echo "Fichiers du dépôt modifiés à la main (git status) : mise à jour annulée." >&2
      git status --short --untracked-files=no >&2
      return 1
    fi
    git fetch --tags --force origin
    if [ -n "$branch" ] && git rev-parse -q --verify "refs/tags/$branch" >/dev/null; then
      # Version publiée : le code (compose, nginx) et les images de ce tag.
      echo "Passage à la version $branch"
      git checkout -q "refs/tags/$branch"
    elif [[ "$branch" =~ ^[0-9a-f]{7,40}$ ]] &&
      git rev-parse -q --verify "$branch^{commit}" >/dev/null; then
      # Un commit précis (pour tester) : son code et ses images.
      echo "Passage au commit $branch"
      git checkout -q "$branch^{commit}"
    else
      if [ -n "$branch" ]; then
        git fetch origin "$branch"
        git checkout "$branch"
      fi
      branch="$(git rev-parse --abbrev-ref HEAD)"
      if [ "$branch" = HEAD ]; then
        echo "Version figée (tag ou commit) : rien à récupérer. Pour changer : ./deploy/update.sh <version>"
      else
        echo "Mise à jour de la branche $branch"
        git pull --ff-only origin "$branch"
      fi
    fi
    git log -1 --format='Code : %h %s'
  fi
  # Version des images : celle du code récupéré (et non celle de la mise à jour précédente).
  unset CURSUS_VERSION

  # Réponses précédentes reprises par défaut ; mot de passe du site et de la base conservés.
  # Sans --keep : aucune question (une réponse manquante arrête le script) ; avec : seules
  # les réponses manquantes sont demandées.
  exec "$root/deploy/install.sh" "$mode"
}

# Fichiers de déploiement seuls : ceux de la version demandée (par défaut la version actuelle)
# sont extraits de l'image « deploy » du registre et remplacent les anciens. Les réponses
# (deploy/.env, backend/.env, certificats, htpasswd) ne sont pas dans l'image : elles restent.
bundle_update() {
  local root="$1" version="$2" images tmp id
  images="$(sed -n 's/^REGISTRY_IMAGES=//p' "$root/deploy/.env" | tail -n 1)"
  if [ -z "$images" ]; then
    echo "Pas de dépôt git ni de registre d'images (REGISTRY_IMAGES) : rien pour mettre à jour." >&2
    return 1
  fi
  if [ -z "$version" ]; then
    version="$(tr -d '[:space:]' <"$root/deploy/VERSION" 2>/dev/null || true)"
  fi
  # Une branche (dev, main...) n'a pas d'image à elle : son dernier commit, lu sur le dépôt du
  # code, donne la version exacte (les images n'ont que des étiquettes de version fixes).
  if [ -n "$version" ] && ! [[ "$version" =~ ^v[0-9]+\.[0-9]+(\.[0-9]+)?([-+][A-Za-z0-9.]+)?$ || "$version" =~ ^[0-9a-f]{7,40}$ ]]; then
    local source sha=""
    source="$(cat "$root/deploy/SOURCE" 2>/dev/null || echo https://github.com/TimotheSandt/Cursus)"
    if [[ "$version" =~ ^[A-Za-z0-9._/-]+$ ]]; then
      if command -v git >/dev/null; then
        sha="$(GIT_TERMINAL_PROMPT=0 git ls-remote "$source" "refs/heads/$version" 2>/dev/null | cut -c1-7)"
      else
        # Sans git : API GitHub (dépôt public) ; autre hébergeur : donner le commit.
        local repo="${source%/}"
        repo="${repo%.git}"
        repo="${repo#https://github.com/}"
        [[ "$repo" =~ ^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$ ]] &&
          sha="$(curl -fsS "https://api.github.com/repos/$repo/commits/$version" \
          2>/dev/null | grep -o '"sha": *"[0-9a-f]\{7\}' | head -n 1 | grep -o '[0-9a-f]\{7\}$')"
      fi
    fi
    # Pas une branche : la valeur est prise telle quelle comme version (ex. une étiquette
    # construite à la main) ; si elle n'existe pas, le téléchargement le dira.
    if [ -n "$sha" ]; then
      echo "Branche $version : dernier commit $sha"
      version="$sha"
    else
      echo "« $version » : ni branche lisible sur $source (réseau, dépôt privé, limite de" \
        "l'API GitHub ?), ni version ou commit ; essai comme étiquette telle quelle." >&2
    fi
  fi
  # Commit complet : les images portent les 7 premiers caractères.
  if [[ "$version" =~ ^[0-9a-f]{8,40}$ ]]; then version="${version:0:7}"; fi
  if ! [[ "$version" =~ ^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$ ]]; then
    echo "Version invalide ou inconnue : « $version ». Usage : ./deploy/update.sh v0.2.0" >&2
    return 1
  fi
  echo "Fichiers de déploiement : $images:deploy-$version"
  docker pull -q "$images:deploy-$version" >/dev/null || {
    echo "Version $version introuvable sur le registre (docker login fait ?)." >&2
    return 1
  }
  tmp="$(mktemp -d)"
  id="$(docker create "$images:deploy-$version" true)"
  # Conteneur temporaire supprimé même si la copie échoue.
  if ! docker cp "$id:/bundle/." "$tmp" >/dev/null; then
    docker rm -f "$id" >/dev/null
    rm -rf "$tmp"
    echo "Copie des fichiers de déploiement impossible." >&2
    return 1
  fi
  docker rm -f "$id" >/dev/null
  # Version d'images réelle (commit ou tag) notée par la CI dans le paquet.
  echo "Code : $(cat "$tmp/deploy/VERSION")"
  # Seuls les fichiers du paquet sont remplacés (jamais .env, htpasswd ni la configuration
  # générée). Un fichier modifié à la main depuis la dernière extraction
  # (empreintes dans deploy/.paquet.sha256) est d'abord sauvegardé.
  # Deux temps : tout est copié à côté (.nouveau) ; si une copie échoue, rien n'est remplacé.
  # Puis des renommages (atomiques : bash lit encore ce script pendant ce temps).
  # (set -e ne s'applique pas ici : appel suivi de « || return 1 », d'où les tests.)
  local file f problem backup manifest="$root/deploy/.paquet.sha256" saved=0 files=()
  backup="$root/deploy/ancien-$(date +%Y%m%d-%H%M%S)"
  # Fichiers du paquet (ce que deploy.Dockerfile y met), sauf ceux propres à ce serveur.
  while IFS= read -r file; do
    case "$file" in
      *.env | deploy/nginx/htpasswd | deploy/nginx/cursus.conf | deploy/nginx/*.inc | \
        deploy/.paquet.sha256 | deploy/.versions | */..* | ..* | /*)
        echo "Fichier ignoré dans le paquet : $file" >&2
        continue
        ;;
    esac
    files+=("$file")
    problem=""
    # Fichier modifié à la main : sauvegardé avant tout remplacement.
    if [ -f "$root/$file" ] && [ -f "$manifest" ] &&
      ! (cd "$root" && awk -v f="$file" '$2 == f' "$manifest" | sha256sum -c --status 2>/dev/null); then
      if mkdir -p "$backup/$(dirname "$file")" && cp -p "$root/$file" "$backup/$file"; then
        saved=1
      else
        problem="Sauvegarde de $file (modifié à la main)"
      fi
    fi
    if [ -z "$problem" ] &&
      ! { mkdir -p "$root/$(dirname "$file")" && cp -T "$tmp/$file" "$root/$file.nouveau"; }; then
      problem="Copie de $file"
    fi
    if [ -n "$problem" ]; then
      for f in "${files[@]}"; do rm -f "$root/$f.nouveau"; done
      rm -rf "$tmp"
      echo "$problem impossible : mise à jour arrêtée, aucun fichier remplacé." >&2
      return 1
    fi
  done < <(cd "$tmp" && find . -type f | sed 's|^\./||' | sort)
  for file in "${files[@]}"; do
    mv -fT "$root/$file.nouveau" "$root/$file" || {
      for f in "${files[@]}"; do rm -f "$root/$f.nouveau"; done
      rm -rf "$tmp"
      echo "Remplacement de $file impossible : relancer update.sh." >&2
      return 1
    }
  done
  (cd "$tmp" && find . -type f | sed 's|^\./||' | sort | xargs sha256sum) >"$manifest"
  rm -rf "$tmp"
  if [ "$saved" -eq 1 ]; then echo "Fichiers modifiés à la main, sauvegardés dans $backup"; fi
}

main "$@"
