#!/usr/bin/env bash
# Met à jour Cursus sur le serveur sans reposer de questions : récupère le code, puis relance
# l'installation avec les réponses déjà enregistrées (deploy/.env, backend/.env, htpasswd).
# Les conteneurs sont reconstruits, les migrations passent au démarrage de l'API et nginx est
# rechargé.
#
# Usage :
#   ./deploy/update.sh            # branche actuelle
#   ./deploy/update.sh dev        # passe sur la branche « dev » puis met à jour
#   ./deploy/update.sh --no-pull  # sans git (code déjà à jour)
#
# Pour changer une réponse (domaine, certificats, ports...) : ./deploy/install.sh
set -euo pipefail

# Tout est dans une fonction : bash la lit en entier avant de l'exécuter, donc un « git pull »
# qui modifie ce fichier en cours de route ne perturbe pas la suite.
main() {
  local root branch="" pull=1
  root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
  for arg in "$@"; do
    case "$arg" in
      --no-pull) pull=0 ;;
      -h | --help)
        sed -n '2,12p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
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

  if [ "$pull" -eq 1 ]; then
    cd "$root"
    if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
      echo "Fichiers du dépôt modifiés à la main (git status) : mise à jour annulée." >&2
      git status --short --untracked-files=no >&2
      return 1
    fi
    if [ -n "$branch" ]; then
      git fetch origin "$branch"
      git checkout "$branch"
    fi
    branch="$(git rev-parse --abbrev-ref HEAD)"
    echo "Mise à jour de la branche $branch"
    git pull --ff-only origin "$branch"
    git log -1 --format='Version : %h %s'
  fi

  # Réponses précédentes reprises par défaut ; mot de passe du site et de la base conservés.
  exec "$root/deploy/install.sh" --non-interactive
}

main "$@"
