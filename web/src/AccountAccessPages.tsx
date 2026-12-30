import { useState } from "react";
import type { ReactNode } from "react";
import type { FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { CheckCircle2, ShieldCheck } from "lucide-react";
import { supabase, useAuth } from "./auth/AuthContext";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

function AccessFrame({ title, description, children }: { title: string; description: string; children?: ReactNode }) {
  return <section className="panel account-access-panel">
    <div className="large-empty-icon"><ShieldCheck size={25}/></div>
    <span className="section-eyebrow">ACCOUNT ACCESS</span>
    <h1>{title}</h1>
    <p>{description}</p>
    {children}
    <Link to="/" className="auth-recovery-link">Return to the project overview</Link>
  </section>;
}

export function PasswordRecoveryRequestPage() {
  const { requestPasswordReset } = useAuth();
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true); setError(""); setSent(false);
    try {
      await requestPasswordReset(email.trim());
      setSent(true);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Password reset request failed.");
    } finally { setBusy(false); }
  }

  return <AccessFrame title="Reset your password" description="Enter the email address associated with your account. We will send a secure link to choose a new password.">
    <form className="account-access-form" onSubmit={submit}>
      <label>Email address<input type="email" required autoComplete="email" value={email} onChange={event => setEmail(event.target.value)} placeholder="name@example.com"/></label>
      {error && <p className="auth-inline-error" role="alert">{error}</p>}
      {sent && <p className="reviewer-admin-success" role="status"><CheckCircle2 size={16}/> If an account exists for this address, a password-reset link has been sent. Check your inbox and spam folder.</p>}
      <button className="auth-button" type="submit" disabled={busy || !email.trim()}>{busy ? "Sending link…" : "Send password-reset link"}</button>
    </form>
  </AccessFrame>;
}

export function PasswordResetPage() {
  const { session, recoverySession, loading, updatePassword, signOut } = useAuth();
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [busy, setBusy] = useState(false);
  const [complete, setComplete] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError("");
    if (password.length < 12) { setError("Use at least 12 characters."); return; }
    if (password !== confirmation) { setError("The passwords do not match."); return; }
    setBusy(true);
    try {
      await updatePassword(password);
      setComplete(true);
      await signOut();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Password update failed.");
    } finally { setBusy(false); }
  }

  if (loading) return <AccessFrame title="Verifying reset link" description="Checking your secure password-reset session…"><p>Please wait.</p></AccessFrame>;
  if (!session || !recoverySession) return <AccessFrame title="Reset link unavailable" description="This link is invalid, expired or already used. Request a new password-reset email to continue."><Link className="button button--secondary" to="/account/recovery">Request a new link</Link></AccessFrame>;
  if (complete) return <AccessFrame title="Password updated" description="Your new password has been saved. Sign in using your email address and new password."><Link className="button button--secondary" to="/">Return to sign in</Link></AccessFrame>;

  return <AccessFrame title="Choose a new password" description="Create a new password for your Urban Heat Intelligence account.">
    <form className="account-access-form" onSubmit={submit}>
      <label>New password<input type="password" required minLength={12} maxLength={256} autoComplete="new-password" value={password} onChange={event => setPassword(event.target.value)}/></label>
      <label>Confirm new password<input type="password" required minLength={12} maxLength={256} autoComplete="new-password" value={confirmation} onChange={event => setConfirmation(event.target.value)}/></label>
      <p className="auth-help">Use at least 12 characters. Avoid reusing a password from another service.</p>
      {error && <p className="auth-inline-error" role="alert">{error}</p>}
      <button className="auth-button" type="submit" disabled={busy || password.length < 12 || password !== confirmation}>{busy ? "Updating password…" : "Save new password"}</button>
    </form>
  </AccessFrame>;
}

