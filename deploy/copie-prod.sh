#!/usr/bin/env bash
# Copie les données de la prod (base : comptes, cours, progression, documents) dans une autre
# instance du même serveur, par exemple la staging, pour tester sur des données réelles. À
# lancer depuis le dossier de l'instance qui reçoit la copie. La prod n'est que lue (pg_dump).
#
# Usage :
#   ./deploy/copie-prod.sh /opt/cursus            # dossier de la prod ; confirmation demandée
#   ./deploy/copie-prod.sh /opt/cursus -y         # sans confirmation
#   ./deploy/copie-prod.sh /opt/cursus --sans-cles  # clés d'IA des comptes non copiées
#   ./deploy/copie-prod.sh /opt/cursus --no-start   # base copiée, API pas redémarrée
#
# Clés d'IA : elles sont chiffrées avec SECRET_KEY. Par défaut, la SECRET_KEY de la prod est
# reprise dans backend/.env de cette instance pour qu'elles restent lisibles. Avec --sans-cles,
# elles sont effacées de la copie (chaque compte les ressaisit sur la staging) et la
# SECRET_KEY de cette instance ne change pas. Les sessions de connexion ne sont jamais
# copiées : il faut se reconnecter sur la staging.
#
# La base de cette instance est remplacée entièrement, mais seulement une fois la copie
# complète : en cas d'échec, elle reste intacte. L'ancienne est gardée sous le nom
# cursus_avant_copie jusqu'à la copie suivante (retour en arrière : docs/DEPLOIEMENT.md).
# Le code de cette instance doit être au moins aussi récent que celui de la prod (les migrations ne savent pas revenir en arrière).
set -euo pipefail

