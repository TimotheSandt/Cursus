/** Session de l'app : adresse du serveur et jeton, gardés dans le trousseau du téléphone. */

import * as SecureStore from "expo-secure-store";
import { createContext, use, useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { Platform } from "react-native";
import { login as apiLogin, makeApi, type Api, type User } from "./api";

const SERVER_KEY = "cursus.server";
const TOKEN_KEY = "cursus.token";

// Le trousseau n'existe pas sur le web (aperçu `expo start --web`) : stockage du navigateur.
const store = {
  get: (key: string) =>
    Platform.OS === "web"
      ? Promise.resolve(globalThis.localStorage?.getItem(key) ?? null)
      : SecureStore.getItemAsync(key),
  set: (key: string, value: string) =>
    Platform.OS === "web"
      ? Promise.resolve(globalThis.localStorage?.setItem(key, value))
      : SecureStore.setItemAsync(key, value),
  remove: (key: string) =>
    Platform.OS === "web"
      ? Promise.resolve(globalThis.localStorage?.removeItem(key))
      : SecureStore.deleteItemAsync(key),
};

type SessionState = {
  /** false tant que le trousseau n'a pas été lu. */
  ready: boolean;
  server: string | null;
  token: string | null;
  user: User | null;
  api: Api | null;
  signIn: (server: string, email: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
};

const SessionContext = createContext<SessionState | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(false);
  const [server, setServer] = useState<string | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<User | null>(null);

  useEffect(() => {
    let alive = true;
    Promise.all([store.get(SERVER_KEY), store.get(TOKEN_KEY)])
      .then(([s, t]) => {
        if (!alive) return;
        setServer(s);
        setToken(t);
      })
      .finally(() => alive && setReady(true));
    return () => {
      alive = false;
    };
  }, []);

  const forget = useCallback(async () => {
    await store.remove(TOKEN_KEY);
    setToken(null);
    setUser(null);
  }, []);

  const api = useMemo(
    () => (server && token ? makeApi({ server, token }, () => void forget()) : null),
    [server, token, forget],
  );

  useEffect(() => {
    if (!api) return;
    let alive = true;
    api
      .me()
      .then((u) => alive && setUser(u))
      .catch(() => {
        /* hors ligne : on garde le jeton ; un 401 l'efface (onUnauthorized) */
      });
    return () => {
      alive = false;
    };
  }, [api]);

  const signIn = useCallback(async (address: string, email: string, password: string) => {
    const result = await apiLogin(address, email.trim(), password);
    await store.set(SERVER_KEY, address);
    await store.set(TOKEN_KEY, result.token);
    setServer(address);
    setToken(result.token);
    setUser(result.user);
  }, []);

  const signOut = useCallback(async () => {
    try {
      await api?.logout();
    } catch {
      /* déjà fermée côté serveur, ou hors ligne : on oublie le jeton quand même */
    }
    await forget();
  }, [api, forget]);

  const value = useMemo(
    () => ({ ready, server, token, user, api, signIn, signOut }),
    [ready, server, token, user, api, signIn, signOut],
  );
  return <SessionContext value={value}>{children}</SessionContext>;
}

export function useSession(): SessionState {
  const value = use(SessionContext);
  if (!value) throw new Error("useSession hors de SessionProvider");
  return value;
}

/** API de la session ; à n'utiliser que dans les écrans réservés aux comptes connectés. */
export function useApi(): Api {
  const { api } = useSession();
  if (!api) throw new Error("useApi sans connexion");
  return api;
}
