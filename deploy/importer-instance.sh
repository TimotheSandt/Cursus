#!/usr/bin/env bash
# Importe un compte (cours, progression, XP, documents, exercices...) depuis une autre instance
# du même serveur, par exemple de la staging vers la prod, sans rien perdre : les autres comptes ne
# changent pas, et pour ce compte la version la plus récente de chaque leçon et le meilleur score
# sont gardés. À lancer depuis le dossier de l'instance qui reçoit. L'autre instance n'est que lue.
#
# Usage :
#   ./deploy/importer-instance.sh /opt/cursus-staging            # demande le compte, montre le
#                                                                # bilan, puis demande l'accord
#   ./deploy/importer-instance.sh /opt/cursus-staging --compte moi@exemple.fr
#   ./deploy/importer-instance.sh /opt/cursus-staging --compte test@exemple.fr --vers moi@exemple.fr
#                                  # compte dont l'adresse n'est pas la même ici
#   ./deploy/importer-instance.sh /opt/cursus-staging --essai    # montre le bilan et s'arrête
#   ./deploy/importer-instance.sh /opt/cursus-staging --compte moi@exemple.fr -y  # sans question
#
# Le compte doit déjà exister ici. Ne sont pas importés : mot de passe, sessions, clés et
# réglages d'IA, partages avec d'autres comptes. Relancer le script n'ajoute rien en double.
#
# Avant d'écrire, la base d'ici est sauvegardée dans deploy/sauvegardes/ (retour en arrière :
# docs/DEPLOIEMENT.md). Le code d'ici doit être au moins aussi récent que celui de l'autre
# instance (les migrations ne savent pas revenir en arrière) ; le script le vérifie.
set -euo pipefail

BASE=cursus_import

