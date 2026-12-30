import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { AlertCircle, CheckCircle2, Copy, RefreshCw, ShieldCheck } from "lucide-react";
import { useAuth } from "./auth/AuthContext";

const UUID_PATTERN = "[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";
type Recovery = { recovery_id: string; auth_subject: string; normalized_email: string; status: string; requested_at: string; expires_at: string; verified_at?: string | null; completed_at?: string | null; version: number; review_reason?: string | null };
type Succession = { succession_id: string; outgoing_subject: string; incoming_subject: string; requested_by: string; reason: string; status: string; requested_at: string; expires_at: string; first_approver?: string | null; first_approved_at?: string | null; second_approver?: string | null; second_approved_at?: string | null; completed_at?: string | null; version: number };

async function readPayload(response: Response) {
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.detail ?? payload.message ?? "The administrator governance request failed.");
  return payload;
}
function dateLabel(value?: string | null) { return value ? new Date(value).toLocaleString() : "Not recorded"; }

function validateRequests<T>(
  value: unknown,
  idField: string,
  label: string,
): T[] {
  if (!Array.isArray(value)) throw new Error(`${label} response did not contain a request list.`);
  const ids = new Set<string>();
  return value.map((entry, index) => {
    if (typeof entry !== "object" || entry === null || Array.isArray(entry)) {
      throw new Error(`${label} record ${index + 1} is invalid.`);
    }
    const row = entry as Record<string, unknown>;
    const id = row[idField];
    if (typeof id !== "string" || !id.trim() || ids.has(id)) {
      throw new Error(`${label} record ${index + 1} has a missing or duplicate identifier.`);
    }
    if (
      typeof row.status !== "string" || !row.status.trim() ||
      typeof row.requested_at !== "string" || Number.isNaN(Date.parse(row.requested_at)) ||
      typeof row.expires_at !== "string" || Number.isNaN(Date.parse(row.expires_at)) ||
      !Number.isInteger(row.version) || (row.version as number) < 1
    ) throw new Error(`${label} record ${index + 1} has invalid status, dates or version metadata.`);
    ids.add(id);
    return row as unknown as T;
  });
}

