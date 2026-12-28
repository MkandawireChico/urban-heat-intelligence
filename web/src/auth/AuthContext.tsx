import { createContext, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { createClient } from "@supabase/supabase-js";
import type { Session, User } from "@supabase/supabase-js";

export const SUPABASE_URL = import.meta.env.VITE_SUPABASE_URL ?? "https://vkpurosmomfwuegsjfsz.supabase.co";
export const SUPABASE_PUBLISHABLE_KEY = import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY ?? "sb_publishable_RGf6r7Qi3KQmki0VkCjHfA_wA56RYbw";

export const supabase = createClient(SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, {
  auth: {
    storage: window.sessionStorage,
    storageKey: "uhi-supabase-auth",
    persistSession: true,
    autoRefreshToken: true,
    detectSessionInUrl: true,
  },
});

export type ArtifactRole = "artifact_reviewer" | "artifact_approver";

type AuthContextValue = {
  session: Session | null;
  user: User | null;
  roles: ArtifactRole[];
  isPlatformAdmin: boolean;
  recoverySession: boolean;
  loading: boolean;
  signIn: (email: string, password: string) => Promise<void>;
  requestPasswordReset: (email: string) => Promise<void>;
  updatePassword: (password: string) => Promise<void>;
  signOut: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

function isPlatformAdministrator(user: User | null): boolean {
  const value = user?.app_metadata?.heatadapt_roles;
  return Array.isArray(value) && value.includes("platform_admin");
}

function readArtifactRoles(user: User | null): ArtifactRole[] {
  const value = user?.app_metadata?.heatadapt_roles;
  if (!Array.isArray(value)) return [];
  return value.filter((role): role is ArtifactRole =>
    role === "artifact_reviewer" || role === "artifact_approver"
  );
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [recoverySession, setRecoverySession] = useState(false);

  useEffect(() => {
    let active = true;
    const { data: { subscription } } = supabase.auth.onAuthStateChange((event, nextSession) => {
      if (!active) return;
      setSession(nextSession);
      setUser(nextSession?.user ?? null);
      if (event === "PASSWORD_RECOVERY") setRecoverySession(true);
      else if (event === "SIGNED_IN" || event === "SIGNED_OUT") setRecoverySession(false);
      setLoading(false);
    });

    void (async () => {
      const { data, error } = await supabase.auth.getSession();
      if (!active) return;
      if (error || !data.session) {
        setSession(null);
        setUser(null);
        setLoading(false);
        return;
      }
      const { data: verified, error: userError } = await supabase.auth.getUser();
      if (!active) return;
      if (userError || !verified.user) {
        await supabase.auth.signOut({ scope: "local" });
        if (active) {
          setSession(null);
          setUser(null);
          setLoading(false);
        }
        return;
      }
      setSession(data.session);
      setUser(verified.user);
      setLoading(false);
    })();

    return () => {
      active = false;
      subscription.unsubscribe();
    };
  }, []);

  const value = useMemo<AuthContextValue>(() => ({
    session,
    user,
    roles: readArtifactRoles(user),
    isPlatformAdmin: isPlatformAdministrator(user),
    recoverySession,
    loading,
    signIn: async (email, password) => {
      const { data, error } = await supabase.auth.signInWithPassword({ email, password });
      if (error) throw error;
      setSession(data.session);
      setUser(data.user);
      setRecoverySession(false);
    },
    requestPasswordReset: async (email) => {
      const redirectTo = `${window.location.origin}/account/reset-password`;
      const { error } = await supabase.auth.resetPasswordForEmail(email, { redirectTo });
      if (error) throw error;
    },
    updatePassword: async (password) => {
      const { data, error } = await supabase.auth.updateUser({ password });
      if (error) throw error;
      if (data.user) setUser(data.user);
    },
    signOut: async () => {
      const { error } = await supabase.auth.signOut();
      if (error) throw error;
      setSession(null);
      setUser(null);
      setRecoverySession(false);
    },
  }), [session, user, loading, recoverySession]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider.");
  return context;
}
