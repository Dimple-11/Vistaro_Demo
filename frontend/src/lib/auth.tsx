import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import {
  apiFetch,
  clearStoredSession,
  getStoredTokens,
  setStoredTokens,
  setStoredWorkspaceId,
} from "./api";

export interface User {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
}

export interface Workspace {
  id: string;
  name: string;
  slug: string;
  role: "owner" | "editor" | "approver" | "viewer";
  onboarding_completed: boolean;
  onboarding_data: Record<string, unknown>;
  kill_switch_active: boolean;
  created_at: string;
}

interface AuthContextValue {
  user: User | null;
  workspaces: Workspace[];
  currentWorkspace: Workspace | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  signup: (payload: {
    email: string;
    full_name: string;
    password: string;
    workspace_name: string;
  }) => Promise<void>;
  logout: () => Promise<void>;
  switchWorkspace: (workspaceId: string) => Promise<void>;
  refreshSessionData: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [currentWorkspace, setCurrentWorkspace] = useState<Workspace | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshSessionData = useCallback(async () => {
    const { accessToken, workspaceId } = getStoredTokens();
    if (!accessToken) {
      setUser(null);
      setWorkspaces([]);
      setCurrentWorkspace(null);
      setLoading(false);
      return;
    }
    try {
      const me = await apiFetch<User>("/api/auth/me");
      const wsList = await apiFetch<Workspace[]>("/api/workspaces");
      setUser(me);
      setWorkspaces(wsList);
      const selected = wsList.find((w) => w.id === workspaceId) || wsList[0] || null;
      if (selected) {
        setStoredWorkspaceId(selected.id);
      }
      setCurrentWorkspace(selected);
    } catch {
      clearStoredSession();
      setUser(null);
      setWorkspaces([]);
      setCurrentWorkspace(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshSessionData();
  }, [refreshSessionData]);

  const login = async (email: string, password: string) => {
    const data = await apiFetch<{ access_token: string; refresh_token: string }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    setStoredTokens(data.access_token, data.refresh_token);
    await refreshSessionData();
  };

  const signup = async (payload: {
    email: string;
    full_name: string;
    password: string;
    workspace_name: string;
  }) => {
    const data = await apiFetch<{ access_token: string; refresh_token: string }>("/api/auth/signup", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    setStoredTokens(data.access_token, data.refresh_token);
    await refreshSessionData();
  };

  const logout = async () => {
    const { refreshToken } = getStoredTokens();
    try {
      await apiFetch("/api/auth/logout", {
        method: "POST",
        body: JSON.stringify({ refresh_token: refreshToken || "" }),
      });
    } catch {
      // ignore
    }
    clearStoredSession();
    setUser(null);
    setWorkspaces([]);
    setCurrentWorkspace(null);
  };

  const switchWorkspace = async (workspaceId: string) => {
    setStoredWorkspaceId(workspaceId);
    await refreshSessionData();
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        workspaces,
        currentWorkspace,
        loading,
        login,
        signup,
        logout,
        switchWorkspace,
        refreshSessionData,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