export default function AdminGovernance({ recoveryOnly = false }: { recoveryOnly?: boolean }) {
  const { session, isPlatformAdmin } = useAuth();
  const [recoveryRows, setRecoveryRows] = useState<Recovery[]>([]);
  const [successionRows, setSuccessionRows] = useState<Succession[]>([]);
  const [busy, setBusy] = useState(false);
  const [working, setWorking] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [recoveryUser, setRecoveryUser] = useState("");
  const [recoveryReason, setRecoveryReason] = useState("");
  const [issuedToken, setIssuedToken] = useState("");
  const [issuedEmail, setIssuedEmail] = useState("");
  const [outgoing, setOutgoing] = useState("");
  const [incoming, setIncoming] = useState("");
  const [successionReason, setSuccessionReason] = useState("");
  const [expiryHours, setExpiryHours] = useState("72");
  const [decisionReasons, setDecisionReasons] = useState<Record<string, string>>({});
  const [proofToken, setProofToken] = useState("");
  const [proofEmail, setProofEmail] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [proofVerified, setProofVerified] = useState(false);
  const loadRequestId = useRef(0);
  const mutationInFlight = useRef(false);

  const authHeaders = useCallback(() => {
    if (!session?.access_token) throw new Error("Sign in with a platform administrator account to manage requests.");
    return { Authorization: "Bearer " + session.access_token, "Content-Type": "application/json" };
  }, [session?.access_token]);

  const load = useCallback(async () => {
    if (!session?.access_token || !isPlatformAdmin) return;
    const requestId = ++loadRequestId.current;
    setBusy(true); setError("");
    try {
      const headers = authHeaders();
      const [recoveryResponse, successionResponse] = await Promise.all([
        fetch(API_BASE + "/api/v1/admin/recovery-requests?limit=100", { headers }),
        fetch(API_BASE + "/api/v1/admin/succession-requests?limit=100", { headers }),
      ]);
      const [recoveryPayload, successionPayload] = await Promise.all([readPayload(recoveryResponse), readPayload(successionResponse)]);
      const nextRecovery = validateRequests<Recovery>(recoveryPayload.requests, "recovery_id", "Recovery");
      const nextSuccession = validateRequests<Succession>(successionPayload.requests, "succession_id", "Succession");
      if (requestId === loadRequestId.current) {
        setRecoveryRows(nextRecovery);
        setSuccessionRows(nextSuccession);
      }
    } catch (reason) { if (requestId === loadRequestId.current) setError(reason instanceof Error ? reason.message : "Unable to load governance requests."); }
    finally { if (requestId === loadRequestId.current) setBusy(false); }
  }, [authHeaders, session?.access_token, isPlatformAdmin]);

  useEffect(() => {
    if (!session?.access_token || !isPlatformAdmin) {
      loadRequestId.current += 1;
      setRecoveryRows([]);
      setSuccessionRows([]);
      setIssuedToken("");
      setIssuedEmail("");
      setBusy(false);
      setWorking("");
      return;
    }
    void load();
    return () => {
      // Invalidate any response started under the previous administrator
      // session before a new identity or privilege level is rendered.
      loadRequestId.current += 1;
    };
  }, [load, session?.access_token, isPlatformAdmin]);

  async function issueRecovery(event: FormEvent) {
    event.preventDefault();
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking("recovery-create"); setError(""); setNotice(""); setIssuedToken("");
    try {
      const payload = await readPayload(await fetch(API_BASE + "/api/v1/admin/recovery-requests", {
        method: "POST", headers: authHeaders(),
        body: JSON.stringify({ user_id: recoveryUser.trim(), reason: recoveryReason.trim() }),
      }));
      if (!payload.recovery_token || !payload.recovery?.recovery_id) throw new Error("The API did not return the expected one-time recovery disclosure.");
      setIssuedToken(payload.recovery_token); setIssuedEmail(payload.recovery.normalized_email ?? "the registered email address");
      setRecoveryUser(""); setRecoveryReason("");
      setNotice("Recovery request created. The token is displayed once. Deliver it only to the previously confirmed email through a verified channel.");
      await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Unable to create recovery request."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  async function createSuccession(event: React.FormEvent) {
    event.preventDefault();
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking("succession-create"); setError(""); setNotice("");
    try {
      const payload = await readPayload(await fetch(API_BASE + "/api/v1/admin/succession-requests", {
        method: "POST", headers: authHeaders(),
        body: JSON.stringify({ outgoing_user_id: outgoing.trim(), incoming_user_id: incoming.trim(), reason: successionReason.trim(), expires_in_hours: Number(expiryHours) }),
      }));
      if (!payload.succession?.succession_id) throw new Error("The API did not return a succession request.");
      setNotice("Succession proposal created. Two distinct eligible platform administrators must approve it.");
      setOutgoing(""); setIncoming(""); setSuccessionReason("");
      await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Unable to create succession proposal."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  async function successionAction(row: Succession, action: "approve" | "complete" | "reject" | "cancel" | "expire") {
    const reason = (decisionReasons[row.succession_id] ?? "").trim();
    if (["reject", "cancel", "expire"].includes(action) && reason.length < 10) { setError("Enter a reason of at least 10 characters for this decision."); return; }
    const labels: Record<string, string> = { approve: "record an independent approval", complete: "transfer platform administrator authority", reject: "reject this proposal", cancel: "cancel this proposal", expire: "mark this proposal expired" };
    if (!window.confirm("Confirm action: " + labels[action] + "?")) return;
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking(row.succession_id); setError(""); setNotice("");
    try {
      const body = action === "approve" || action === "complete"
        ? { expected_version: row.version }
        : { expected_version: row.version, reason };
      const payload = await readPayload(await fetch(API_BASE + "/api/v1/admin/succession-requests/" + encodeURIComponent(row.succession_id) + "/" + action, {
        method: "POST", headers: authHeaders(), body: JSON.stringify(body),
      }));
      setNotice(payload.message ?? "Succession request updated.");
      setDecisionReasons(current => ({ ...current, [row.succession_id]: "" }));
      await load();
    } catch (reasonValue) { setError(reasonValue instanceof Error ? reasonValue.message : "Succession action failed."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  async function revokeRecovery(row: Recovery) {
    const reason = (decisionReasons[row.recovery_id] ?? "").trim();
    if (reason.length < 10) { setError("Enter a reason of at least 10 characters to revoke recovery."); return; }
    if (!window.confirm("Revoke this outstanding recovery request?")) return;
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking(row.recovery_id); setError(""); setNotice("");
    try {
      await readPayload(await fetch(API_BASE + "/api/v1/admin/recovery-requests/" + encodeURIComponent(row.recovery_id) + "/revoke", {
        method: "POST", headers: authHeaders(), body: JSON.stringify({ expected_version: row.version, reason }),
      }));
      setNotice("Recovery request revoked."); setDecisionReasons(current => ({ ...current, [row.recovery_id]: "" }));
      await load();
    } catch (reasonValue) { setError(reasonValue instanceof Error ? reasonValue.message : "Unable to revoke recovery request."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  async function verifyRecovery(event: React.FormEvent) {
    event.preventDefault();
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking("proof-verify"); setError(""); setNotice(""); setProofVerified(false);
    try {
      const payload = await readPayload(await fetch(API_BASE + "/api/v1/admin/recovery-requests/verify", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ recovery_token: proofToken.trim(), email: proofEmail.trim() }),
      }));
      setProofVerified(payload.recovery?.status === "verified");
      setNotice(payload.message ?? "Recovery proof verified. Set a new password below.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Recovery verification failed."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  async function completeRecovery(event: React.FormEvent) {
    event.preventDefault();
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking("proof-complete"); setError(""); setNotice("");
    try {
      const payload = await readPayload(await fetch(API_BASE + "/api/v1/admin/recovery-requests/complete", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ recovery_token: proofToken.trim(), email: proofEmail.trim(), new_password: newPassword }),
      }));
      setNotice(payload.message ?? "Password updated. Sign in again.");
      setProofToken(""); setProofEmail(""); setNewPassword(""); setProofVerified(false);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Password recovery failed."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  return <section className="admin-governance" aria-busy={busy || !!working}>
    {!recoveryOnly && <>
    <header className="reviewer-admin-heading"><div><span className="section-eyebrow">IDENTITY GOVERNANCE</span><h1>Recovery & administrator succession</h1><p>Manage verified account recovery and two-person platform administrator transfers.</p></div>{isPlatformAdmin && <button type="button" onClick={() => void load()} disabled={busy}><RefreshCw size={15}/> Refresh</button>}</header>
    <div className="reviewer-admin-notice"><ShieldCheck size={17}/><span>Every privileged action requires a current platform administrator session with verified MFA. Recovery tokens are single-use and never appear in request history.</span></div>
    </>}
    {error && <div className="reviewer-admin-error" role="alert" aria-live="assertive"><AlertCircle size={16}/>{error}</div>}
    {notice && <div className="reviewer-admin-success" role="status" aria-live="polite"><CheckCircle2 size={16}/>{notice}</div>}

    {!recoveryOnly && <>
    {isPlatformAdmin ? <>
      <div className="admin-governance-grid">
        <form className="admin-governance-card" onSubmit={issueRecovery}>
          <h2>Initiate account recovery</h2><p>Enter the administrator account UUID and a reason. The target must have a confirmed email and an active account.</p>
          <label>Administrator account UUID<input required pattern={UUID_PATTERN} title="Enter a valid UUID in 8-4-4-4-12 format." autoComplete="off" spellCheck={false} value={recoveryUser} onChange={e => setRecoveryUser(e.target.value.trim())} placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"/></label>
          <label>Reason<textarea required minLength={10} maxLength={2000} rows={3} value={recoveryReason} onChange={e => setRecoveryReason(e.target.value)} placeholder="Explain why recovery is required"/></label>
          <button type="submit" disabled={!!working || !new RegExp(`^${UUID_PATTERN}import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { AlertCircle, CheckCircle2, Copy, RefreshCw, ShieldCheck } from "lucide-react";
import { useAuth } from "./auth/AuthContext";

const UUID_PATTERN = "[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";
type Recovery = { recovery_id: string; auth_subject: string; normalized_email: string; status: string; requested_at: string; expires_at: string; verified_at?: string | null; completed_at?: string | null; version: number; review_reason?: string | null };
type Succession = { succession_id: string; outgoing_subject: string; incoming_subject: string; requested_by: string; reason: string; status: string; requested_at: string; expires_at: string; first_approver?: string | null; first_approved_at?: string | null; second_approver?: string | null; second_approved_at?: string | null; completed_at?: string | null; version: number };

async function readPayload(response: Response) {
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.detail ?? payload.message ?? "The administrator governance request failed.");
  return payload;
}
function dateLabel(value?: string | null) { return value ? new Date(value).toLocaleString() : "Not recorded"; }

function validateRequests<T>(
  value: unknown,
  idField: string,
  label: string,
): T[] {
  if (!Array.isArray(value)) throw new Error(`${label} response did not contain a request list.`);
  const ids = new Set<string>();
  return value.map((entry, index) => {
    if (typeof entry !== "object" || entry === null || Array.isArray(entry)) {
      throw new Error(`${label} record ${index + 1} is invalid.`);
    }
    const row = entry as Record<string, unknown>;
    const id = row[idField];
    if (typeof id !== "string" || !id.trim() || ids.has(id)) {
      throw new Error(`${label} record ${index + 1} has a missing or duplicate identifier.`);
    }
    if (
      typeof row.status !== "string" || !row.status.trim() ||
      typeof row.requested_at !== "string" || Number.isNaN(Date.parse(row.requested_at)) ||
      typeof row.expires_at !== "string" || Number.isNaN(Date.parse(row.expires_at)) ||
      !Number.isInteger(row.version) || (row.version as number) < 1
    ) throw new Error(`${label} record ${index + 1} has invalid status, dates or version metadata.`);
    ids.add(id);
    return row as unknown as T;
  });
}

export default function AdminGovernance({ recoveryOnly = false }: { recoveryOnly?: boolean }) {
  const { session, isPlatformAdmin } = useAuth();
  const [recoveryRows, setRecoveryRows] = useState<Recovery[]>([]);
  const [successionRows, setSuccessionRows] = useState<Succession[]>([]);
  const [busy, setBusy] = useState(false);
  const [working, setWorking] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [recoveryUser, setRecoveryUser] = useState("");
  const [recoveryReason, setRecoveryReason] = useState("");
  const [issuedToken, setIssuedToken] = useState("");
  const [issuedEmail, setIssuedEmail] = useState("");
  const [outgoing, setOutgoing] = useState("");
  const [incoming, setIncoming] = useState("");
  const [successionReason, setSuccessionReason] = useState("");
  const [expiryHours, setExpiryHours] = useState("72");
  const [decisionReasons, setDecisionReasons] = useState<Record<string, string>>({});
  const [proofToken, setProofToken] = useState("");
  const [proofEmail, setProofEmail] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [proofVerified, setProofVerified] = useState(false);
  const loadRequestId = useRef(0);
  const mutationInFlight = useRef(false);

  const authHeaders = useCallback(() => {
    if (!session?.access_token) throw new Error("Sign in with a platform administrator account to manage requests.");
    return { Authorization: "Bearer " + session.access_token, "Content-Type": "application/json" };
  }, [session?.access_token]);

  const load = useCallback(async () => {
    if (!session?.access_token || !isPlatformAdmin) return;
    const requestId = ++loadRequestId.current;
    setBusy(true); setError("");
    try {
      const headers = authHeaders();
      const [recoveryResponse, successionResponse] = await Promise.all([
        fetch(API_BASE + "/api/v1/admin/recovery-requests?limit=100", { headers }),
        fetch(API_BASE + "/api/v1/admin/succession-requests?limit=100", { headers }),
      ]);
      const [recoveryPayload, successionPayload] = await Promise.all([readPayload(recoveryResponse), readPayload(successionResponse)]);
      const nextRecovery = validateRequests<Recovery>(recoveryPayload.requests, "recovery_id", "Recovery");
      const nextSuccession = validateRequests<Succession>(successionPayload.requests, "succession_id", "Succession");
      if (requestId === loadRequestId.current) {
        setRecoveryRows(nextRecovery);
        setSuccessionRows(nextSuccession);
      }
    } catch (reason) { if (requestId === loadRequestId.current) setError(reason instanceof Error ? reason.message : "Unable to load governance requests."); }
    finally { if (requestId === loadRequestId.current) setBusy(false); }
  }, [authHeaders, session?.access_token, isPlatformAdmin]);

  useEffect(() => {
    if (!session?.access_token || !isPlatformAdmin) {
      loadRequestId.current += 1;
      setRecoveryRows([]);
      setSuccessionRows([]);
      setIssuedToken("");
      setIssuedEmail("");
      setBusy(false);
      setWorking("");
      return;
    }
    void load();
    return () => {
      // Invalidate any response started under the previous administrator
      // session before a new identity or privilege level is rendered.
      loadRequestId.current += 1;
    };
  }, [load, session?.access_token, isPlatformAdmin]);

  async function issueRecovery(event: FormEvent) {
    event.preventDefault();
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking("recovery-create"); setError(""); setNotice(""); setIssuedToken("");
    try {
      const payload = await readPayload(await fetch(API_BASE + "/api/v1/admin/recovery-requests", {
        method: "POST", headers: authHeaders(),
        body: JSON.stringify({ user_id: recoveryUser.trim(), reason: recoveryReason.trim() }),
      }));
      if (!payload.recovery_token || !payload.recovery?.recovery_id) throw new Error("The API did not return the expected one-time recovery disclosure.");
      setIssuedToken(payload.recovery_token); setIssuedEmail(payload.recovery.normalized_email ?? "the registered email address");
      setRecoveryUser(""); setRecoveryReason("");
      setNotice("Recovery request created. The token is displayed once. Deliver it only to the previously confirmed email through a verified channel.");
      await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Unable to create recovery request."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  async function createSuccession(event: React.FormEvent) {
    event.preventDefault();
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking("succession-create"); setError(""); setNotice("");
    try {
      const payload = await readPayload(await fetch(API_BASE + "/api/v1/admin/succession-requests", {
        method: "POST", headers: authHeaders(),
        body: JSON.stringify({ outgoing_user_id: outgoing.trim(), incoming_user_id: incoming.trim(), reason: successionReason.trim(), expires_in_hours: Number(expiryHours) }),
      }));
      if (!payload.succession?.succession_id) throw new Error("The API did not return a succession request.");
      setNotice("Succession proposal created. Two distinct eligible platform administrators must approve it.");
      setOutgoing(""); setIncoming(""); setSuccessionReason("");
      await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Unable to create succession proposal."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  async function successionAction(row: Succession, action: "approve" | "complete" | "reject" | "cancel" | "expire") {
    const reason = (decisionReasons[row.succession_id] ?? "").trim();
    if (["reject", "cancel", "expire"].includes(action) && reason.length < 10) { setError("Enter a reason of at least 10 characters for this decision."); return; }
    const labels: Record<string, string> = { approve: "record an independent approval", complete: "transfer platform administrator authority", reject: "reject this proposal", cancel: "cancel this proposal", expire: "mark this proposal expired" };
    if (!window.confirm("Confirm action: " + labels[action] + "?")) return;
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking(row.succession_id); setError(""); setNotice("");
    try {
      const body = action === "approve" || action === "complete"
        ? { expected_version: row.version }
        : { expected_version: row.version, reason };
      const payload = await readPayload(await fetch(API_BASE + "/api/v1/admin/succession-requests/" + encodeURIComponent(row.succession_id) + "/" + action, {
        method: "POST", headers: authHeaders(), body: JSON.stringify(body),
      }));
      setNotice(payload.message ?? "Succession request updated.");
      setDecisionReasons(current => ({ ...current, [row.succession_id]: "" }));
      await load();
    } catch (reasonValue) { setError(reasonValue instanceof Error ? reasonValue.message : "Succession action failed."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  async function revokeRecovery(row: Recovery) {
    const reason = (decisionReasons[row.recovery_id] ?? "").trim();
    if (reason.length < 10) { setError("Enter a reason of at least 10 characters to revoke recovery."); return; }
    if (!window.confirm("Revoke this outstanding recovery request?")) return;
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking(row.recovery_id); setError(""); setNotice("");
    try {
      await readPayload(await fetch(API_BASE + "/api/v1/admin/recovery-requests/" + encodeURIComponent(row.recovery_id) + "/revoke", {
        method: "POST", headers: authHeaders(), body: JSON.stringify({ expected_version: row.version, reason }),
      }));
      setNotice("Recovery request revoked."); setDecisionReasons(current => ({ ...current, [row.recovery_id]: "" }));
      await load();
    } catch (reasonValue) { setError(reasonValue instanceof Error ? reasonValue.message : "Unable to revoke recovery request."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  async function verifyRecovery(event: React.FormEvent) {
    event.preventDefault();
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking("proof-verify"); setError(""); setNotice(""); setProofVerified(false);
    try {
      const payload = await readPayload(await fetch(API_BASE + "/api/v1/admin/recovery-requests/verify", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ recovery_token: proofToken.trim(), email: proofEmail.trim() }),
      }));
      setProofVerified(payload.recovery?.status === "verified");
      setNotice(payload.message ?? "Recovery proof verified. Set a new password below.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Recovery verification failed."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  async function completeRecovery(event: React.FormEvent) {
    event.preventDefault();
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking("proof-complete"); setError(""); setNotice("");
    try {
      const payload = await readPayload(await fetch(API_BASE + "/api/v1/admin/recovery-requests/complete", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ recovery_token: proofToken.trim(), email: proofEmail.trim(), new_password: newPassword }),
      }));
      setNotice(payload.message ?? "Password updated. Sign in again.");
      setProofToken(""); setProofEmail(""); setNewPassword(""); setProofVerified(false);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Password recovery failed."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  return <section className="admin-governance" aria-busy={busy || !!working}>
    {!recoveryOnly && <>
    <header className="reviewer-admin-heading"><div><span className="section-eyebrow">IDENTITY GOVERNANCE</span><h1>Recovery & administrator succession</h1><p>Manage verified account recovery and two-person platform administrator transfers.</p></div>{isPlatformAdmin && <button type="button" onClick={() => void load()} disabled={busy}><RefreshCw size={15}/> Refresh</button>}</header>
    <div className="reviewer-admin-notice"><ShieldCheck size={17}/><span>Every privileged action requires a current platform administrator session with verified MFA. Recovery tokens are single-use and never appear in request history.</span></div>
    </>}
    {error && <div className="reviewer-admin-error" role="alert" aria-live="assertive"><AlertCircle size={16}/>{error}</div>}
    {notice && <div className="reviewer-admin-success" role="status" aria-live="polite"><CheckCircle2 size={16}/>{notice}</div>}

    {!recoveryOnly && <>
    {isPlatformAdmin ? <>
      <div className="admin-governance-grid">
        <form className="admin-governance-card" onSubmit={issueRecovery}>
          <h2>Initiate account recovery</h2><p>Enter the administrator account UUID and a reason. The target must have a confirmed email and an active account.</p>
          <label>Administrator account UUID<input required pattern={UUID_PATTERN} title="Enter a valid UUID in 8-4-4-4-12 format." autoComplete="off" spellCheck={false} value={recoveryUser} onChange={e => setRecoveryUser(e.target.value.trim())} placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"/></label>
          <label>Reason<textarea required minLength={10} maxLength={2000} rows={3} value={recoveryReason} onChange={e => setRecoveryReason(e.target.value)} placeholder="Explain why recovery is required"/></label>
          ).test(recoveryUser.trim()) || recoveryReason.trim().length < 10}>{working === "recovery-create" ? "Creating…" : "Create recovery request"}</button>
          {issuedToken && <div className="admin-token-disclosure"><strong>One-time recovery token</strong><code>{issuedToken}</code><span>Deliver to {issuedEmail}. Expires after 30 minutes. This value will not appear again after leaving or refreshing this page.</span><button type="button" onClick={() => { void navigator.clipboard.writeText(issuedToken).then(() => setNotice("Recovery token copied. Deliver only through the verified channel." )).catch(() => setError("Clipboard access was blocked. Select and copy the token manually.")); }}><Copy size={14}/> Copy token</button><button type="button" className="admin-text-button" onClick={() => setIssuedToken("")}>Dismiss token</button></div>}
        </form>
        <form className="admin-governance-card" onSubmit={createSuccession}>
          <h2>Propose administrator succession</h2><p>Both accounts must be valid and active. The incoming account needs a confirmed email.</p>
          <label>Outgoing administrator UUID<input required pattern={UUID_PATTERN} title="Enter a valid UUID in 8-4-4-4-12 format." autoComplete="off" spellCheck={false} value={outgoing} onChange={e => setOutgoing(e.target.value.trim())} placeholder="Current administrator UUID"/></label>
          <label>Incoming administrator UUID<input required pattern={UUID_PATTERN} title="Enter a valid UUID in 8-4-4-4-12 format." autoComplete="off" spellCheck={false} value={incoming} onChange={e => setIncoming(e.target.value.trim())} placeholder="Incoming administrator UUID"/></label>
          <label>Reason<textarea required minLength={10} maxLength={2000} rows={3} value={successionReason} onChange={e => setSuccessionReason(e.target.value)} placeholder="Explain the succession requirement"/></label>
          {outgoing.trim() && incoming.trim() && outgoing.trim().toLowerCase() === incoming.trim().toLowerCase() && <p className="admin-governance-field-error" role="alert">Outgoing and incoming administrator accounts must be different.</p>}
          <label>Proposal expiry<select value={expiryHours} onChange={e => setExpiryHours(e.target.value)}><option value="24">24 hours</option><option value="48">48 hours</option><option value="72">72 hours</option><option value="120">5 days</option><option value="168">7 days</option></select></label>
          <button type="submit" disabled={!!working || !new RegExp(`^${UUID_PATTERN}import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { AlertCircle, CheckCircle2, Copy, RefreshCw, ShieldCheck } from "lucide-react";
import { useAuth } from "./auth/AuthContext";

const UUID_PATTERN = "[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";
type Recovery = { recovery_id: string; auth_subject: string; normalized_email: string; status: string; requested_at: string; expires_at: string; verified_at?: string | null; completed_at?: string | null; version: number; review_reason?: string | null };
type Succession = { succession_id: string; outgoing_subject: string; incoming_subject: string; requested_by: string; reason: string; status: string; requested_at: string; expires_at: string; first_approver?: string | null; first_approved_at?: string | null; second_approver?: string | null; second_approved_at?: string | null; completed_at?: string | null; version: number };

async function readPayload(response: Response) {
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.detail ?? payload.message ?? "The administrator governance request failed.");
  return payload;
}
function dateLabel(value?: string | null) { return value ? new Date(value).toLocaleString() : "Not recorded"; }

function validateRequests<T>(
  value: unknown,
  idField: string,
  label: string,
): T[] {
  if (!Array.isArray(value)) throw new Error(`${label} response did not contain a request list.`);
  const ids = new Set<string>();
  return value.map((entry, index) => {
    if (typeof entry !== "object" || entry === null || Array.isArray(entry)) {
      throw new Error(`${label} record ${index + 1} is invalid.`);
    }
    const row = entry as Record<string, unknown>;
    const id = row[idField];
    if (typeof id !== "string" || !id.trim() || ids.has(id)) {
      throw new Error(`${label} record ${index + 1} has a missing or duplicate identifier.`);
    }
    if (
      typeof row.status !== "string" || !row.status.trim() ||
      typeof row.requested_at !== "string" || Number.isNaN(Date.parse(row.requested_at)) ||
      typeof row.expires_at !== "string" || Number.isNaN(Date.parse(row.expires_at)) ||
      !Number.isInteger(row.version) || (row.version as number) < 1
    ) throw new Error(`${label} record ${index + 1} has invalid status, dates or version metadata.`);
    ids.add(id);
    return row as unknown as T;
  });
}

export default function AdminGovernance({ recoveryOnly = false }: { recoveryOnly?: boolean }) {
  const { session, isPlatformAdmin } = useAuth();
  const [recoveryRows, setRecoveryRows] = useState<Recovery[]>([]);
  const [successionRows, setSuccessionRows] = useState<Succession[]>([]);
  const [busy, setBusy] = useState(false);
  const [working, setWorking] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [recoveryUser, setRecoveryUser] = useState("");
  const [recoveryReason, setRecoveryReason] = useState("");
  const [issuedToken, setIssuedToken] = useState("");
  const [issuedEmail, setIssuedEmail] = useState("");
  const [outgoing, setOutgoing] = useState("");
  const [incoming, setIncoming] = useState("");
  const [successionReason, setSuccessionReason] = useState("");
  const [expiryHours, setExpiryHours] = useState("72");
  const [decisionReasons, setDecisionReasons] = useState<Record<string, string>>({});
  const [proofToken, setProofToken] = useState("");
  const [proofEmail, setProofEmail] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [proofVerified, setProofVerified] = useState(false);
  const loadRequestId = useRef(0);
  const mutationInFlight = useRef(false);

  const authHeaders = useCallback(() => {
    if (!session?.access_token) throw new Error("Sign in with a platform administrator account to manage requests.");
    return { Authorization: "Bearer " + session.access_token, "Content-Type": "application/json" };
  }, [session?.access_token]);

  const load = useCallback(async () => {
    if (!session?.access_token || !isPlatformAdmin) return;
    const requestId = ++loadRequestId.current;
    setBusy(true); setError("");
    try {
      const headers = authHeaders();
      const [recoveryResponse, successionResponse] = await Promise.all([
        fetch(API_BASE + "/api/v1/admin/recovery-requests?limit=100", { headers }),
        fetch(API_BASE + "/api/v1/admin/succession-requests?limit=100", { headers }),
      ]);
      const [recoveryPayload, successionPayload] = await Promise.all([readPayload(recoveryResponse), readPayload(successionResponse)]);
      const nextRecovery = validateRequests<Recovery>(recoveryPayload.requests, "recovery_id", "Recovery");
      const nextSuccession = validateRequests<Succession>(successionPayload.requests, "succession_id", "Succession");
      if (requestId === loadRequestId.current) {
        setRecoveryRows(nextRecovery);
        setSuccessionRows(nextSuccession);
      }
    } catch (reason) { if (requestId === loadRequestId.current) setError(reason instanceof Error ? reason.message : "Unable to load governance requests."); }
    finally { if (requestId === loadRequestId.current) setBusy(false); }
  }, [authHeaders, session?.access_token, isPlatformAdmin]);

  useEffect(() => {
    if (!session?.access_token || !isPlatformAdmin) {
      loadRequestId.current += 1;
      setRecoveryRows([]);
      setSuccessionRows([]);
      setIssuedToken("");
      setIssuedEmail("");
      setBusy(false);
      setWorking("");
      return;
    }
    void load();
    return () => {
      // Invalidate any response started under the previous administrator
      // session before a new identity or privilege level is rendered.
      loadRequestId.current += 1;
    };
  }, [load, session?.access_token, isPlatformAdmin]);

  async function issueRecovery(event: FormEvent) {
    event.preventDefault();
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking("recovery-create"); setError(""); setNotice(""); setIssuedToken("");
    try {
      const payload = await readPayload(await fetch(API_BASE + "/api/v1/admin/recovery-requests", {
        method: "POST", headers: authHeaders(),
        body: JSON.stringify({ user_id: recoveryUser.trim(), reason: recoveryReason.trim() }),
      }));
      if (!payload.recovery_token || !payload.recovery?.recovery_id) throw new Error("The API did not return the expected one-time recovery disclosure.");
      setIssuedToken(payload.recovery_token); setIssuedEmail(payload.recovery.normalized_email ?? "the registered email address");
      setRecoveryUser(""); setRecoveryReason("");
      setNotice("Recovery request created. The token is displayed once. Deliver it only to the previously confirmed email through a verified channel.");
      await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Unable to create recovery request."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  async function createSuccession(event: React.FormEvent) {
    event.preventDefault();
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking("succession-create"); setError(""); setNotice("");
    try {
      const payload = await readPayload(await fetch(API_BASE + "/api/v1/admin/succession-requests", {
        method: "POST", headers: authHeaders(),
        body: JSON.stringify({ outgoing_user_id: outgoing.trim(), incoming_user_id: incoming.trim(), reason: successionReason.trim(), expires_in_hours: Number(expiryHours) }),
      }));
      if (!payload.succession?.succession_id) throw new Error("The API did not return a succession request.");
      setNotice("Succession proposal created. Two distinct eligible platform administrators must approve it.");
      setOutgoing(""); setIncoming(""); setSuccessionReason("");
      await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Unable to create succession proposal."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  async function successionAction(row: Succession, action: "approve" | "complete" | "reject" | "cancel" | "expire") {
    const reason = (decisionReasons[row.succession_id] ?? "").trim();
    if (["reject", "cancel", "expire"].includes(action) && reason.length < 10) { setError("Enter a reason of at least 10 characters for this decision."); return; }
    const labels: Record<string, string> = { approve: "record an independent approval", complete: "transfer platform administrator authority", reject: "reject this proposal", cancel: "cancel this proposal", expire: "mark this proposal expired" };
    if (!window.confirm("Confirm action: " + labels[action] + "?")) return;
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking(row.succession_id); setError(""); setNotice("");
    try {
      const body = action === "approve" || action === "complete"
        ? { expected_version: row.version }
        : { expected_version: row.version, reason };
      const payload = await readPayload(await fetch(API_BASE + "/api/v1/admin/succession-requests/" + encodeURIComponent(row.succession_id) + "/" + action, {
        method: "POST", headers: authHeaders(), body: JSON.stringify(body),
      }));
      setNotice(payload.message ?? "Succession request updated.");
      setDecisionReasons(current => ({ ...current, [row.succession_id]: "" }));
      await load();
    } catch (reasonValue) { setError(reasonValue instanceof Error ? reasonValue.message : "Succession action failed."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  async function revokeRecovery(row: Recovery) {
    const reason = (decisionReasons[row.recovery_id] ?? "").trim();
    if (reason.length < 10) { setError("Enter a reason of at least 10 characters to revoke recovery."); return; }
    if (!window.confirm("Revoke this outstanding recovery request?")) return;
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking(row.recovery_id); setError(""); setNotice("");
    try {
      await readPayload(await fetch(API_BASE + "/api/v1/admin/recovery-requests/" + encodeURIComponent(row.recovery_id) + "/revoke", {
        method: "POST", headers: authHeaders(), body: JSON.stringify({ expected_version: row.version, reason }),
      }));
      setNotice("Recovery request revoked."); setDecisionReasons(current => ({ ...current, [row.recovery_id]: "" }));
      await load();
    } catch (reasonValue) { setError(reasonValue instanceof Error ? reasonValue.message : "Unable to revoke recovery request."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  async function verifyRecovery(event: React.FormEvent) {
    event.preventDefault();
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking("proof-verify"); setError(""); setNotice(""); setProofVerified(false);
    try {
      const payload = await readPayload(await fetch(API_BASE + "/api/v1/admin/recovery-requests/verify", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ recovery_token: proofToken.trim(), email: proofEmail.trim() }),
      }));
      setProofVerified(payload.recovery?.status === "verified");
      setNotice(payload.message ?? "Recovery proof verified. Set a new password below.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Recovery verification failed."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  async function completeRecovery(event: React.FormEvent) {
    event.preventDefault();
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking("proof-complete"); setError(""); setNotice("");
    try {
      const payload = await readPayload(await fetch(API_BASE + "/api/v1/admin/recovery-requests/complete", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ recovery_token: proofToken.trim(), email: proofEmail.trim(), new_password: newPassword }),
      }));
      setNotice(payload.message ?? "Password updated. Sign in again.");
      setProofToken(""); setProofEmail(""); setNewPassword(""); setProofVerified(false);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Password recovery failed."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  return <section className="admin-governance" aria-busy={busy || !!working}>
    {!recoveryOnly && <>
    <header className="reviewer-admin-heading"><div><span className="section-eyebrow">IDENTITY GOVERNANCE</span><h1>Recovery & administrator succession</h1><p>Manage verified account recovery and two-person platform administrator transfers.</p></div>{isPlatformAdmin && <button type="button" onClick={() => void load()} disabled={busy}><RefreshCw size={15}/> Refresh</button>}</header>
    <div className="reviewer-admin-notice"><ShieldCheck size={17}/><span>Every privileged action requires a current platform administrator session with verified MFA. Recovery tokens are single-use and never appear in request history.</span></div>
    </>}
    {error && <div className="reviewer-admin-error" role="alert" aria-live="assertive"><AlertCircle size={16}/>{error}</div>}
    {notice && <div className="reviewer-admin-success" role="status" aria-live="polite"><CheckCircle2 size={16}/>{notice}</div>}

    {!recoveryOnly && <>
    {isPlatformAdmin ? <>
      <div className="admin-governance-grid">
        <form className="admin-governance-card" onSubmit={issueRecovery}>
          <h2>Initiate account recovery</h2><p>Enter the administrator account UUID and a reason. The target must have a confirmed email and an active account.</p>
          <label>Administrator account UUID<input required pattern={UUID_PATTERN} title="Enter a valid UUID in 8-4-4-4-12 format." autoComplete="off" spellCheck={false} value={recoveryUser} onChange={e => setRecoveryUser(e.target.value.trim())} placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"/></label>
          <label>Reason<textarea required minLength={10} maxLength={2000} rows={3} value={recoveryReason} onChange={e => setRecoveryReason(e.target.value)} placeholder="Explain why recovery is required"/></label>
          <button type="submit" disabled={!!working || !new RegExp(`^${UUID_PATTERN}import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { AlertCircle, CheckCircle2, Copy, RefreshCw, ShieldCheck } from "lucide-react";
import { useAuth } from "./auth/AuthContext";

const UUID_PATTERN = "[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";
type Recovery = { recovery_id: string; auth_subject: string; normalized_email: string; status: string; requested_at: string; expires_at: string; verified_at?: string | null; completed_at?: string | null; version: number; review_reason?: string | null };
type Succession = { succession_id: string; outgoing_subject: string; incoming_subject: string; requested_by: string; reason: string; status: string; requested_at: string; expires_at: string; first_approver?: string | null; first_approved_at?: string | null; second_approver?: string | null; second_approved_at?: string | null; completed_at?: string | null; version: number };

async function readPayload(response: Response) {
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.detail ?? payload.message ?? "The administrator governance request failed.");
  return payload;
}
function dateLabel(value?: string | null) { return value ? new Date(value).toLocaleString() : "Not recorded"; }

function validateRequests<T>(
  value: unknown,
  idField: string,
  label: string,
): T[] {
  if (!Array.isArray(value)) throw new Error(`${label} response did not contain a request list.`);
  const ids = new Set<string>();
  return value.map((entry, index) => {
    if (typeof entry !== "object" || entry === null || Array.isArray(entry)) {
      throw new Error(`${label} record ${index + 1} is invalid.`);
    }
    const row = entry as Record<string, unknown>;
    const id = row[idField];
    if (typeof id !== "string" || !id.trim() || ids.has(id)) {
      throw new Error(`${label} record ${index + 1} has a missing or duplicate identifier.`);
    }
    if (
      typeof row.status !== "string" || !row.status.trim() ||
      typeof row.requested_at !== "string" || Number.isNaN(Date.parse(row.requested_at)) ||
      typeof row.expires_at !== "string" || Number.isNaN(Date.parse(row.expires_at)) ||
      !Number.isInteger(row.version) || (row.version as number) < 1
    ) throw new Error(`${label} record ${index + 1} has invalid status, dates or version metadata.`);
    ids.add(id);
    return row as unknown as T;
  });
}

export default function AdminGovernance({ recoveryOnly = false }: { recoveryOnly?: boolean }) {
  const { session, isPlatformAdmin } = useAuth();
  const [recoveryRows, setRecoveryRows] = useState<Recovery[]>([]);
  const [successionRows, setSuccessionRows] = useState<Succession[]>([]);
  const [busy, setBusy] = useState(false);
  const [working, setWorking] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [recoveryUser, setRecoveryUser] = useState("");
  const [recoveryReason, setRecoveryReason] = useState("");
  const [issuedToken, setIssuedToken] = useState("");
  const [issuedEmail, setIssuedEmail] = useState("");
  const [outgoing, setOutgoing] = useState("");
  const [incoming, setIncoming] = useState("");
  const [successionReason, setSuccessionReason] = useState("");
  const [expiryHours, setExpiryHours] = useState("72");
  const [decisionReasons, setDecisionReasons] = useState<Record<string, string>>({});
  const [proofToken, setProofToken] = useState("");
  const [proofEmail, setProofEmail] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [proofVerified, setProofVerified] = useState(false);
  const loadRequestId = useRef(0);
  const mutationInFlight = useRef(false);

  const authHeaders = useCallback(() => {
    if (!session?.access_token) throw new Error("Sign in with a platform administrator account to manage requests.");
    return { Authorization: "Bearer " + session.access_token, "Content-Type": "application/json" };
  }, [session?.access_token]);

  const load = useCallback(async () => {
    if (!session?.access_token || !isPlatformAdmin) return;
    const requestId = ++loadRequestId.current;
    setBusy(true); setError("");
    try {
      const headers = authHeaders();
      const [recoveryResponse, successionResponse] = await Promise.all([
        fetch(API_BASE + "/api/v1/admin/recovery-requests?limit=100", { headers }),
        fetch(API_BASE + "/api/v1/admin/succession-requests?limit=100", { headers }),
      ]);
      const [recoveryPayload, successionPayload] = await Promise.all([readPayload(recoveryResponse), readPayload(successionResponse)]);
      const nextRecovery = validateRequests<Recovery>(recoveryPayload.requests, "recovery_id", "Recovery");
      const nextSuccession = validateRequests<Succession>(successionPayload.requests, "succession_id", "Succession");
      if (requestId === loadRequestId.current) {
        setRecoveryRows(nextRecovery);
        setSuccessionRows(nextSuccession);
      }
    } catch (reason) { if (requestId === loadRequestId.current) setError(reason instanceof Error ? reason.message : "Unable to load governance requests."); }
    finally { if (requestId === loadRequestId.current) setBusy(false); }
  }, [authHeaders, session?.access_token, isPlatformAdmin]);

  useEffect(() => {
    if (!session?.access_token || !isPlatformAdmin) {
      loadRequestId.current += 1;
      setRecoveryRows([]);
      setSuccessionRows([]);
      setIssuedToken("");
      setIssuedEmail("");
      setBusy(false);
      setWorking("");
      return;
    }
    void load();
    return () => {
      // Invalidate any response started under the previous administrator
      // session before a new identity or privilege level is rendered.
      loadRequestId.current += 1;
    };
  }, [load, session?.access_token, isPlatformAdmin]);

  async function issueRecovery(event: FormEvent) {
    event.preventDefault();
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking("recovery-create"); setError(""); setNotice(""); setIssuedToken("");
    try {
      const payload = await readPayload(await fetch(API_BASE + "/api/v1/admin/recovery-requests", {
        method: "POST", headers: authHeaders(),
        body: JSON.stringify({ user_id: recoveryUser.trim(), reason: recoveryReason.trim() }),
      }));
      if (!payload.recovery_token || !payload.recovery?.recovery_id) throw new Error("The API did not return the expected one-time recovery disclosure.");
      setIssuedToken(payload.recovery_token); setIssuedEmail(payload.recovery.normalized_email ?? "the registered email address");
      setRecoveryUser(""); setRecoveryReason("");
      setNotice("Recovery request created. The token is displayed once. Deliver it only to the previously confirmed email through a verified channel.");
      await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Unable to create recovery request."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  async function createSuccession(event: React.FormEvent) {
    event.preventDefault();
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking("succession-create"); setError(""); setNotice("");
    try {
      const payload = await readPayload(await fetch(API_BASE + "/api/v1/admin/succession-requests", {
        method: "POST", headers: authHeaders(),
        body: JSON.stringify({ outgoing_user_id: outgoing.trim(), incoming_user_id: incoming.trim(), reason: successionReason.trim(), expires_in_hours: Number(expiryHours) }),
      }));
      if (!payload.succession?.succession_id) throw new Error("The API did not return a succession request.");
      setNotice("Succession proposal created. Two distinct eligible platform administrators must approve it.");
      setOutgoing(""); setIncoming(""); setSuccessionReason("");
      await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Unable to create succession proposal."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  async function successionAction(row: Succession, action: "approve" | "complete" | "reject" | "cancel" | "expire") {
    const reason = (decisionReasons[row.succession_id] ?? "").trim();
    if (["reject", "cancel", "expire"].includes(action) && reason.length < 10) { setError("Enter a reason of at least 10 characters for this decision."); return; }
    const labels: Record<string, string> = { approve: "record an independent approval", complete: "transfer platform administrator authority", reject: "reject this proposal", cancel: "cancel this proposal", expire: "mark this proposal expired" };
    if (!window.confirm("Confirm action: " + labels[action] + "?")) return;
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking(row.succession_id); setError(""); setNotice("");
    try {
      const body = action === "approve" || action === "complete"
        ? { expected_version: row.version }
        : { expected_version: row.version, reason };
      const payload = await readPayload(await fetch(API_BASE + "/api/v1/admin/succession-requests/" + encodeURIComponent(row.succession_id) + "/" + action, {
        method: "POST", headers: authHeaders(), body: JSON.stringify(body),
      }));
      setNotice(payload.message ?? "Succession request updated.");
      setDecisionReasons(current => ({ ...current, [row.succession_id]: "" }));
      await load();
    } catch (reasonValue) { setError(reasonValue instanceof Error ? reasonValue.message : "Succession action failed."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  async function revokeRecovery(row: Recovery) {
    const reason = (decisionReasons[row.recovery_id] ?? "").trim();
    if (reason.length < 10) { setError("Enter a reason of at least 10 characters to revoke recovery."); return; }
    if (!window.confirm("Revoke this outstanding recovery request?")) return;
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking(row.recovery_id); setError(""); setNotice("");
    try {
      await readPayload(await fetch(API_BASE + "/api/v1/admin/recovery-requests/" + encodeURIComponent(row.recovery_id) + "/revoke", {
        method: "POST", headers: authHeaders(), body: JSON.stringify({ expected_version: row.version, reason }),
      }));
      setNotice("Recovery request revoked."); setDecisionReasons(current => ({ ...current, [row.recovery_id]: "" }));
      await load();
    } catch (reasonValue) { setError(reasonValue instanceof Error ? reasonValue.message : "Unable to revoke recovery request."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  async function verifyRecovery(event: React.FormEvent) {
    event.preventDefault();
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking("proof-verify"); setError(""); setNotice(""); setProofVerified(false);
    try {
      const payload = await readPayload(await fetch(API_BASE + "/api/v1/admin/recovery-requests/verify", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ recovery_token: proofToken.trim(), email: proofEmail.trim() }),
      }));
      setProofVerified(payload.recovery?.status === "verified");
      setNotice(payload.message ?? "Recovery proof verified. Set a new password below.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Recovery verification failed."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  async function completeRecovery(event: React.FormEvent) {
    event.preventDefault();
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking("proof-complete"); setError(""); setNotice("");
    try {
      const payload = await readPayload(await fetch(API_BASE + "/api/v1/admin/recovery-requests/complete", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ recovery_token: proofToken.trim(), email: proofEmail.trim(), new_password: newPassword }),
      }));
      setNotice(payload.message ?? "Password updated. Sign in again.");
      setProofToken(""); setProofEmail(""); setNewPassword(""); setProofVerified(false);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Password recovery failed."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  return <section className="admin-governance" aria-busy={busy || !!working}>
    {!recoveryOnly && <>
    <header className="reviewer-admin-heading"><div><span className="section-eyebrow">IDENTITY GOVERNANCE</span><h1>Recovery & administrator succession</h1><p>Manage verified account recovery and two-person platform administrator transfers.</p></div>{isPlatformAdmin && <button type="button" onClick={() => void load()} disabled={busy}><RefreshCw size={15}/> Refresh</button>}</header>
    <div className="reviewer-admin-notice"><ShieldCheck size={17}/><span>Every privileged action requires a current platform administrator session with verified MFA. Recovery tokens are single-use and never appear in request history.</span></div>
    </>}
    {error && <div className="reviewer-admin-error" role="alert" aria-live="assertive"><AlertCircle size={16}/>{error}</div>}
    {notice && <div className="reviewer-admin-success" role="status" aria-live="polite"><CheckCircle2 size={16}/>{notice}</div>}

    {!recoveryOnly && <>
    {isPlatformAdmin ? <>
      <div className="admin-governance-grid">
        <form className="admin-governance-card" onSubmit={issueRecovery}>
          <h2>Initiate account recovery</h2><p>Enter the administrator account UUID and a reason. The target must have a confirmed email and an active account.</p>
          <label>Administrator account UUID<input required pattern={UUID_PATTERN} title="Enter a valid UUID in 8-4-4-4-12 format." autoComplete="off" spellCheck={false} value={recoveryUser} onChange={e => setRecoveryUser(e.target.value.trim())} placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"/></label>
          <label>Reason<textarea required minLength={10} maxLength={2000} rows={3} value={recoveryReason} onChange={e => setRecoveryReason(e.target.value)} placeholder="Explain why recovery is required"/></label>
          ).test(recoveryUser.trim()) || recoveryReason.trim().length < 10}>{working === "recovery-create" ? "Creating…" : "Create recovery request"}</button>
          {issuedToken && <div className="admin-token-disclosure"><strong>One-time recovery token</strong><code>{issuedToken}</code><span>Deliver to {issuedEmail}. Expires after 30 minutes. This value will not appear again after leaving or refreshing this page.</span><button type="button" onClick={() => { void navigator.clipboard.writeText(issuedToken).then(() => setNotice("Recovery token copied. Deliver only through the verified channel." )).catch(() => setError("Clipboard access was blocked. Select and copy the token manually.")); }}><Copy size={14}/> Copy token</button><button type="button" className="admin-text-button" onClick={() => setIssuedToken("")}>Dismiss token</button></div>}
        </form>
        <form className="admin-governance-card" onSubmit={createSuccession}>
          <h2>Propose administrator succession</h2><p>Both accounts must be valid and active. The incoming account needs a confirmed email.</p>
          <label>Outgoing administrator UUID<input required pattern={UUID_PATTERN} title="Enter a valid UUID in 8-4-4-4-12 format." autoComplete="off" spellCheck={false} value={outgoing} onChange={e => setOutgoing(e.target.value.trim())} placeholder="Current administrator UUID"/></label>
          <label>Incoming administrator UUID<input required pattern={UUID_PATTERN} title="Enter a valid UUID in 8-4-4-4-12 format." autoComplete="off" spellCheck={false} value={incoming} onChange={e => setIncoming(e.target.value.trim())} placeholder="Incoming administrator UUID"/></label>
          <label>Reason<textarea required minLength={10} maxLength={2000} rows={3} value={successionReason} onChange={e => setSuccessionReason(e.target.value)} placeholder="Explain the succession requirement"/></label>
          <label>Proposal expiry<select value={expiryHours} onChange={e => setExpiryHours(e.target.value)}><option value="24">24 hours</option><option value="48">48 hours</option><option value="72">72 hours</option><option value="120">5 days</option><option value="168">7 days</option></select></label>
          ).test(outgoing.trim()) || !new RegExp(`^${UUID_PATTERN}import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { AlertCircle, CheckCircle2, Copy, RefreshCw, ShieldCheck } from "lucide-react";
import { useAuth } from "./auth/AuthContext";

const UUID_PATTERN = "[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";
type Recovery = { recovery_id: string; auth_subject: string; normalized_email: string; status: string; requested_at: string; expires_at: string; verified_at?: string | null; completed_at?: string | null; version: number; review_reason?: string | null };
type Succession = { succession_id: string; outgoing_subject: string; incoming_subject: string; requested_by: string; reason: string; status: string; requested_at: string; expires_at: string; first_approver?: string | null; first_approved_at?: string | null; second_approver?: string | null; second_approved_at?: string | null; completed_at?: string | null; version: number };

async function readPayload(response: Response) {
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.detail ?? payload.message ?? "The administrator governance request failed.");
  return payload;
}
function dateLabel(value?: string | null) { return value ? new Date(value).toLocaleString() : "Not recorded"; }

function validateRequests<T>(
  value: unknown,
  idField: string,
  label: string,
): T[] {
  if (!Array.isArray(value)) throw new Error(`${label} response did not contain a request list.`);
  const ids = new Set<string>();
  return value.map((entry, index) => {
    if (typeof entry !== "object" || entry === null || Array.isArray(entry)) {
      throw new Error(`${label} record ${index + 1} is invalid.`);
    }
    const row = entry as Record<string, unknown>;
    const id = row[idField];
    if (typeof id !== "string" || !id.trim() || ids.has(id)) {
      throw new Error(`${label} record ${index + 1} has a missing or duplicate identifier.`);
    }
    if (
      typeof row.status !== "string" || !row.status.trim() ||
      typeof row.requested_at !== "string" || Number.isNaN(Date.parse(row.requested_at)) ||
      typeof row.expires_at !== "string" || Number.isNaN(Date.parse(row.expires_at)) ||
      !Number.isInteger(row.version) || (row.version as number) < 1
    ) throw new Error(`${label} record ${index + 1} has invalid status, dates or version metadata.`);
    ids.add(id);
    return row as unknown as T;
  });
}

export default function AdminGovernance({ recoveryOnly = false }: { recoveryOnly?: boolean }) {
  const { session, isPlatformAdmin } = useAuth();
  const [recoveryRows, setRecoveryRows] = useState<Recovery[]>([]);
  const [successionRows, setSuccessionRows] = useState<Succession[]>([]);
  const [busy, setBusy] = useState(false);
  const [working, setWorking] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [recoveryUser, setRecoveryUser] = useState("");
  const [recoveryReason, setRecoveryReason] = useState("");
  const [issuedToken, setIssuedToken] = useState("");
  const [issuedEmail, setIssuedEmail] = useState("");
  const [outgoing, setOutgoing] = useState("");
  const [incoming, setIncoming] = useState("");
  const [successionReason, setSuccessionReason] = useState("");
  const [expiryHours, setExpiryHours] = useState("72");
  const [decisionReasons, setDecisionReasons] = useState<Record<string, string>>({});
  const [proofToken, setProofToken] = useState("");
  const [proofEmail, setProofEmail] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [proofVerified, setProofVerified] = useState(false);
  const loadRequestId = useRef(0);
  const mutationInFlight = useRef(false);

  const authHeaders = useCallback(() => {
    if (!session?.access_token) throw new Error("Sign in with a platform administrator account to manage requests.");
    return { Authorization: "Bearer " + session.access_token, "Content-Type": "application/json" };
  }, [session?.access_token]);

  const load = useCallback(async () => {
    if (!session?.access_token || !isPlatformAdmin) return;
    const requestId = ++loadRequestId.current;
    setBusy(true); setError("");
    try {
      const headers = authHeaders();
      const [recoveryResponse, successionResponse] = await Promise.all([
        fetch(API_BASE + "/api/v1/admin/recovery-requests?limit=100", { headers }),
        fetch(API_BASE + "/api/v1/admin/succession-requests?limit=100", { headers }),
      ]);
      const [recoveryPayload, successionPayload] = await Promise.all([readPayload(recoveryResponse), readPayload(successionResponse)]);
      const nextRecovery = validateRequests<Recovery>(recoveryPayload.requests, "recovery_id", "Recovery");
      const nextSuccession = validateRequests<Succession>(successionPayload.requests, "succession_id", "Succession");
      if (requestId === loadRequestId.current) {
        setRecoveryRows(nextRecovery);
        setSuccessionRows(nextSuccession);
      }
    } catch (reason) { if (requestId === loadRequestId.current) setError(reason instanceof Error ? reason.message : "Unable to load governance requests."); }
    finally { if (requestId === loadRequestId.current) setBusy(false); }
  }, [authHeaders, session?.access_token, isPlatformAdmin]);

  useEffect(() => {
    if (!session?.access_token || !isPlatformAdmin) {
      loadRequestId.current += 1;
      setRecoveryRows([]);
      setSuccessionRows([]);
      setIssuedToken("");
      setIssuedEmail("");
      setBusy(false);
      setWorking("");
      return;
    }
    void load();
    return () => {
      // Invalidate any response started under the previous administrator
      // session before a new identity or privilege level is rendered.
      loadRequestId.current += 1;
    };
  }, [load, session?.access_token, isPlatformAdmin]);

  async function issueRecovery(event: FormEvent) {
    event.preventDefault();
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking("recovery-create"); setError(""); setNotice(""); setIssuedToken("");
    try {
      const payload = await readPayload(await fetch(API_BASE + "/api/v1/admin/recovery-requests", {
        method: "POST", headers: authHeaders(),
        body: JSON.stringify({ user_id: recoveryUser.trim(), reason: recoveryReason.trim() }),
      }));
      if (!payload.recovery_token || !payload.recovery?.recovery_id) throw new Error("The API did not return the expected one-time recovery disclosure.");
      setIssuedToken(payload.recovery_token); setIssuedEmail(payload.recovery.normalized_email ?? "the registered email address");
      setRecoveryUser(""); setRecoveryReason("");
      setNotice("Recovery request created. The token is displayed once. Deliver it only to the previously confirmed email through a verified channel.");
      await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Unable to create recovery request."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  async function createSuccession(event: React.FormEvent) {
    event.preventDefault();
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking("succession-create"); setError(""); setNotice("");
    try {
      const payload = await readPayload(await fetch(API_BASE + "/api/v1/admin/succession-requests", {
        method: "POST", headers: authHeaders(),
        body: JSON.stringify({ outgoing_user_id: outgoing.trim(), incoming_user_id: incoming.trim(), reason: successionReason.trim(), expires_in_hours: Number(expiryHours) }),
      }));
      if (!payload.succession?.succession_id) throw new Error("The API did not return a succession request.");
      setNotice("Succession proposal created. Two distinct eligible platform administrators must approve it.");
      setOutgoing(""); setIncoming(""); setSuccessionReason("");
      await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Unable to create succession proposal."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  async function successionAction(row: Succession, action: "approve" | "complete" | "reject" | "cancel" | "expire") {
    const reason = (decisionReasons[row.succession_id] ?? "").trim();
    if (["reject", "cancel", "expire"].includes(action) && reason.length < 10) { setError("Enter a reason of at least 10 characters for this decision."); return; }
    const labels: Record<string, string> = { approve: "record an independent approval", complete: "transfer platform administrator authority", reject: "reject this proposal", cancel: "cancel this proposal", expire: "mark this proposal expired" };
    if (!window.confirm("Confirm action: " + labels[action] + "?")) return;
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking(row.succession_id); setError(""); setNotice("");
    try {
      const body = action === "approve" || action === "complete"
        ? { expected_version: row.version }
        : { expected_version: row.version, reason };
      const payload = await readPayload(await fetch(API_BASE + "/api/v1/admin/succession-requests/" + encodeURIComponent(row.succession_id) + "/" + action, {
        method: "POST", headers: authHeaders(), body: JSON.stringify(body),
      }));
      setNotice(payload.message ?? "Succession request updated.");
      setDecisionReasons(current => ({ ...current, [row.succession_id]: "" }));
      await load();
    } catch (reasonValue) { setError(reasonValue instanceof Error ? reasonValue.message : "Succession action failed."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  async function revokeRecovery(row: Recovery) {
    const reason = (decisionReasons[row.recovery_id] ?? "").trim();
    if (reason.length < 10) { setError("Enter a reason of at least 10 characters to revoke recovery."); return; }
    if (!window.confirm("Revoke this outstanding recovery request?")) return;
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking(row.recovery_id); setError(""); setNotice("");
    try {
      await readPayload(await fetch(API_BASE + "/api/v1/admin/recovery-requests/" + encodeURIComponent(row.recovery_id) + "/revoke", {
        method: "POST", headers: authHeaders(), body: JSON.stringify({ expected_version: row.version, reason }),
      }));
      setNotice("Recovery request revoked."); setDecisionReasons(current => ({ ...current, [row.recovery_id]: "" }));
      await load();
    } catch (reasonValue) { setError(reasonValue instanceof Error ? reasonValue.message : "Unable to revoke recovery request."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  async function verifyRecovery(event: React.FormEvent) {
    event.preventDefault();
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking("proof-verify"); setError(""); setNotice(""); setProofVerified(false);
    try {
      const payload = await readPayload(await fetch(API_BASE + "/api/v1/admin/recovery-requests/verify", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ recovery_token: proofToken.trim(), email: proofEmail.trim() }),
      }));
      setProofVerified(payload.recovery?.status === "verified");
      setNotice(payload.message ?? "Recovery proof verified. Set a new password below.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Recovery verification failed."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  async function completeRecovery(event: React.FormEvent) {
    event.preventDefault();
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking("proof-complete"); setError(""); setNotice("");
    try {
      const payload = await readPayload(await fetch(API_BASE + "/api/v1/admin/recovery-requests/complete", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ recovery_token: proofToken.trim(), email: proofEmail.trim(), new_password: newPassword }),
      }));
      setNotice(payload.message ?? "Password updated. Sign in again.");
      setProofToken(""); setProofEmail(""); setNewPassword(""); setProofVerified(false);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Password recovery failed."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  return <section className="admin-governance" aria-busy={busy || !!working}>
    {!recoveryOnly && <>
    <header className="reviewer-admin-heading"><div><span className="section-eyebrow">IDENTITY GOVERNANCE</span><h1>Recovery & administrator succession</h1><p>Manage verified account recovery and two-person platform administrator transfers.</p></div>{isPlatformAdmin && <button type="button" onClick={() => void load()} disabled={busy}><RefreshCw size={15}/> Refresh</button>}</header>
    <div className="reviewer-admin-notice"><ShieldCheck size={17}/><span>Every privileged action requires a current platform administrator session with verified MFA. Recovery tokens are single-use and never appear in request history.</span></div>
    </>}
    {error && <div className="reviewer-admin-error" role="alert" aria-live="assertive"><AlertCircle size={16}/>{error}</div>}
    {notice && <div className="reviewer-admin-success" role="status" aria-live="polite"><CheckCircle2 size={16}/>{notice}</div>}

    {!recoveryOnly && <>
    {isPlatformAdmin ? <>
      <div className="admin-governance-grid">
        <form className="admin-governance-card" onSubmit={issueRecovery}>
          <h2>Initiate account recovery</h2><p>Enter the administrator account UUID and a reason. The target must have a confirmed email and an active account.</p>
          <label>Administrator account UUID<input required pattern={UUID_PATTERN} title="Enter a valid UUID in 8-4-4-4-12 format." autoComplete="off" spellCheck={false} value={recoveryUser} onChange={e => setRecoveryUser(e.target.value.trim())} placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"/></label>
          <label>Reason<textarea required minLength={10} maxLength={2000} rows={3} value={recoveryReason} onChange={e => setRecoveryReason(e.target.value)} placeholder="Explain why recovery is required"/></label>
          <button type="submit" disabled={!!working || !new RegExp(`^${UUID_PATTERN}import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { AlertCircle, CheckCircle2, Copy, RefreshCw, ShieldCheck } from "lucide-react";
import { useAuth } from "./auth/AuthContext";

const UUID_PATTERN = "[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";
type Recovery = { recovery_id: string; auth_subject: string; normalized_email: string; status: string; requested_at: string; expires_at: string; verified_at?: string | null; completed_at?: string | null; version: number; review_reason?: string | null };
type Succession = { succession_id: string; outgoing_subject: string; incoming_subject: string; requested_by: string; reason: string; status: string; requested_at: string; expires_at: string; first_approver?: string | null; first_approved_at?: string | null; second_approver?: string | null; second_approved_at?: string | null; completed_at?: string | null; version: number };

async function readPayload(response: Response) {
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.detail ?? payload.message ?? "The administrator governance request failed.");
  return payload;
}
function dateLabel(value?: string | null) { return value ? new Date(value).toLocaleString() : "Not recorded"; }

function validateRequests<T>(
  value: unknown,
  idField: string,
  label: string,
): T[] {
  if (!Array.isArray(value)) throw new Error(`${label} response did not contain a request list.`);
  const ids = new Set<string>();
  return value.map((entry, index) => {
    if (typeof entry !== "object" || entry === null || Array.isArray(entry)) {
      throw new Error(`${label} record ${index + 1} is invalid.`);
    }
    const row = entry as Record<string, unknown>;
    const id = row[idField];
    if (typeof id !== "string" || !id.trim() || ids.has(id)) {
      throw new Error(`${label} record ${index + 1} has a missing or duplicate identifier.`);
    }
    if (
      typeof row.status !== "string" || !row.status.trim() ||
      typeof row.requested_at !== "string" || Number.isNaN(Date.parse(row.requested_at)) ||
      typeof row.expires_at !== "string" || Number.isNaN(Date.parse(row.expires_at)) ||
      !Number.isInteger(row.version) || (row.version as number) < 1
    ) throw new Error(`${label} record ${index + 1} has invalid status, dates or version metadata.`);
    ids.add(id);
    return row as unknown as T;
  });
}

export default function AdminGovernance({ recoveryOnly = false }: { recoveryOnly?: boolean }) {
  const { session, isPlatformAdmin } = useAuth();
  const [recoveryRows, setRecoveryRows] = useState<Recovery[]>([]);
  const [successionRows, setSuccessionRows] = useState<Succession[]>([]);
  const [busy, setBusy] = useState(false);
  const [working, setWorking] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [recoveryUser, setRecoveryUser] = useState("");
  const [recoveryReason, setRecoveryReason] = useState("");
  const [issuedToken, setIssuedToken] = useState("");
  const [issuedEmail, setIssuedEmail] = useState("");
  const [outgoing, setOutgoing] = useState("");
  const [incoming, setIncoming] = useState("");
  const [successionReason, setSuccessionReason] = useState("");
  const [expiryHours, setExpiryHours] = useState("72");
  const [decisionReasons, setDecisionReasons] = useState<Record<string, string>>({});
  const [proofToken, setProofToken] = useState("");
  const [proofEmail, setProofEmail] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [proofVerified, setProofVerified] = useState(false);
  const loadRequestId = useRef(0);
  const mutationInFlight = useRef(false);

  const authHeaders = useCallback(() => {
    if (!session?.access_token) throw new Error("Sign in with a platform administrator account to manage requests.");
    return { Authorization: "Bearer " + session.access_token, "Content-Type": "application/json" };
  }, [session?.access_token]);

  const load = useCallback(async () => {
    if (!session?.access_token || !isPlatformAdmin) return;
    const requestId = ++loadRequestId.current;
    setBusy(true); setError("");
    try {
      const headers = authHeaders();
      const [recoveryResponse, successionResponse] = await Promise.all([
        fetch(API_BASE + "/api/v1/admin/recovery-requests?limit=100", { headers }),
        fetch(API_BASE + "/api/v1/admin/succession-requests?limit=100", { headers }),
      ]);
      const [recoveryPayload, successionPayload] = await Promise.all([readPayload(recoveryResponse), readPayload(successionResponse)]);
      const nextRecovery = validateRequests<Recovery>(recoveryPayload.requests, "recovery_id", "Recovery");
      const nextSuccession = validateRequests<Succession>(successionPayload.requests, "succession_id", "Succession");
      if (requestId === loadRequestId.current) {
        setRecoveryRows(nextRecovery);
        setSuccessionRows(nextSuccession);
      }
    } catch (reason) { if (requestId === loadRequestId.current) setError(reason instanceof Error ? reason.message : "Unable to load governance requests."); }
    finally { if (requestId === loadRequestId.current) setBusy(false); }
  }, [authHeaders, session?.access_token, isPlatformAdmin]);

  useEffect(() => {
    if (!session?.access_token || !isPlatformAdmin) {
      loadRequestId.current += 1;
      setRecoveryRows([]);
      setSuccessionRows([]);
      setIssuedToken("");
      setIssuedEmail("");
      setBusy(false);
      setWorking("");
      return;
    }
    void load();
    return () => {
      // Invalidate any response started under the previous administrator
      // session before a new identity or privilege level is rendered.
      loadRequestId.current += 1;
    };
  }, [load, session?.access_token, isPlatformAdmin]);

  async function issueRecovery(event: FormEvent) {
    event.preventDefault();
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking("recovery-create"); setError(""); setNotice(""); setIssuedToken("");
    try {
      const payload = await readPayload(await fetch(API_BASE + "/api/v1/admin/recovery-requests", {
        method: "POST", headers: authHeaders(),
        body: JSON.stringify({ user_id: recoveryUser.trim(), reason: recoveryReason.trim() }),
      }));
      if (!payload.recovery_token || !payload.recovery?.recovery_id) throw new Error("The API did not return the expected one-time recovery disclosure.");
      setIssuedToken(payload.recovery_token); setIssuedEmail(payload.recovery.normalized_email ?? "the registered email address");
      setRecoveryUser(""); setRecoveryReason("");
      setNotice("Recovery request created. The token is displayed once. Deliver it only to the previously confirmed email through a verified channel.");
      await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Unable to create recovery request."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  async function createSuccession(event: React.FormEvent) {
    event.preventDefault();
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking("succession-create"); setError(""); setNotice("");
    try {
      const payload = await readPayload(await fetch(API_BASE + "/api/v1/admin/succession-requests", {
        method: "POST", headers: authHeaders(),
        body: JSON.stringify({ outgoing_user_id: outgoing.trim(), incoming_user_id: incoming.trim(), reason: successionReason.trim(), expires_in_hours: Number(expiryHours) }),
      }));
      if (!payload.succession?.succession_id) throw new Error("The API did not return a succession request.");
      setNotice("Succession proposal created. Two distinct eligible platform administrators must approve it.");
      setOutgoing(""); setIncoming(""); setSuccessionReason("");
      await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Unable to create succession proposal."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  async function successionAction(row: Succession, action: "approve" | "complete" | "reject" | "cancel" | "expire") {
    const reason = (decisionReasons[row.succession_id] ?? "").trim();
    if (["reject", "cancel", "expire"].includes(action) && reason.length < 10) { setError("Enter a reason of at least 10 characters for this decision."); return; }
    const labels: Record<string, string> = { approve: "record an independent approval", complete: "transfer platform administrator authority", reject: "reject this proposal", cancel: "cancel this proposal", expire: "mark this proposal expired" };
    if (!window.confirm("Confirm action: " + labels[action] + "?")) return;
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking(row.succession_id); setError(""); setNotice("");
    try {
      const body = action === "approve" || action === "complete"
        ? { expected_version: row.version }
        : { expected_version: row.version, reason };
      const payload = await readPayload(await fetch(API_BASE + "/api/v1/admin/succession-requests/" + encodeURIComponent(row.succession_id) + "/" + action, {
        method: "POST", headers: authHeaders(), body: JSON.stringify(body),
      }));
      setNotice(payload.message ?? "Succession request updated.");
      setDecisionReasons(current => ({ ...current, [row.succession_id]: "" }));
      await load();
    } catch (reasonValue) { setError(reasonValue instanceof Error ? reasonValue.message : "Succession action failed."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  async function revokeRecovery(row: Recovery) {
    const reason = (decisionReasons[row.recovery_id] ?? "").trim();
    if (reason.length < 10) { setError("Enter a reason of at least 10 characters to revoke recovery."); return; }
    if (!window.confirm("Revoke this outstanding recovery request?")) return;
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking(row.recovery_id); setError(""); setNotice("");
    try {
      await readPayload(await fetch(API_BASE + "/api/v1/admin/recovery-requests/" + encodeURIComponent(row.recovery_id) + "/revoke", {
        method: "POST", headers: authHeaders(), body: JSON.stringify({ expected_version: row.version, reason }),
      }));
      setNotice("Recovery request revoked."); setDecisionReasons(current => ({ ...current, [row.recovery_id]: "" }));
      await load();
    } catch (reasonValue) { setError(reasonValue instanceof Error ? reasonValue.message : "Unable to revoke recovery request."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  async function verifyRecovery(event: React.FormEvent) {
    event.preventDefault();
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking("proof-verify"); setError(""); setNotice(""); setProofVerified(false);
    try {
      const payload = await readPayload(await fetch(API_BASE + "/api/v1/admin/recovery-requests/verify", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ recovery_token: proofToken.trim(), email: proofEmail.trim() }),
      }));
      setProofVerified(payload.recovery?.status === "verified");
      setNotice(payload.message ?? "Recovery proof verified. Set a new password below.");
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Recovery verification failed."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  async function completeRecovery(event: React.FormEvent) {
    event.preventDefault();
    if (mutationInFlight.current) return;
    mutationInFlight.current = true;
    setWorking("proof-complete"); setError(""); setNotice("");
    try {
      const payload = await readPayload(await fetch(API_BASE + "/api/v1/admin/recovery-requests/complete", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ recovery_token: proofToken.trim(), email: proofEmail.trim(), new_password: newPassword }),
      }));
      setNotice(payload.message ?? "Password updated. Sign in again.");
      setProofToken(""); setProofEmail(""); setNewPassword(""); setProofVerified(false);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Password recovery failed."); }
    finally { mutationInFlight.current = false; setWorking(""); }
  }

  return <section className="admin-governance" aria-busy={busy || !!working}>
    {!recoveryOnly && <>
    <header className="reviewer-admin-heading"><div><span className="section-eyebrow">IDENTITY GOVERNANCE</span><h1>Recovery & administrator succession</h1><p>Manage verified account recovery and two-person platform administrator transfers.</p></div>{isPlatformAdmin && <button type="button" onClick={() => void load()} disabled={busy}><RefreshCw size={15}/> Refresh</button>}</header>
    <div className="reviewer-admin-notice"><ShieldCheck size={17}/><span>Every privileged action requires a current platform administrator session with verified MFA. Recovery tokens are single-use and never appear in request history.</span></div>
    </>}
    {error && <div className="reviewer-admin-error" role="alert" aria-live="assertive"><AlertCircle size={16}/>{error}</div>}
    {notice && <div className="reviewer-admin-success" role="status" aria-live="polite"><CheckCircle2 size={16}/>{notice}</div>}

    {!recoveryOnly && <>
    {isPlatformAdmin ? <>
      <div className="admin-governance-grid">
        <form className="admin-governance-card" onSubmit={issueRecovery}>
          <h2>Initiate account recovery</h2><p>Enter the administrator account UUID and a reason. The target must have a confirmed email and an active account.</p>
          <label>Administrator account UUID<input required pattern={UUID_PATTERN} title="Enter a valid UUID in 8-4-4-4-12 format." autoComplete="off" spellCheck={false} value={recoveryUser} onChange={e => setRecoveryUser(e.target.value.trim())} placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"/></label>
          <label>Reason<textarea required minLength={10} maxLength={2000} rows={3} value={recoveryReason} onChange={e => setRecoveryReason(e.target.value)} placeholder="Explain why recovery is required"/></label>
          ).test(recoveryUser.trim()) || recoveryReason.trim().length < 10}>{working === "recovery-create" ? "Creating…" : "Create recovery request"}</button>
          {issuedToken && <div className="admin-token-disclosure"><strong>One-time recovery token</strong><code>{issuedToken}</code><span>Deliver to {issuedEmail}. Expires after 30 minutes. This value will not appear again after leaving or refreshing this page.</span><button type="button" onClick={() => { void navigator.clipboard.writeText(issuedToken).then(() => setNotice("Recovery token copied. Deliver only through the verified channel." )).catch(() => setError("Clipboard access was blocked. Select and copy the token manually.")); }}><Copy size={14}/> Copy token</button><button type="button" className="admin-text-button" onClick={() => setIssuedToken("")}>Dismiss token</button></div>}
        </form>
        <form className="admin-governance-card" onSubmit={createSuccession}>
          <h2>Propose administrator succession</h2><p>Both accounts must be valid and active. The incoming account needs a confirmed email.</p>
          <label>Outgoing administrator UUID<input required pattern={UUID_PATTERN} title="Enter a valid UUID in 8-4-4-4-12 format." autoComplete="off" spellCheck={false} value={outgoing} onChange={e => setOutgoing(e.target.value.trim())} placeholder="Current administrator UUID"/></label>
          <label>Incoming administrator UUID<input required pattern={UUID_PATTERN} title="Enter a valid UUID in 8-4-4-4-12 format." autoComplete="off" spellCheck={false} value={incoming} onChange={e => setIncoming(e.target.value.trim())} placeholder="Incoming administrator UUID"/></label>
          <label>Reason<textarea required minLength={10} maxLength={2000} rows={3} value={successionReason} onChange={e => setSuccessionReason(e.target.value)} placeholder="Explain the succession requirement"/></label>
          <label>Proposal expiry<select value={expiryHours} onChange={e => setExpiryHours(e.target.value)}><option value="24">24 hours</option><option value="48">48 hours</option><option value="72">72 hours</option><option value="120">5 days</option><option value="168">7 days</option></select></label>
          ).test(incoming.trim()) || outgoing.trim().toLowerCase() === incoming.trim().toLowerCase() || successionReason.trim().length < 10}>{working === "succession-create" ? "Submitting…" : "Create succession proposal"}</button>
        </form>
      </div>

      <section className="admin-governance-section"><div className="section-heading"><div><h2>Succession requests</h2><p>Latest 100 requests. Approval and completion use the stored version.</p></div></div>
        {busy && <p role="status" aria-live="polite">Loading governance records…</p>}
        {!busy && successionRows.length === 0 && <p className="admin-governance-empty">No succession requests recorded.</p>}
        <div className="admin-governance-list">{successionRows.map(row => {
          const actionable = ["pending", "approved"].includes(row.status);
          const expired = new Date(row.expires_at).getTime() <= Date.now();
          return <article className="admin-governance-record" key={row.succession_id}>
            <div className="admin-governance-record-head"><strong>{row.status.toUpperCase()}</strong><span>Version {row.version} · Expires {dateLabel(row.expires_at)}</span></div>
            <p><b>Outgoing:</b> {row.outgoing_subject}</p><p><b>Incoming:</b> {row.incoming_subject}</p><p><b>Requested by:</b> {row.requested_by}</p><p>{row.reason}</p>
            <div className="admin-approval-track"><span>First approval: {row.first_approver ?? "Pending"}</span><span>Second approval: {row.second_approver ?? "Pending"}</span></div>
            <small>Created {dateLabel(row.requested_at)} · Completed {dateLabel(row.completed_at)}</small>
            {actionable && <div className="admin-governance-actions">
              <button type="button" disabled={!!working || expired} onClick={() => void successionAction(row, "approve")}>Record approval</button>
              <button type="button" disabled={!!working || row.status !== "approved" || expired} onClick={() => void successionAction(row, "complete")}>Complete transfer</button>
              <label>Decision reason<textarea rows={2} minLength={10} value={decisionReasons[row.succession_id] ?? ""} onChange={e => setDecisionReasons(current => ({ ...current, [row.succession_id]: e.target.value }))} placeholder="Required for reject or cancel"/></label>
              {expired && <button type="button" className="admin-danger-button" disabled={!!working || (decisionReasons[row.succession_id] ?? "").trim().length < 10} onClick={() => void successionAction(row, "expire")}>Mark expired</button>}
              <button type="button" className="admin-danger-button" disabled={!!working || expired || (decisionReasons[row.succession_id] ?? "").trim().length < 10} onClick={() => void successionAction(row, "reject")}>Reject</button>
              <button type="button" className="admin-text-button" disabled={!!working || expired || (decisionReasons[row.succession_id] ?? "").trim().length < 10} onClick={() => void successionAction(row, "cancel")}>Cancel</button>
            </div>}
          </article>;
        })}</div>
      </section>

      <section className="admin-governance-section"><div className="section-heading"><div><h2>Recovery requests</h2><p>Latest 100 records. Token digests and raw tokens are excluded.</p></div></div>
        {busy && <p role="status" aria-live="polite">Loading recovery records…</p>}
        {!busy && recoveryRows.length === 0 && <p className="admin-governance-empty">No recovery requests recorded.</p>}
        <div className="admin-governance-list">{recoveryRows.map(row => <article className="admin-governance-record" key={row.recovery_id}>
          <div className="admin-governance-record-head"><strong>{row.status.toUpperCase()}</strong><span>Version {row.version} · Expires {dateLabel(row.expires_at)}</span></div>
          <p>{row.normalized_email} · {row.auth_subject}</p><small>Requested {dateLabel(row.requested_at)} · Verified {dateLabel(row.verified_at)} · Completed {dateLabel(row.completed_at)}</small>
          {["pending", "verified"].includes(row.status) && <div className="admin-governance-actions"><label>Revocation reason<textarea rows={2} minLength={10} value={decisionReasons[row.recovery_id] ?? ""} onChange={e => setDecisionReasons(current => ({ ...current, [row.recovery_id]: e.target.value }))} placeholder="At least 10 characters"/></label><button type="button" className="admin-danger-button" disabled={!!working || (decisionReasons[row.recovery_id] ?? "").trim().length < 10} onClick={() => void revokeRecovery(row)}>Revoke recovery</button></div>}
        </article>)}</div>
      </section>
    </> : <section className="admin-governance-card"><h2>Administrator management access required</h2><p>Sign in with a platform administrator account to issue recovery requests or manage succession.</p></section>}

    </>}
    <section className="admin-governance-section admin-recovery-portal"><h2>Complete account recovery</h2><p>Use the one-time token delivered to your previously confirmed email. The token expires after 30 minutes.</p>
      <form onSubmit={verifyRecovery}>
        <label>Recovery token<input required minLength={32} maxLength={512} value={proofToken} onChange={e => { setProofToken(e.target.value); setProofVerified(false); }} autoComplete="off"/></label>
        <label>Registered email<input required type="email" value={proofEmail} onChange={e => { setProofEmail(e.target.value); setProofVerified(false); }} autoComplete="email"/></label>
        <button type="submit" disabled={working === "proof-verify" || proofToken.trim().length < 32}>{working === "proof-verify" ? "Verifying…" : "Verify recovery token"}</button>
      </form>
      {proofVerified && <form onSubmit={completeRecovery}>
        <label>New password<input required type="password" minLength={12} maxLength={256} autoComplete="new-password" value={newPassword} onChange={e => setNewPassword(e.target.value)}/></label>
        <button type="submit" disabled={working === "proof-complete" || newPassword.length < 12}>{working === "proof-complete" ? "Updating password…" : "Complete recovery"}</button>
      </form>}
      <small>Verification and password update use the unauthenticated one-time recovery endpoints. Do not share the token with anyone other than the intended account holder.</small>
    </section>
  </section>;
}
