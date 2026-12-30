/** Connexion avec un service extérieur (ACC-10). Le serveur ne donne que ceux qui sont configurés. */

export type ServiceKind = "google" | "github" | "discord";
export type LoginService = { kind: ServiceKind; label: string };
/** `email` null : pas relié. `available` faux : l'administrateur a retiré ce service. */
export type LinkedService = LoginService & {
  available: boolean;
  email: string | null;
  can_detach: boolean;
};
export type PendingLink = LoginService & { email: string; next: string };
/** `ready` : identifiant et secret enregistrés et lisibles. Le secret n'est jamais renvoyé. */
export type AdminLoginService = LoginService & {
  client_id: string | null;
  ready: boolean;
  callback_url: string;
  console_url: string;
  accounts: number;
};

const LABELS: Record<ServiceKind, string> = { google: "Google", github: "GitHub", discord: "Discord" };

export function isServiceKind(value: string | null): value is ServiceKind {
  return value !== null && Object.hasOwn(LABELS, value);
}

/** Message d'un retour raté (« ?service=google&erreur=ferme ») ; null : rien à dire. */
export function serviceFailure(params: { get(name: string): string | null }): string | null {
  const kind = params.get("service");
  const reason = params.get("erreur");
  if (!isServiceKind(kind) || !reason) return null;
  const label = LABELS[kind];
  switch (reason) {
    case "annule":
      return `Connexion avec ${label} annulée.`;
    case "expire":
      return `La connexion avec ${label} a pris trop de temps, ou a commencé dans un autre navigateur. Recommence.`;
    case "email":
      return `${label} n'a pas vérifié ton adresse e-mail. Vérifie-la chez ${label}, puis recommence.`;
    case "ferme":
      return `Aucun compte Cursus n'est relié à ce compte ${label}, et les inscriptions sont fermées.`;
    case "suspendu":
      return "Ce compte est suspendu : contacte l'administrateur du site.";
    case "autre-compte":
      return `Ce compte ${label} sert déjà à un autre compte Cursus.`;
    case "autre-service":
      return `Ton compte Cursus utilise un autre service : connecte-toi avec lui, puis relie ${label} dans Réglages.`;
    case "deja-relie":
      return `Un autre compte ${label} est déjà relié : retire-le d'abord.`;
    default:
      return `La connexion avec ${label} n'a pas marché. Réessaie, ou connecte-toi autrement.`;
  }
}

/** Ce que l'administrateur fait chez le service, dans l'ordre. */
export const SETUP_STEPS: Record<ServiceKind, string[]> = {
  google: [
    "Crée un projet s'il n'y en a pas. Google demande alors un nom d'application (Cursus), ton e-mail et le public : choisis « Externe ».",
    "Dans « Clients », crée un client de type « Application Web ».",
    "Dans « URI de redirection autorisés », ajoute l'adresse de retour ci-dessus, puis crée le client.",
    "Copie tout de suite l'identifiant et le code secret : Google ne montre le secret qu'une fois.",
    "Dans « Audience », clique sur « Publier l'application ». Sinon, seuls les comptes de test que tu ajoutes peuvent se connecter.",
  ],
  github: [
    "Dans « OAuth Apps », crée une application : nom Cursus, page d'accueil = l'adresse du site.",
    "Mets l'adresse de retour ci-dessus dans « Authorization callback URL ».",
    "Copie le Client ID, puis génère un « client secret » et copie-le.",
  ],
  discord: [
    "Crée une application nommée Cursus, puis ouvre « OAuth2 ».",
    "Dans « Redirects », ajoute l'adresse de retour ci-dessus et enregistre.",
    "Copie le Client ID, puis le « Client Secret » (« Reset Secret » pour l'afficher).",
  ],
};