main() {
  local root source="" account="" target="" yes=0 dry=0
  root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
  while [ $# -gt 0 ]; do
    case "$1" in
      -y | --yes) yes=1 ;;
      --essai) dry=1 ;;
      --compte | --vers)
        if [ $# -lt 2 ] || [ -z "$2" ]; then
          echo "$1 attend une adresse e-mail." >&2
          return 2
        fi
        if [ "$1" = --compte ]; then account="$2"; else target="$2"; fi
        shift
        ;;
      -h | --help)
        sed -n '2,/^[^#]/p' "${BASH_SOURCE[0]}" | sed '$d' | sed 's/^# \{0,1\}//'
        return 0
        ;;
      -*)
        echo "Option inconnue : $1 (voir --help)" >&2
        return 2
        ;;
      *) source="$1" ;;
    esac
    shift
  done
  if [ -z "$source" ]; then
    echo "Donner le dossier de l'autre instance, ex. ./deploy/importer-instance.sh /opt/cursus-staging" >&2
    return 2
  fi
  if [ "$yes" -eq 1 ] && [ -z "$account" ]; then
    echo "Avec -y, donner le compte : --compte moi@exemple.fr" >&2
    return 2
  fi
  source="$(cd "$source" 2>/dev/null && pwd -P)" || {
    echo "Dossier de l'autre instance introuvable." >&2
    return 1
  }
  local file
  for file in "$source/deploy/.env" "$root/deploy/.env"; do
    [ -f "$file" ] || {
      echo "$file manquant : les deux instances doivent être installées (deploy/install.sh)." >&2
      return 1
    }
  done
  local src_name dst_name
  src_name="$(get_kv "$source/deploy/.env" CURSUS_INSTANCE)"
  dst_name="$(get_kv "$root/deploy/.env" CURSUS_INSTANCE)"
  src_name="${src_name:-cursus}"
  dst_name="${dst_name:-cursus}"
  if [ "$source" = "$(cd "$root" && pwd -P)" ] || [ "$src_name" = "$dst_name" ]; then
    echo "L'import doit venir d'une autre instance (ici : « $dst_name », l'autre : « $src_name »)." >&2
    return 1
  fi

  SRC=(docker compose --env-file "$source/deploy/.env" -f "$source/compose.prod.yaml")
  DST=(docker compose --env-file "$root/deploy/.env" -f "$root/compose.prod.yaml")

  # L'API d'ici doit tourner (sa base est alors à jour) et contenir l'import.
  "${DST[@]}" exec -T backend .venv/bin/python -c "import app.transfer" 2>/dev/null </dev/null || {
    echo "L'API de « $dst_name » ne tourne pas, ou sa version ne sait pas encore importer :" \
      "la mettre à jour (deploy/update.sh), puis relancer. Rien n'a été modifié." >&2
    return 1
  }
  # Elle doit aussi connaître la version de la base de l'autre instance (migrations).
  local revs rev
  revs="$("${SRC[@]}" exec -T db psql -U cursus -d cursus -tA \
    -c "SELECT version_num FROM alembic_version" </dev/null)" || {
    echo "Base de « $src_name » illisible : cette instance tourne-t-elle ?" >&2
    return 1
  }
  for rev in $revs; do
    "${DST[@]}" exec -T backend .venv/bin/alembic show "$rev" >/dev/null 2>&1 </dev/null || {
      echo "Le code de « $dst_name » ne connaît pas la version $rev de la base de « $src_name »" \
        "(« $src_name » plus récente) : mettre « $dst_name » à jour (deploy/update.sh), puis" \
        "relancer. Rien n'a été modifié." >&2
      return 1
    }
  done

  TMP="$(mktemp -d)"
  trap cleanup EXIT

  echo "Lecture de la base de « $src_name » (elle n'est pas modifiée)..."
  "${SRC[@]}" exec -T db pg_dump -U cursus -Fc cursus >"$TMP/import.dump" </dev/null || {
    echo "pg_dump impossible sur « $src_name »." >&2
    return 1
  }
  # Copie temporaire à côté de la base d'ici, mise au même schéma ; supprimée à la fin.
  "${DST[@]}" exec -T db psql -U cursus -d postgres -q -v ON_ERROR_STOP=1 \
    -c "SET client_min_messages = warning" \
    -c "DROP DATABASE IF EXISTS $BASE WITH (FORCE)" \
    -c "CREATE DATABASE $BASE OWNER cursus" </dev/null
  "${DST[@]}" exec -T db pg_restore -U cursus -d "$BASE" --no-owner --exit-on-error \
    <"$TMP/import.dump"
  # shellcheck disable=SC2016 # DATABASE_URL est celle du conteneur
  "${DST[@]}" exec -T backend sh -c \
    'DATABASE_URL="${DATABASE_URL%/*}/$1" .venv/bin/alembic upgrade head' sh "$BASE" \
    >"$TMP/alembic.log" 2>&1 </dev/null || {
    cat "$TMP/alembic.log" >&2
    echo "Mise au même schéma impossible (voir ci-dessus). « $dst_name » n'a pas été modifiée." >&2
    return 1
  }

  if [ -z "$account" ]; then
    local list first
    list="$(run_import --comptes)"
    first="$(printf '%s\n' "$list" | head -n 1 | cut -f 1)"
    echo
    echo "Comptes de « $src_name » :"
    printf '%s\n' "$list" | sed 's/^/  /'
    read -r -p "Compte à importer [$first] : " account || true
    account="${account:-$first}"
  fi
  local args=(--compte "$account") summary
  if [ -n "$target" ]; then args+=(--vers "$target"); fi

  echo
  echo "Bilan de l'import de $account vers ${target:-$account} sur « $dst_name » :"
  summary="$(run_import "${args[@]}" --essai)" || {
    echo "Rien n'a été modifié. Compte à l'adresse différente ici : --vers adresse-ici" >&2
    return 1
  }
  printf '%s\n' "$summary"
  if [[ "$summary" == "Rien à ajouter"* ]]; then return 0; fi
  if [ "$dry" -eq 1 ]; then
    echo
    echo "Essai seulement : rien n'a été modifié."
    return 0
  fi
  if [ "$yes" -eq 0 ]; then
    local answer=""
    echo
    read -r -p "Importer (oui/non) [non] : " answer || true
    case "$(printf '%s' "$answer" | tr '[:upper:]' '[:lower:]')" in
      o | oui | y | yes) ;;
      *)
        echo "Annulé : rien n'a été modifié."
        return 1
        ;;
    esac
  fi

  local backup
  backup="$root/deploy/sauvegardes/avant-import-$(date +%Y%m%d-%H%M%S).dump"
  mkdir -p "$root/deploy/sauvegardes"
  chmod 700 "$root/deploy/sauvegardes"
  if ! (umask 077 && "${DST[@]}" exec -T db pg_dump -U cursus -Fc cursus >"$backup" </dev/null); then
    rm -f "$backup"
    echo "Sauvegarde de « $dst_name » impossible : import annulé, rien n'a été modifié." >&2
    return 1
  fi
  echo "Sauvegarde de « $dst_name » : $backup"
  run_import "${args[@]}" >/dev/null || {
    echo "Import échoué et annulé en entier : « $dst_name » n'a pas été modifiée." >&2
    return 1
  }
  echo "Import terminé. Recharge la page de « $dst_name » pour voir tes données."
}

# Lance l'import dans l'API d'ici, sur la copie temporaire.
run_import() {
  "${DST[@]}" exec -T backend .venv/bin/python -m app.transfer --base "$BASE" "$@" </dev/null
}

cleanup() {
  rm -rf "$TMP"
  "${DST[@]}" exec -T db psql -U cursus -d postgres -q -c "SET client_min_messages = warning" \
    -c "DROP DATABASE IF EXISTS $BASE WITH (FORCE)" </dev/null >/dev/null 2>&1 || true
}

# Valeur d'une clé dans un fichier KEY=valeur (guillemets simples retirés), vide sinon.
get_kv() {
  { grep -E "^$2=" "$1" || true; } | tail -n 1 | cut -d= -f2- | sed -e "s/^'//" -e "s/'$//"
}

main "$@"
