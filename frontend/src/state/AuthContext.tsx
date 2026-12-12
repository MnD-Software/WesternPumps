import React, { createContext, useContext, useEffect, useMemo, useState } from "react";
import axios from "axios";
import { login as apiLogin } from "../api/auth";
import { readMe } from "../api/users";
import type { User } from "../api/types";
import { modernQueryClient } from "../modern/queryClient";

const disableAuth = import.meta.env.VITE_DISABLE_AUTH === "true";

type AuthContextValue = {
  isAuthenticated: boolean;
  token: string | null;
  user: User | null;
  isAdmin: boolean;
  loadingUser: boolean;
  login: (email: string, password: string) => Promise<User | null>;
  refreshUser: () => Promise<User | null>;
  logout: () => void;
};

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [token, setToken] = useState<string | null>(localStorage.getItem("access_token"));
  const [user, setUser] = useState<User | null>(null);
  // True from the first render: a page must not judge access before the account has loaded.
  const [loadingUser, setLoadingUser] = useState(() => !disableAuth && Boolean(token));

  const value = useMemo<AuthContextValue>(
    () => ({
      isAuthenticated: disableAuth || Boolean(token),
      token,
      user,
      isAdmin: disableAuth ? true : user?.role === "admin",
      loadingUser: disableAuth ? false : loadingUser,
      login: async (email, password) => {
        if (disableAuth) return null;
        const data = await apiLogin(email, password);
        localStorage.setItem("access_token", data.access_token);
        setLoadingUser(true);
        setToken(data.access_token);
        try {
          const me = await readMe();
          setUser(me);
          return me;
        } catch {
          setUser(null);
          return null;
        }
      },
      refreshUser: async () => {
        if (disableAuth || !token) return null;
        try {
          const me = await readMe();
          setUser(me);
          return me;
        } catch {
          setUser(null);
          return null;
        }
      },
      logout: () => {
        if (disableAuth) return;
        localStorage.removeItem("access_token");
        // The next person at this computer must not see the last one's records.
        modernQueryClient.clear();
        setToken(null);
        setUser(null);
      }
    }),
    [loadingUser, token, user]
  );

  useEffect(() => {
    if (disableAuth) {
      setUser(null);
      setLoadingUser(false);
      return;
    }
    if (!token) {
      setUser(null);
      return;
    }
    let active = true;
    setLoadingUser(true);
    readMe()
      .then((me) => {
        if (active) setUser(me);
      })
      .catch((err) => {
        if (!active) return;
        if (axios.isAxiosError(err) && err.response?.status === 401) {
          localStorage.removeItem("access_token");
          modernQueryClient.clear();
          setToken(null);
        }
        setUser(null);
      })
      .finally(() => {
        if (active) setLoadingUser(false);
      });
    return () => {
      active = false;
    };
  }, [token]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
