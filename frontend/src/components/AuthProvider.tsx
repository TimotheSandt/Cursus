"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { api, ApiError, UNAUTHORIZED_EVENT, type User } from "@/lib/api";
import {
  ACCOUNT_NAV,
  ADMIN_NAV,
  assistantContext,
  inAccountMenu,
  isActive,
  type NavItem,
  pageWidth,
  PRIMARY_NAV,
} from "@/lib/nav";
import { useCourseNavEntry } from "@/lib/navCourse";
import { AssistantDock } from "./AssistantDock";
import { CloudProposalsBanner } from "./CloudProposalsBanner";
import { LearningChips } from "./LearningChips";
import { RoomBubble } from "./RoomBubble";
import { UsernameStep } from "./UsernameForm";

type AuthState = { user: User | null; setUser: (user: User | null) => void; logout: () => Promise<void> };

const AuthContext = createContext<AuthState | null>(null);

export function useAuth(): AuthState {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth hors de AuthProvider");
  return value;
}

/** Pages accessibles sans compte. */
const PUBLIC_PATHS = ["/login", "/mot-de-passe"];

/**
 * Charge le compte connecté et protège les pages : sans compte, on est envoyé sur /login
 * (puis ramené à la page demandée après connexion).
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [checked, setChecked] = useState(false);
  const [unreachable, setUnreachable] = useState<string | null>(null);
  const pathname = usePathname();
  const course = useCourseNavEntry();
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
    // La requête compte aussi (demande d'une app d'IA, sujet d'un nouveau cours).
    if (mustLogin) router.replace(`/login?next=${encodeURIComponent(pathname + window.location.search)}`);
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

  // Compte sans pseudo (créé avant qu'il soit obligatoire, ou par un autre service) : on le
  // demande d'abord, puis la page voulue s'affiche.
  const unnamed = user !== null && !user.username && !isPublic;
  if (unnamed) content = <UsernameStep />;

  // La page de connexion et les leçons ont leur propre mise en page (M01, M07).
  const bare = isPublic || unnamed || pathname.startsWith("/lessons/");
  return (
    <AuthContext.Provider value={{ user, setUser, logout }}>
      {!bare && (
        <header className="topbar">
          <Link href="/" className="brand">
            Cursus <i className="md:hidden lg:inline">· carnet</i>
          </Link>
          {user && (
            <>
              <nav aria-label="Navigation principale" className="hidden flex-1 gap-1 md:flex">
                {PRIMARY_NAV.map((item) => (
                  <NavLink key={item.href} item={item} current={pathname} />
                ))}
              </nav>
              <span className="ml-auto flex items-center gap-3">
                <span className="hidden xl:flex">
                  <LearningChips />
                </span>
                <Link href="/nouveau" className="btn btn-rust btn-sm hidden sm:inline-flex">
                  + Nouveau cours
                </Link>
                <AccountMenu
                  email={user.email}
                  username={user.username}
                  isAdmin={user.is_admin}
                  pathname={pathname}
                  onLogout={logout}
                />
              </span>
            </>
          )}
        </header>
      )}
      {bare ? (
        <main className="flex w-full flex-1 flex-col">{content}</main>
      ) : (
        <main
          className={`mx-auto flex w-full flex-1 flex-col gap-10 px-5 pt-10 pb-28 sm:px-8 md:pb-12 ${pageWidth(pathname)}`}
        >
          {user?.is_admin && <CloudProposalsBanner />}
          {content}
        </main>
      )}
      {user && !unnamed && <Assistant pathname={pathname} />}
      {user?.username && !isPublic && <RoomBubble key={user.email} pathname={pathname} />}
      {!bare && user && (
        <nav aria-label="Navigation principale (mobile)" className="tabbar md:hidden">
          {PRIMARY_NAV.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className="tab"
              aria-current={isActive(item.href, pathname, course) ? "page" : undefined}
            >
              <span aria-hidden className="text-xl leading-none">
                {item.icon}
              </span>
              {item.label}
            </Link>
          ))}
          <Link href="/nouveau" className="tab" aria-current={pathname === "/nouveau" ? "page" : undefined}>
            <span aria-hidden className="text-xl leading-none">
              ➕
            </span>
            Nouveau
          </Link>
        </nav>
      )}
    </AuthContext.Provider>
  );
}

function NavLink({ item, current }: { item: NavItem; current: string }) {
  const course = useCourseNavEntry();
  return (
    <Link
      href={item.href}
      className="navlink px-2 lg:px-3.5"
      aria-current={isActive(item.href, current, course) ? "page" : undefined}
    >
      {item.label}
    </Link>
  );
}

/**
 * Menu du compte (avatar) : les pages qu'on ouvre de temps en temps et la déconnexion.
 * Se ferme au clic sur une entrée, au clic ailleurs et avec Échap.
 */
function AccountMenu({
  email,
  username,
  isAdmin,
  pathname,
  onLogout,
}: {
  email: string;
  username: string | null;
  isAdmin: boolean;
  pathname: string;
  onLogout: () => void;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const onPointer = (e: PointerEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("pointerdown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        className="avatar"
        data-current={inAccountMenu(pathname) || undefined}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label="Menu du compte"
        title={email}
        onClick={() => setOpen((o) => !o)}
      >
        {(username ?? email).charAt(0).toUpperCase()}
      </button>
      {open && (
        <div role="menu" className="menu pop">
          {username && <p className="truncate px-3 pt-1 font-bold">{username}</p>}
          <p className="truncate px-3 pt-1 pb-2 text-sm text-zinc-500">{email}</p>
          <div className="xl:hidden">
            <div className="px-3 pb-3">
              <LearningChips />
            </div>
          </div>
          {[...ACCOUNT_NAV, ...(isAdmin ? [ADMIN_NAV] : [])].map((item) => (
            <Link
              key={item.href}
              href={item.href}
              role="menuitem"
              className="menu-item"
              aria-current={isActive(item.href, pathname) ? "page" : undefined}
              onClick={() => setOpen(false)}
            >
              <span aria-hidden className="w-6 text-center">
                {item.icon}
              </span>
              {item.label}
            </Link>
          ))}
          <hr className="my-1 border-zinc-200 dark:border-zinc-800" />
          <button
            type="button"
            role="menuitem"
            className="menu-item w-full text-red-600"
            onClick={() => {
              setOpen(false);
              onLogout();
            }}
          >
            <span aria-hidden className="w-6 text-center">
              ⏻
            </span>
            Se déconnecter
          </button>
        </div>
      )}
    </div>
  );
}

/** Bouton d'assistant de la page : discussion du cours dans un cours, assistant global ailleurs. */
function Assistant({ pathname }: { pathname: string }) {
  const context = assistantContext(pathname);
  if (context === null) return null;
  return <AssistantDock courseId={context === "global" ? undefined : context.courseId} raised />;
}
