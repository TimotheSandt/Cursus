/**
 * Navigation de l'app (UI-13) : peu d'entrées visibles, le reste dans le menu du compte.
 *
 * - Barre du haut (et barre du bas sur téléphone) : ce qu'on fait tous les jours pour apprendre.
 * - Menu du compte (avatar) : ce qu'on ouvre de temps en temps (profil, documents, réglages…).
 */

/** `also` : autres pages qui allument cette entrée (et leurs sous-pages). */
export type NavItem = { href: string; label: string; icon: string; also?: readonly string[] };

/** Entrées principales : apprendre, revoir, jouer (culture G), explorer. */
export const PRIMARY_NAV: readonly NavItem[] = [
  { href: "/", label: "Accueil", icon: "🏠" },
  // Les pages d'un cours (`/courses/…`) allument « Parcours » ou « Révisions » selon sa forme.
  { href: "/parcours", label: "Parcours", icon: "🧭" },
  { href: "/revisions", label: "Révisions", icon: "🔁", also: ["/erreurs", "/cartes"] },
  { href: "/culture", label: "Culture G", icon: "🧠", also: ["/salons"] },
  { href: "/catalogue", label: "Catalogue", icon: "📚" },
];

/** Entrées secondaires, rangées dans le menu du compte. */
export const ACCOUNT_NAV: readonly NavItem[] = [
  { href: "/amis", label: "Amis et classements", icon: "👥" },
  { href: "/profil", label: "Profil et badges", icon: "🏅" },
  { href: "/assistant", label: "Assistant", icon: "💬" },
  { href: "/documents", label: "Mes documents", icon: "📄" },
  { href: "/couts", label: "Coûts des IA", icon: "💰" },
  { href: "/settings", label: "Réglages", icon: "⚙️" },
];

/** Entrée du menu du compte réservée à l'administrateur. */
export const ADMIN_NAV: NavItem = { href: "/administration", label: "Administration", icon: "🛡️" };

/** Vrai si `href` est la page affichée (ou une de ses sous-pages ; l'accueil seulement en exact).
 * Sur la page d'un cours, `course` (sa forme, une fois chargé) dit quelle entrée allumer : rien tant
 * qu'on ne la connaît pas, et les cartes d'un cours vont toujours avec « Révisions ». */
export function isActive(
  href: string,
  pathname: string,
  course?: { courseId: number; href: string } | null,
): boolean {
  if (href === "/") return pathname === "/";
  const inCourse = /^\/courses\/(\d+)(\/.*)?$/.exec(pathname);
  if (inCourse) {
    if (inCourse[2]?.startsWith("/cartes")) return href === "/revisions";
    return course?.courseId === Number(inCourse[1]) && course.href === href;
  }
  const item = [...PRIMARY_NAV, ...ACCOUNT_NAV].find((i) => i.href === href);
  return [href, ...(item?.also ?? [])].some((h) => pathname === h || pathname.startsWith(`${h}/`));
}

/** Vrai si la page affichée est une entrée du menu du compte (pour marquer l'avatar). */
export function inAccountMenu(pathname: string): boolean {
  return [...ACCOUNT_NAV, ADMIN_NAV].some((item) => isActive(item.href, pathname));
}

/** Largeur du contenu : large pour l'accueil, les cours et la carte ; moyenne pour les listes ; étroite sinon. */
export function pageWidth(pathname: string): string {
  if (pathname === "/" || pathname.startsWith("/courses/") || pathname === "/carte") return "max-w-6xl";
  if (["/couts", "/catalogue", "/parcours", "/revisions", "/erreurs", "/cartes"].includes(pathname))
    return "max-w-5xl";
  if (
    [
      "/culture",
      "/culture/interessantes",
      "/culture/redaction",
      "/settings",
      "/profil",
      "/amis",
      ADMIN_NAV.href,
    ].includes(pathname) ||
    /^\/salons(\/|$)/.test(pathname)
  )
    return "max-w-5xl";
  return "max-w-3xl";
}

/**
 * Discussion ouverte par le bouton d'assistant (en bas à droite) selon la page :
 * - dans un cours (`/courses/12`, ses niveaux) : la discussion propre à ce cours ;
 * - sur une leçon : rien ici, la leçon ouvre elle-même la discussion de son cours ;
 * - sur la page Assistant et la connexion : pas de bouton ;
 * - ailleurs : l'assistant global.
 */
export function assistantContext(pathname: string): { courseId: number } | "global" | null {
  if (
    pathname === "/assistant" ||
    pathname === "/login" ||
    pathname === "/mot-de-passe" ||
    pathname.startsWith("/lessons/")
  )
    return null;
  if (pathname.startsWith("/partage/") || pathname === "/connexion-app" || pathname === "/connexion-claude")
    return null;
  const course = /^\/courses\/(\d+)(?:\/|$)/.exec(pathname);
  if (course) return { courseId: Number(course[1]) };
  return "global";
}
