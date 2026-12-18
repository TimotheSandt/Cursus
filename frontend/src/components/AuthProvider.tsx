"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, ApiError, UNAUTHORIZED_EVENT, type User } from "@/lib/api";
import { LearningChips } from "./LearningChips";

type AuthState = { user: User | null; setUser: (user: User | null) => void; logout: () => Promise<void> };

const AuthContext = createContext<AuthState | null>(null);

export function useAuth(): AuthState {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth hors de AuthProvider");
  return value;
}

/** Pages accessibles sans compte. */
const PUBLIC_PATHS = ["/login"];

/**
 * Charge le compte connecté et protège les pages : sans compte, on est envoyé sur /login
 * (puis ramené à la page demandée après connexion).
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [checked, setChecked] = useState(false);
  const [unreachable, setUnreachable] = useState<string | null>(null);
  const pathname = usePathname();
  const router = useRouter();
  const isPublic = PUBLIC_PATHS.includes(pathname);

  useEffect(() => {
    let cancelled = false;
    api.me().then(
      (u) => {
        if (cancelled) return;
        setUser(u);
        setChecked(true);
      },
      (e: unknown) => {
        if (cancelled) return;
        if (e instanceof ApiError && e.status !== 401) setUnreachable(e.message);
        setUser(null);
        setChecked(true);
      },
    );
    const onUnauthorized = () => setUser(null);
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    return () => {
      cancelled = true;
      window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    };
  }, []);

  const mustLogin = checked && !user && !isPublic && !unreachable;
  useEffect(() => {
    if (mustLogin) router.replace(`/login?next=${encodeURIComponent(pathname)}`);
  }, [mustLogin, pathname, router]);

  const logout = useCallback(async () => {
    try {
      await api.logout();
    } finally {
      setUser(null);
      router.replace("/login");
    }
  }, [router]);

  let content: ReactNode = children;
  if (unreachable && !isPublic) content = <p className="text-red-600">{unreachable}</p>;
  else if (!isPublic && !user) content = <p className="text-zinc-500">Chargement…</p>;

  // La page de connexion et les leçons ont leur propre mise en page (M01, M07).
  const bare = isPublic || pathname.startsWith("/lessons/");
  return (
    <AuthContext.Provider value={{ user, setUser, logout }}>
      {!bare && (
        <header className="topbar flex-wrap">
          <Link href="/" className="brand">
            Cursus <i>· carnet</i>
          </Link>
          {user && (
            <>
              <nav aria-label="Navigation principale" className="flex flex-1 flex-wrap gap-1">
                <NavLink href="/" current={pathname}>
                  Accueil
                </NavLink>
                <NavLink href="/carte" current={pathname}>
                  Carte
                </NavLink>
                <NavLink href="/erreurs" current={pathname}>
                  Révisions
                </NavLink>
                <NavLink href="/catalogue" current={pathname}>
                  Catalogue
                </NavLink>
                <NavLink href="/documents" current={pathname}>
                  Documents
                </NavLink>
                <NavLink href="/assistant" current={pathname}>
                  Assistant
                </NavLink>
                <NavLink href="/couts" current={pathname}>
                  Coûts
                </NavLink>
                <NavLink href="/settings" current={pathname}>
                  Réglages
                </NavLink>
              </nav>
              <span className="flex items-center gap-3">
                <LearningChips />
                <button
                  type="button"
                  onClick={logout}
                  title={`Connecté : ${user.email}`}
                  className="text-sm font-semibold text-zinc-500 hover:text-red-600"
                  aria-label="Se déconnecter"
                >
                  <span className="hidden 2xl:inline">Se déconnecter</span>
                  <span className="2xl:hidden" aria-hidden>
                    ⏻
                  </span>
                </button>
                <Link href="/profil" className="avatar" aria-label="Mon profil" title="Mon profil">
                  {user.email.charAt(0).toUpperCase()}
                </Link>
              </span>
            </>
          )}
        </header>
      )}
      {bare ? (
        <main className="flex w-full flex-1 flex-col">{content}</main>
      ) : (
        <main className={`mx-auto flex w-full flex-1 flex-col gap-8 px-6 py-8 ${pageWidth(pathname)}`}>
          {content}
        </main>
      )}
    </AuthContext.Provider>
  );
}

/** Largeur du contenu : large pour l'accueil et les chemins de cours, étroite pour le reste. */
export function pageWidth(pathname: string): string {
  if (pathname === "/" || pathname.startsWith("/courses/")) return "max-w-6xl";
  if (pathname === "/couts" || pathname === "/catalogue" || pathname === "/erreurs") return "max-w-5xl";
  if (pathname === "/carte") return "max-w-6xl";
  return "max-w-3xl";
}

function NavLink({ href, current, children }: { href: string; current: string; children: ReactNode }) {
  const active = href === "/" ? current === "/" : current.startsWith(href);
  return (
    <Link href={href} className="navlink" aria-current={active ? "page" : undefined}>
      {children}
    </Link>
  );
}
