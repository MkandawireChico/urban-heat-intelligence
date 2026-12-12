import { useEffect, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import type { Session } from "@supabase/supabase-js";
import { supabase } from "./auth";

export default function AuthGate({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    if (!supabase) {
      setReady(true);
      return;
    }
    void supabase.auth.getSession().then(({ data }) => {
      setSession(data.session);
      setReady(true);
    });
    const { data } = supabase.auth.onAuthStateChange((_event, nextSession) => {
      setSession(nextSession);
      setMessage("");
    });
    return () => data.subscription.unsubscribe();
  }, []);

  async function requestSignIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!supabase) return;
    setBusy(true);
    setMessage("");
    const { error } = await supabase.auth.signInWithOtp({
      email: email.trim(),
      options: {
        shouldCreateUser: false,
        emailRedirectTo: window.location.origin,
      },
    });
    setMessage(error
      ? error.message
      : "If this address belongs to an invited account, a secure sign-in link has been sent.");
    setBusy(false);
  }

  async function signOut() {
    if (!supabase) return;
    await supabase.auth.signOut();
    setSession(null);
  }

  if (!ready) return <div className="auth-screen"><p>Checking secure session…</p></div>;

  if (!supabase) {
    return <div className="auth-screen"><section className="auth-card">
      <span className="auth-eyebrow">URBAN HEAT INTELLIGENCE</span>
      <h1>Authentication is not configured</h1>
      <p>The application is waiting for the Supabase project URL and publishable key in the frontend environment.</p>
    </section></div>;
  }

  if (!session) {
    return <div className="auth-screen"><section className="auth-card">
      <span className="auth-eyebrow">BLANTYRE · MALAWI</span>
      <h1>Sign in to the research workspace</h1>
      <p>Access is restricted to invited project accounts. Enter your registered email to request a secure sign-in link.</p>
      <form onSubmit={requestSignIn}>
        <label htmlFor="uhi-email">Email address</label>
        <input id="uhi-email" type="email" autoComplete="email" required value={email}
          onChange={event => setEmail(event.target.value)} placeholder="name@example.com" />
        <button type="submit" disabled={busy}>{busy ? "Sending…" : "Send secure sign-in link"}</button>
      </form>
      {message && <p className="auth-message" role="status">{message}</p>}
      <small>New account registration is disabled. An administrator must invite and assign a role to each user.</small>
    </section></div>;
  }

  return <div className="authenticated-workspace">
    <div className="auth-session-bar">
      <span>Signed in as {session.user.email ?? "authorised user"}</span>
      <button type="button" onClick={() => void signOut()}>Sign out</button>
    </div>
    {children}
  </div>;
}
