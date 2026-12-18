"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, ApiError, UNAUTHORIZED_EVENT, type User } from "@/lib/api";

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

  return (
    <AuthContext.Provider value={{ user, setUser, logout }}>
      <header className="border-b border-zinc-200 dark:border-zinc-800">
        <nav className="mx-auto flex w-full max-w-3xl flex-wrap items-center gap-x-6 gap-y-2 px-6 py-3 whitespace-nowrap">
          <Link href="/" className="text-lg font-bold tracking-tight">
            Cursus
          </Link>
          {user && (
            <>
              <NavLink href="/">Mes cours</NavLink>
              <NavLink href="/catalogue">Catalogue</NavLink>
              <NavLink href="/documents">Documents</NavLink>
              <NavLink href="/assistant">Assistant</NavLink>
              <span className="ml-auto flex items-center gap-4">
                <NavLink href="/couts">Coûts</NavLink>
                <NavLink href="/profil">Profil</NavLink>
                <NavLink href="/settings">Réglages</NavLink>
                <button
                  type="button"
                  onClick={logout}
                  title={`Connecté : ${user.email}`}
                  className="text-sm text-zinc-600 hover:text-zinc-900 dark:text-zinc-400 dark:hover:text-zinc-100"
                >
                  Se déconnecter
                </button>
              </span>
            </>
          )}
        </nav>
      </header>
      <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-8 px-6 py-10">{content}</main>
    </AuthContext.Provider>
  );
}

function NavLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <Link
      href={href}
      className="text-sm text-zinc-600 hover:text-zinc-900 dark:text-zinc-400 dark:hover:text-zinc-100"
    >
      {children}
    </Link>
  );
}