main() {
  local root source="" yes=0 keys=1 start=1
  root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
  for arg in "$@"; do
    case "$arg" in
      -y | --yes) yes=1 ;;
      --sans-cles) keys=0 ;;
      --no-start) start=0 ;;
      -h | --help)
        sed -n '2,/^[^#]/p' "${BASH_SOURCE[0]}" | sed '$d' | sed 's/^# \{0,1\}//'
        return 0
        ;;
      -*)
        echo "Option inconnue : $arg (voir --help)" >&2
        return 2
        ;;
      *) source="$arg" ;;
    esac
  done
  if [ -z "$source" ]; then
    echo "Donner le dossier de la prod, ex. ./deploy/copie-prod.sh /opt/cursus" >&2
    return 2
  fi
  source="$(cd "$source" 2>/dev/null && pwd -P)" || {
    echo "Dossier de la prod introuvable." >&2
    return 1
  }
  local file
  for file in "$source/deploy/.env" "$source/backend/.env" "$root/deploy/.env" "$root/backend/.env"; do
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
    echo "La copie doit aller vers une autre instance (ici : « $dst_name », prod : « $src_name »)." >&2
    return 1
  fi

  local src=(docker compose --env-file "$source/deploy/.env" -f "$source/compose.prod.yaml")
  local dst=(docker compose --env-file "$root/deploy/.env" -f "$root/compose.prod.yaml")

  echo "Copie des données de « $src_name » ($source) vers « $dst_name » ($root)."
  echo "La base de « $dst_name » sera remplacée ; « $src_name » n'est que lue."
  if [ "$yes" -eq 0 ]; then
    local answer=""
    read -r -p "Continuer (oui/non) [non] : " answer || true
    case "$(printf '%s' "$answer" | tr '[:upper:]' '[:lower:]')" in
      o | oui | y | yes) ;;
      *)
        echo "Annulé."
        return 1
        ;;
    esac
  fi

  local tmp
  tmp="$(mktemp -d)"
  # shellcheck disable=SC2064 # chemin figé maintenant
  trap "rm -rf '$tmp'" EXIT

  echo "Sauvegarde de la base de « $src_name » (lecture seule)..."
  "${src[@]}" exec -T db pg_dump -U cursus -Fc cursus >"$tmp/prod.dump" || {
    echo "pg_dump impossible : la base de « $src_name » tourne-t-elle ?" >&2
    return 1
  }

  # Le code de cette instance doit connaître la version de la base de la prod (migrations) ;
  # vérifié avant de toucher à quoi que ce soit, avec l'image de l'API de cette instance.
  local revs rev
  revs="$("${src[@]}" exec -T db psql -U cursus -d cursus -tA \
    -c "SELECT version_num FROM alembic_version")" || {
    echo "Version de la base de « $src_name » illisible." >&2
    return 1
  }
  for rev in $revs; do
    if ! "${dst[@]}" run --rm --no-deps -T backend .venv/bin/alembic show "$rev" >/dev/null 2>&1; then
      echo "Le code de « $dst_name » ne connaît pas la version $rev de la base de « $src_name »" \
        "(prod plus récente, ou image de son API absente) : mettre « $dst_name » à jour (deploy/update.sh), puis relancer." \
        "Rien n'a été modifié." >&2
      return 1
    fi
  done

  echo "Copie dans une base temporaire de « $dst_name » (sa base actuelle reste en service)..."
  "${dst[@]}" up -d db >/dev/null 2>&1
  local i
  for i in $(seq 1 30); do
    if "${dst[@]}" exec -T db pg_isready -U cursus -q 2>/dev/null; then break; fi
    [ "$i" -lt 30 ] || {
      echo "La base de « $dst_name » ne démarre pas." >&2
      return 1
    }
    sleep 2
  done
  # La base actuelle n'est jamais supprimée avant que la copie soit complète : restauration dans
  # cursus_copie, puis bascule par renommage. L'ancienne base est gardée sous cursus_avant_copie
  # (filet) jusqu'à la copie suivante.
  local pg=("${dst[@]}" exec -T db psql -U cursus -d postgres -q -v ON_ERROR_STOP=1)
  if ! "${pg[@]}" -c "DROP DATABASE IF EXISTS cursus_copie WITH (FORCE)" \
    -c "CREATE DATABASE cursus_copie OWNER cursus"; then
    echo "Création de la base temporaire impossible (voir ci-dessus). La base de" \
      "« $dst_name » n'a pas été modifiée." >&2
    return 1
  fi
  # Sessions jamais reprises ; clés d'IA effacées avec --sans-cles.
  local sql="DELETE FROM auth_sessions;"
  if [ "$keys" -eq 0 ]; then sql+=" UPDATE ai_connections SET secret = NULL;"; fi
  if ! "${dst[@]}" exec -T db pg_restore -U cursus -d cursus_copie --no-owner --exit-on-error \
    <"$tmp/prod.dump" ||
    ! "${dst[@]}" exec -T db psql -U cursus -d cursus_copie -q -v ON_ERROR_STOP=1 -c "$sql"; then
    "${pg[@]}" -c "DROP DATABASE IF EXISTS cursus_copie WITH (FORCE)" || true
    echo "Restauration échouée (voir ci-dessus) : copie abandonnée, la base de « $dst_name »" \
      "n'a pas été modifiée. Corriger la cause puis relancer la copie." >&2
    return 1
  fi

  echo "Bascule de « $dst_name » sur la copie..."
  # L'API est arrêtée pendant la bascule (plus aucune connexion à la base) ; les deux
  # renommages se font dans une seule transaction : tout ou rien.
  "${dst[@]}" stop backend >/dev/null 2>&1 || true
  if ! "${pg[@]}" -c "DROP DATABASE IF EXISTS cursus_avant_copie WITH (FORCE)" \
    -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity
        WHERE datname = 'cursus' AND pid <> pg_backend_pid()" ||
    ! "${pg[@]}" -1 -c "ALTER DATABASE cursus RENAME TO cursus_avant_copie" \
      -c "ALTER DATABASE cursus_copie RENAME TO cursus"; then
    echo "Bascule impossible (voir ci-dessus) : la base de « $dst_name » n'a pas été modifiée" \
      "(copie laissée dans cursus_copie). Relancer l'API avec deploy/install.sh --non-interactive." >&2
    return 1
  fi
  echo "Ancienne base de « $dst_name » gardée sous cursus_avant_copie jusqu'à la prochaine copie."

  if [ "$keys" -eq 1 ]; then
    local key
    key="$(get_kv "$source/backend/.env" SECRET_KEY)"
    if [ -n "$key" ] && [ "$key" != "$(get_kv "$root/backend/.env" SECRET_KEY)" ]; then
      { grep -v '^SECRET_KEY=' "$root/backend/.env" || true; echo "SECRET_KEY=$key"; } \
        >"$root/backend/.env.nouveau"
      chmod 600 "$root/backend/.env.nouveau"
      mv -f "$root/backend/.env.nouveau" "$root/backend/.env"
      echo "SECRET_KEY de « $src_name » reprise : les clés d'IA copiées restent lisibles."
    fi
  else
    echo "Clés d'IA effacées de la copie : à ressaisir dans Réglages sur « $dst_name »."
  fi

  echo "Données copiées."
  rm -rf "$tmp"
  trap - EXIT
  if [ "$start" -eq 1 ]; then
    # Redémarrage avec la configuration enregistrée (migrations au démarrage de l'API).
    exec "$root/deploy/install.sh" --non-interactive
  fi
}

# Valeur d'une clé dans un fichier KEY=valeur (guillemets simples retirés), vide sinon.
get_kv() {
  { grep -E "^$2=" "$1" || true; } | tail -n 1 | cut -d= -f2- | sed -e "s/^'//" -e "s/'$//"
}

main "$@"