export function AcceptInvitationPage() {
  const { session, loading } = useAuth();
  const [params] = useSearchParams();
  const token = params.get("invitation_token") ?? "";
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [complete, setComplete] = useState(false);
  const [error, setError] = useState("");

  async function createAccount(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError("");
    if (!token) { setError("The invitation token is missing."); return; }
    if (password.length < 12) { setError("Use at least 12 characters."); return; }
    if (password !== confirmation) { setError("The passwords do not match."); return; }
    setBusy(true);
    try {
      const redirectTo = window.location.origin + "/account/accept-invitation?invitation_token=" + encodeURIComponent(token);
      const { data, error: signupError } = await supabase.auth.signUp({
        email: email.trim(),
        password,
        options: { emailRedirectTo: redirectTo },
      });
      if (signupError) throw signupError;
      if (data.session) {
        setEmail(data.user?.email ?? email.trim());
      } else {
        setSent(true);
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Account creation failed. If you already have an account, sign in below.");
    } finally { setBusy(false); }
  }

  async function signInExisting(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(""); setBusy(true);
    try {
      const { error: signInError } = await supabase.auth.signInWithPassword({ email: email.trim(), password });
      if (signInError) throw signInError;
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Sign-in failed.");
    } finally { setBusy(false); }
  }

  async function acceptInvitation() {
    if (!session?.access_token || !token) return;
    setBusy(true); setError("");
    try {
      const response = await fetch(API_BASE + "/api/v1/admin/invitations/accept", {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: "Bearer " + session.access_token },
        body: JSON.stringify({ invitation_token: token }),
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail ?? "Invitation acceptance failed.");
      setComplete(true);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Invitation acceptance failed.");
    } finally { setBusy(false); }
  }

  if (loading) return <AccessFrame title="Checking invitation" description="Verifying your invitation session…"><p>Please wait.</p></AccessFrame>;
  if (!token) return <AccessFrame title="Invitation link is incomplete" description="The invitation token is missing. Ask the administrator to issue a new invitation." />;
  if (complete) return <AccessFrame title="Account setup complete" description="Your account is ready. The permissions assigned with your invitation are active. Sign in with your email and password."><Link className="button button--secondary" to="/">Open project</Link></AccessFrame>;
  if (session) return <AccessFrame title="Accept your invitation" description={"Confirm the project invitation for " + (session.user.email ?? "your account") + " to activate the permissions assigned by the administrator."}>
    {error && <p className="auth-inline-error" role="alert">{error}</p>}
    <button className="auth-button" type="button" onClick={() => void acceptInvitation()} disabled={busy}>{busy ? "Activating access…" : "Accept invitation"}</button>
  </AccessFrame>;
  if (sent) return <AccessFrame title="Check your email" description={"We sent a confirmation link to " + email + ". Open the link to verify your address, then return here to activate your invitation."}>
    <p className="auth-help">Your invitation token is preserved in the confirmation redirect. After verification, this page will show the final activation step.</p>
  </AccessFrame>;

  return <AccessFrame title="Set up your invited account" description="Create an account using the email address the administrator invited. Your permissions will activate only after email verification and invitation acceptance.">
    <form className="account-access-form" onSubmit={createAccount}>
      <label>Invited email address<input type="email" required autoComplete="email" value={email} onChange={event => setEmail(event.target.value)}/></label>
      <label>Create password<input type="password" required minLength={12} maxLength={256} autoComplete="new-password" value={password} onChange={event => setPassword(event.target.value)}/></label>
      <label>Confirm password<input type="password" required minLength={12} maxLength={256} autoComplete="new-password" value={confirmation} onChange={event => setConfirmation(event.target.value)}/></label>
      <p className="auth-help">Use at least 12 characters. Account creation alone does not grant access to protected workspaces.</p>
      {error && <p className="auth-inline-error" role="alert">{error}</p>}
      <button className="auth-button" type="submit" disabled={busy || !email.trim() || password.length < 12 || password !== confirmation}>{busy ? "Creating account…" : "Create account and password"}</button>
    </form>
    <div className="account-access-divider">Already have an account?</div>
    <form className="account-access-form" onSubmit={signInExisting}>
      <label>Email address<input type="email" required autoComplete="username" value={email} onChange={event => setEmail(event.target.value)}/></label>
      <label>Password<input type="password" required autoComplete="current-password" value={password} onChange={event => setPassword(event.target.value)}/></label>
      <button className="auth-button" type="submit" disabled={busy || !email.trim() || !password}>{busy ? "Signing in…" : "Sign in and accept invitation"}</button>
    </form>
  </AccessFrame>;
}
