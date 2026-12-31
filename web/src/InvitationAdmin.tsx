import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { AlertCircle, Clipboard, RefreshCw, Send, ShieldCheck } from "lucide-react";
import { useAuth } from "./auth/AuthContext";

type Invitation = {
  invitation_id: string;
  email: string;
  assigned_roles: string[];
  status: string;
  created_by: string;
  created_at: string;
  expires_at: string;
  last_sent_at: string | null;
  resend_count: number;
  accepted_by: string | null;
  accepted_at: string | null;
  revoked_by: string | null;
  revoked_at: string | null;
  revoke_reason: string | null;
  version: number;
};
type InvitationPage = { invitations: Invitation[]; has_more: boolean; next_before_created_at: string | null };
const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

function validateInvitationPage(value: unknown): InvitationPage {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error("Invitation service returned an invalid response.");
  }
  const payload = value as Record<string, unknown>;
  if (!Array.isArray(payload.invitations) || typeof payload.has_more !== "boolean" ||
      !(payload.next_before_created_at === null || typeof payload.next_before_created_at === "string")) {
    throw new Error("Invitation service returned invalid pagination metadata.");
  }
  const invitations = payload.invitations.map((entry, index) => {
    if (typeof entry !== "object" || entry === null || Array.isArray(entry)) {
      throw new Error(`Invitation record ${index + 1} is invalid.`);
    }
    const row = entry as Record<string, unknown>;
    const validNullableDate = (field: unknown) => field === null || (typeof field === "string" && !Number.isNaN(Date.parse(field)));
    if (
      typeof row.invitation_id !== "string" || !row.invitation_id.trim() ||
      typeof row.email !== "string" || !row.email.includes("@") ||
      !Array.isArray(row.assigned_roles) || !row.assigned_roles.every((role: unknown) => typeof role === "string" && role.trim()) ||
      typeof row.status !== "string" || !["pending", "accepted", "revoked", "expired"].includes(row.status) ||
      !row.assigned_roles.every((role: string) => ["artifact_reviewer", "artifact_approver"].includes(role)) ||
      typeof row.created_by !== "string" || !row.created_by.trim() ||
      typeof row.created_at !== "string" || Number.isNaN(Date.parse(row.created_at)) ||
      typeof row.expires_at !== "string" || Number.isNaN(Date.parse(row.expires_at)) ||
      !validNullableDate(row.last_sent_at) || !validNullableDate(row.accepted_at) || !validNullableDate(row.revoked_at) ||
      !(row.accepted_by === null || typeof row.accepted_by === "string") ||
      !(row.revoked_by === null || typeof row.revoked_by === "string") ||
      !(row.revoke_reason === null || typeof row.revoke_reason === "string") ||
      !Number.isSafeInteger(row.resend_count) || (row.resend_count as number) < 0 || (row.resend_count as number) > 5 ||
      !Number.isSafeInteger(row.version) || (row.version as number) < 1
    ) throw new Error(`Invitation record ${index + 1} has invalid identity, status or audit fields.`);
    return row as unknown as Invitation;
  });
  if (new Set(invitations.map(row => row.invitation_id)).size !== invitations.length) {
    throw new Error("Invitation service returned duplicate invitation identifiers.");
  }
  if (payload.has_more && (
    typeof payload.next_before_created_at !== "string" ||
    Number.isNaN(Date.parse(payload.next_before_created_at)) ||
    !invitations.length ||
    Date.parse(payload.next_before_created_at) !== Date.parse(invitations[invitations.length - 1].created_at)
  )) {
    throw new Error("Invitation pagination cursor is missing or does not match the last invitation.");
  }
  if (!payload.has_more && payload.next_before_created_at !== null) {
    throw new Error("Invitation service returned a cursor without another page.");
  }
  for (let index = 1; index < invitations.length; index += 1) {
    if (Date.parse(invitations[index - 1].created_at) < Date.parse(invitations[index].created_at)) {
      throw new Error("Invitation service returned records outside newest-first order.");
    }
  }
  return { invitations, has_more: payload.has_more, next_before_created_at: payload.next_before_created_at as string | null };
}

function validateInvitationMutation(value: unknown, requireToken: boolean): { token?: string; disclosure?: string } {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error("Invitation service returned an invalid mutation response.");
  }
  const payload = value as Record<string, unknown>;
  const invitation = payload.invitation;
  if (typeof invitation !== "object" || invitation === null || Array.isArray(invitation) ||
      typeof (invitation as Record<string, unknown>).invitation_id !== "string" ||
      !(invitation as Record<string, unknown>).invitation_id) {
    throw new Error("Invitation service did not confirm the invitation record.");
  }
  if (requireToken && (typeof payload.invitation_token !== "string" || !payload.invitation_token.trim())) {
    throw new Error("Invitation was updated but the one-time token was not returned. Refresh the invitation list and reconcile the record before issuing another invitation.");
  }
  if (payload.token_disclosure !== undefined && typeof payload.token_disclosure !== "string") {
    throw new Error("Invitation service returned invalid token disclosure text.");
  }
  return {
    token: typeof payload.invitation_token === "string" ? payload.invitation_token : undefined,
    disclosure: typeof payload.token_disclosure === "string" ? payload.token_disclosure : undefined,
  };
}

