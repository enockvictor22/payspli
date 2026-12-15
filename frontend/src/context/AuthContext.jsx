import { createContext, useContext, useEffect, useState } from "react";

import { authApi, setAccessToken } from "../services/api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    const previewParams = new URLSearchParams(window.location.search);
    if (import.meta.env.DEV && (previewParams.get("figmaPreview") === "1" || previewParams.get("preview") === "welcome" || previewParams.get("transactionsPreview") === "1" || previewParams.get("destinationsPreview") === "1")) {
      setUser({ id: "figma-preview-user", full_name: "Paul Clarke", email: "paul@example.test" });
      setLoading(false);
      return () => { cancelled = true; };
    }
    (async () => {
      try {
        const tokens = await authApi.refresh();
        setAccessToken(tokens.access_token);
        const me = await authApi.me();
        if (!cancelled) setUser(me);
      } catch {
        if (!cancelled) setUser(null);
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  async function applyTokens(tokens) {
    setAccessToken(tokens.access_token);
    const me = await authApi.me();
    setUser(me);
    return me;
  }

  async function login(email, password) {
    return applyTokens(await authApi.login({ email, password }));
  }

  async function verifyOtp(email, code) {
    return applyTokens(await authApi.verifyOtp({ email, code }));
  }

  async function refreshUser() {
    const me = await authApi.me();
    setUser(me);
    return me;
  }

  async function logout() {
    try {
      await authApi.logout();
    } finally {
      setAccessToken(null);
      setUser(null);
    }
  }

  return (
    <AuthContext.Provider value={{ user, loading, login, verifyOtp, refreshUser, logout, setUser }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