async function responseError(response: Response, fallback: string): Promise<Error> {
  let message = fallback;
  try {
    const payload = await response.json();
    const detail = payload?.detail;
    if (typeof detail === "string") message = detail;
    else if (detail) message = JSON.stringify(detail);
  } catch {
    const body = await response.text().catch(() => "");
    if (body) message = body;
  }
  if (response.status === 401) message = "Your administrator session is no longer valid. Sign in again.";
  if (response.status === 403 && /mfa|aal2/i.test(message)) message = "Complete privileged administrator MFA verification, then refresh this page.";
  if (response.status === 403 && !/mfa|aal2/i.test(message)) message = "Your account is not authorized to manage invitations.";
  return new Error(message);
}

export default function InvitationAdmin() {
  const { session, isPlatformAdmin } = useAuth();
  const [email, setEmail] = useState("");
  const [roles, setRoles] = useState<string[]>(["artifact_reviewer"]);
  const [expiry, setExpiry] = useState(72);
  const [page, setPage] = useState<InvitationPage>({ invitations: [], has_more: false, next_before_created_at: null });
  const [cursorStack, setCursorStack] = useState<string[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [creating, setCreating] = useState(false);
  const [actionId, setActionId] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [oneTimeToken, setOneTimeToken] = useState("");
  const [tokenMessage, setTokenMessage] = useState("");
  const [revokeReasons, setRevokeReasons] = useState<Record<string, string>>({});
  const [resendExpiry, setResendExpiry] = useState<Record<string, number>>({});
  const loadRequest = useRef(0);
  const loadController = useRef<AbortController | null>(null);
  const mutationInFlight = useRef(false);

  const load = useCallback(async (before: string | null = null) => {
    if (!session?.access_token || !isPlatformAdmin) return;
    loadController.current?.abort();
    const controller = new AbortController();
    loadController.current = controller;
    const requestId = ++loadRequest.current;
    setBusy(true);
    setError("");
    setPage({ invitations: [], has_more: false, next_before_created_at: null });
    try {
      const params = new URLSearchParams({ limit: "50" });
      if (before) params.set("before_created_at", before);
      const response = await fetch(API_BASE + "/api/v1/admin/invitations?" + params.toString(), {
        headers: { Authorization: "Bearer " + session.access_token },
        signal: controller.signal,
      });
      if (!response.ok) throw await responseError(response, "Unable to load invitations.");
      const payload = validateInvitationPage(await response.json() as unknown);
      if (requestId === loadRequest.current) setPage(payload);
    } catch (reason) {
      if (requestId === loadRequest.current && !controller.signal.aborted) {
        setPage({ invitations: [], has_more: false, next_before_created_at: null });
        setError(reason instanceof Error ? reason.message : "Unable to load invitations.");
      }
    } finally {
      if (requestId === loadRequest.current) { setBusy(false); loadController.current = null; }
    }
  }, [session?.access_token, isPlatformAdmin]);

  useEffect(() => {
    void load(cursor);
    return () => {
      loadRequest.current += 1;
      loadController.current?.abort();
      loadController.current = null;
    };
  }, [load, cursor]);

  async function createInvitation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!session?.access_token || mutationInFlight.current) return;
    mutationInFlight.current = true;
    setCreating(true);
    setError("");
    setNotice("");
    setOneTimeToken("");
    setTokenMessage("");
    try {
      const response = await fetch(API_BASE + "/api/v1/admin/invitations", {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: "Bearer " + session.access_token },
        body: JSON.stringify({ email: email.trim(), roles, expires_in_hours: expiry }),
      });
      if (!response.ok) throw await responseError(response, "Unable to create invitation.");
      const payload = validateInvitationMutation(await response.json(), true);
      setOneTimeToken(window.location.origin + "/account/accept-invitation?invitation_token=" + encodeURIComponent(payload.token as string));
      setTokenMessage(payload.disclosure ?? "Copy this token now. The token is shown once.");
      setEmail("");
      setNotice("Invitation created. Copy the secure link and send it to the invited person.");
      setCursor(null);
      setCursorStack([]);
      await load(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to create invitation.");
    } finally {
      mutationInFlight.current = false;
      setCreating(false);
    }
  }

  async function invitationAction(invitation: Invitation, action: "revoke" | "resend") {
    if (!session?.access_token || mutationInFlight.current) return;
    const reason = revokeReasons[invitation.invitation_id]?.trim() ?? "";
    if (action === "revoke" && reason.length < 10) {
      setError("Enter a revocation reason of at least 10 characters.");
      return;
    }
    mutationInFlight.current = true;
    setActionId(invitation.invitation_id);
    setError("");
    setNotice("");
    setOneTimeToken("");
    setTokenMessage("");
    try {
      const response = await fetch(API_BASE + "/api/v1/admin/invitations/" + encodeURIComponent(invitation.invitation_id) + "/" + action, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: "Bearer " + session.access_token },
        body: JSON.stringify(action === "revoke" ? { reason } : { expires_in_hours: resendExpiry[invitation.invitation_id] ?? 72 }),
      });
      if (!response.ok) throw await responseError(response, action === "revoke" ? "Unable to revoke invitation." : "Unable to replace invitation token.");
      const payload = validateInvitationMutation(await response.json(), action === "resend");
      if (action === "resend") {
        setOneTimeToken(window.location.origin + "/account/accept-invitation?invitation_token=" + encodeURIComponent(payload.token as string));
        setTokenMessage(payload.disclosure ?? "The replacement link is shown once. The previous token is invalid.");
        setNotice("Invitation link replaced. Send the new link and discard any previous link.");
      } else {
        setNotice("Invitation revoked.");
        setRevokeReasons(current => ({ ...current, [invitation.invitation_id]: "" }));
      }
      await load(cursor);
    } catch (reasonValue) {
      setError(reasonValue instanceof Error ? reasonValue.message : "Invitation action failed.");
    } finally {
      mutationInFlight.current = false;
      setActionId("");
    }
  }

  async function copyToken() {
    if (!oneTimeToken) return;
    try {
      await navigator.clipboard.writeText(oneTimeToken);
      setNotice("Invitation link copied. Send it only to the email address entered for this invitation.");
    } catch {
      setError("Clipboard access was denied. Select and copy the token manually before dismissing this panel.");
    }
  }

  if (!isPlatformAdmin) return <section className="reviewer-admin panel"><AlertCircle size={22}/><h2>Administrator access required</h2><p>This page requires the platform_admin role.</p></section>;

  return <section className="reviewer-admin invitation-admin" aria-busy={busy || creating || Boolean(actionId)}>
    <div className="reviewer-admin-heading">
      <div><span className="section-eyebrow">ACCESS GOVERNANCE</span><h1>Invitation management</h1><p>Issue time-limited reviewer invitations and manage their status.</p></div>
      <button type="button" onClick={() => void load(cursor)} disabled={busy}><RefreshCw size={15}/> Refresh</button>
    </div>
    <div className="reviewer-admin-notice"><ShieldCheck size={17}/><span>Invitations grant artifact reviewer or approver access only. Platform administrator access is never granted through this workflow.</span></div>
    {error && <div className="reviewer-admin-error" role="alert">{error}</div>}
    {notice && <div className="reviewer-admin-success" role="status">{notice}</div>}
    {oneTimeToken && <section className="invitation-token-panel" aria-live="polite">
      <div><strong>One-time invitation link</strong><p>{tokenMessage}</p></div>
      <textarea readOnly rows={3} value={oneTimeToken} aria-label="One-time invitation link"/>
      <div className="invitation-token-actions"><button type="button" onClick={() => void copyToken()}><Clipboard size={14}/> Copy invitation link</button><button type="button" className="invitation-dismiss" onClick={() => setOneTimeToken("")}>Dismiss token</button></div>
      <p className="invitation-warning">The link includes a single-use invitation token. Send it only to the invited email address. Once dismissed, generate a replacement if delivery fails.</p>
    </section>}
    <form className="invitation-create-form" onSubmit={event => void createInvitation(event)} aria-busy={creating}>
      <div className="invitation-form-heading"><div><h2>Create invitation</h2><p>Create a secure link and send it to the invited person through your approved email channel.</p></div><Send size={18}/></div>
      <label>Email address<input type="email" required minLength={5} maxLength={320} disabled={creating || busy || Boolean(actionId)} value={email} onChange={event => setEmail(event.target.value)} placeholder="reviewer@example.org"/></label>
      <fieldset disabled={creating || busy || Boolean(actionId)}><legend>Assigned roles</legend>
        <label><input type="checkbox" checked={roles.includes("artifact_reviewer")} onChange={event => setRoles(current => event.target.checked ? [...current.filter(role => role !== "artifact_reviewer"), "artifact_reviewer"] : current.filter(role => role !== "artifact_reviewer"))}/> Artifact reviewer</label>
        <label><input type="checkbox" checked={roles.includes("artifact_approver")} onChange={event => setRoles(current => event.target.checked ? [...current.filter(role => role !== "artifact_approver"), "artifact_approver"] : current.filter(role => role !== "artifact_approver"))}/> Artifact approver</label>
      </fieldset>
      <label>Invitation validity<select disabled={creating || busy || Boolean(actionId)} value={expiry} onChange={event => setExpiry(Number(event.target.value))}><option value={24}>24 hours</option><option value={48}>48 hours</option><option value={72}>72 hours</option><option value={120}>5 days</option><option value={168}>7 days</option></select></label>
      <button type="submit" disabled={creating || busy || Boolean(actionId) || !email.trim() || roles.length === 0}>{creating ? "Creating…" : "Create invitation"}</button>
    </form>
    <div className="invitation-list-heading"><div><h2>Issued invitations</h2><p>Newest invitations appear first. Expired invitations are updated by the API when the list loads.</p></div><span>{page.invitations.length} records</span></div>
    {busy && <p role="status" aria-live="polite">Loading invitations…</p>}
    {!busy && page.invitations.length === 0 && <div className="invitation-empty">No invitations on this page.</div>}
    <div className="invitation-list" aria-busy={busy}>
      {page.invitations.map(invitation => <article className="invitation-card" key={invitation.invitation_id}>
        <div className="invitation-card-top"><div><strong>{invitation.email}</strong><span>{invitation.invitation_id}</span></div><span className={"invitation-status invitation-status--" + invitation.status}>{invitation.status.replaceAll("_", " ")}</span></div>
        <div className="invitation-metadata"><span>Roles: {invitation.assigned_roles.join(", ")}</span><span>Created: {new Date(invitation.created_at).toLocaleString()}</span><span>Expires: {new Date(invitation.expires_at).toLocaleString()}</span><span>Last sent: {invitation.last_sent_at ? new Date(invitation.last_sent_at).toLocaleString() : "Not resent"}</span><span>Resends: {invitation.resend_count}</span></div>
        {invitation.status === "accepted" && <p className="invitation-detail">Accepted {invitation.accepted_at ? "on " + new Date(invitation.accepted_at).toLocaleString() : ""} by {invitation.accepted_by ?? "account holder"}.</p>}
        {invitation.status === "revoked" && <p className="invitation-detail">Revocation reason: {invitation.revoke_reason ?? "Not recorded"}</p>}
        {(invitation.status === "pending" || invitation.status === "expired") ? (
          <div className="invitation-actions">
            <label>
              Replacement validity
              <select
                disabled={busy || Boolean(actionId)}
                value={resendExpiry[invitation.invitation_id] ?? 72}
                onChange={event => setResendExpiry(current => ({
                  ...current,
                  [invitation.invitation_id]: Number(event.target.value),
                }))}
              >
                <option value={24}>24 hours</option>
                <option value={48}>48 hours</option>
                <option value={72}>72 hours</option>
                <option value={120}>5 days</option>
                <option value={168}>7 days</option>
              </select>
            </label>
            <button
              type="button"
              disabled={busy || Boolean(actionId) || invitation.resend_count >= 5}
              onClick={() => void invitationAction(invitation, "resend")}
            >
              {actionId === invitation.invitation_id
                ? "Working…"
                : invitation.status === "expired"
                  ? "Reissue invitation"
                  : "Replace token"}
            </button>
            {invitation.status === "pending" && (
              <label className="invitation-revoke-reason">
                Revocation reason
                <input
                  disabled={busy || Boolean(actionId)}
                  minLength={10}
                  maxLength={2000}
                  value={revokeReasons[invitation.invitation_id] ?? ""}
                  onChange={event => setRevokeReasons(current => ({
                    ...current,
                    [invitation.invitation_id]: event.target.value,
                  }))}
                  placeholder="Explain why this invitation is revoked"
                />
              </label>
            )}
            {invitation.status === "pending" && (
              <button
                type="button"
                className="invitation-revoke-button"
                disabled={
                  busy
                  || Boolean(actionId)
                  || (revokeReasons[invitation.invitation_id] ?? "").trim().length < 10
                }
                onClick={() => void invitationAction(invitation, "revoke")}
              >
                Revoke invitation
              </button>
            )}
          </div>
        ) : null}
      </article>)}
    </div>
    <nav className="reviewer-pagination" aria-label="Invitation pages">
      <span>{cursorStack.length + 1} · {page.invitations.length} invitations</span>
      <div><button type="button" disabled={busy || cursorStack.length === 0} onClick={() => { const previous = cursorStack[cursorStack.length - 1] ?? null; setCursorStack(current => current.slice(0, -1)); setCursor(previous); }}>Previous</button><button type="button" disabled={busy || !page.has_more || !page.next_before_created_at} onClick={() => { if (page.next_before_created_at) { const nextCursor = cursor; setCursorStack(current => nextCursor ? [...current, nextCursor] : current); setCursor(page.next_before_created_at); } }}>Next</button></div>
    </nav>
  </section>;
}
