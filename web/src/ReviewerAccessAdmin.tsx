import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, RefreshCw, ShieldCheck, UserRoundCog } from "lucide-react";
import { useAuth } from "./auth/AuthContext";

type RoleAuditEvent = { changed_at_utc: string; actor_subject: string; target_subject: string; previous_roles: string[]; new_roles: string[]; event_sha256: string };
type Account = {
  user_id: string;
  email: string | null;
  created_at: string | null;
  last_sign_in_at: string | null;
  disabled: boolean;
  roles: string[];
  email_confirmed_at?: string | null;
  is_platform_admin?: boolean;
};
type AccountPagination = { page: number; per_page: number; returned: number; has_more: boolean; next_page: number | null; previous_page: number | null };

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

export default function ReviewerAccessAdmin() {
  const { session, isPlatformAdmin } = useAuth();
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [page, setPage] = useState(1);
  const perPage = 50;
  const [pagination, setPagination] = useState<AccountPagination>({ page: 1, per_page: 50, returned: 0, has_more: false, next_page: null, previous_page: null });
  const [selected, setSelected] = useState<Record<string, string[]>>({});
  const [search, setSearch] = useState("");
  const [busy, setBusy] = useState(false);
  const [saving, setSaving] = useState("");
  const [stateReason, setStateReason] = useState<Record<string, string>>({});
  const [stateAction, setStateAction] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [audit, setAudit] = useState<{ verified: boolean; event_count: number; events: RoleAuditEvent[]; truncated: boolean } | null>(null);
  const loadRequest = useRef(0);
  const loadController = useRef<AbortController | null>(null);
  const mutationInFlight = useRef(false);

  const load = useCallback(async () => {
    if (!session?.access_token || !isPlatformAdmin) return;
    loadController.current?.abort();
    const controller = new AbortController();
    loadController.current = controller;
    const requestId = ++loadRequest.current;
    setBusy(true);
    setError("");
    try {
      const response = await fetch(API_BASE + `/api/v1/admin/accounts?page=${page}&per_page=${perPage}`, {
        headers: { Authorization: "Bearer " + session.access_token },
        signal: controller.signal,
      });
      if (!response.ok) throw new Error((await response.text()) || "Unable to load accounts.");
      const payload = await response.json();
      if (!Array.isArray(payload.accounts)) throw new Error("Administrator directory did not return an account list.");
      const rows: Account[] = payload.accounts.map((entry: unknown, index: number) => {
        if (typeof entry !== "object" || entry === null || Array.isArray(entry)) {
          throw new Error(`Administrator account record ${index + 1} is invalid.`);
        }
        const account = entry as Record<string, unknown>;
        if (
          typeof account.user_id !== "string" || !account.user_id.trim() ||
          !(account.email === null || typeof account.email === "string") ||
          !(account.created_at === null || typeof account.created_at === "string") ||
          !(account.last_sign_in_at === null || typeof account.last_sign_in_at === "string") ||
          typeof account.disabled !== "boolean" ||
          !Array.isArray(account.roles) || !account.roles.every((role: unknown) =>
            typeof role === "string" && ["platform_admin", "artifact_reviewer", "artifact_approver"].includes(role)
          ) ||
          (typeof account.email === "string" && !account.email.includes("@")) ||
          (typeof account.created_at === "string" && Number.isNaN(Date.parse(account.created_at))) ||
          (typeof account.last_sign_in_at === "string" && Number.isNaN(Date.parse(account.last_sign_in_at)))
        ) throw new Error(`Administrator account record ${index + 1} has invalid identity or role fields.`);
        return account as unknown as Account;
      });
      if (new Set(rows.map(account => account.user_id)).size !== rows.length) {
        throw new Error("Administrator directory contains duplicate account identifiers.");
      }
      const pageInfo = payload.pagination ?? payload;
      if (
        !Number.isInteger(pageInfo.page) || pageInfo.page !== page ||
        !Number.isInteger(pageInfo.per_page) || pageInfo.per_page !== perPage ||
        !Number.isInteger(pageInfo.returned) || pageInfo.returned !== rows.length ||
        typeof pageInfo.has_more !== "boolean" ||
        !(pageInfo.next_page === null || pageInfo.next_page === pageInfo.page + 1) ||
        !(pageInfo.previous_page === null || pageInfo.previous_page === Math.max(1, pageInfo.page - 1)) ||
        (pageInfo.page === 1 && pageInfo.previous_page !== null) ||
        (pageInfo.page > 1 && pageInfo.previous_page === null) ||
        (pageInfo.has_more !== (pageInfo.next_page !== null))
      ) throw new Error("Administrator directory returned invalid pagination metadata.");
      const auditResponse = await fetch(API_BASE + "/api/v1/admin/reviewer-role-audit", { headers: { Authorization: "Bearer " + session.access_token }, signal: controller.signal });
      if (!auditResponse.ok) throw new Error((await auditResponse.text()) || "Unable to verify role-change audit history.");
      const auditPayload = await auditResponse.json();
      if (
        typeof auditPayload.verified !== "boolean" ||
        !Number.isInteger(auditPayload.event_count) || auditPayload.event_count < 0 ||
        !Array.isArray(auditPayload.events) ||
        auditPayload.events.some((event: unknown) => {
          if (typeof event !== "object" || event === null || Array.isArray(event)) return true;
          const row = event as Record<string, unknown>;
          return typeof row.event_sha256 !== "string" || !/^[a-f0-9]{64}$/i.test(row.event_sha256) ||
            typeof row.actor_subject !== "string" || typeof row.target_subject !== "string" ||
            typeof row.changed_at_utc !== "string" || Number.isNaN(Date.parse(row.changed_at_utc)) ||
            !Array.isArray(row.previous_roles) || !row.previous_roles.every((role: unknown) => typeof role === "string") ||
            !Array.isArray(row.new_roles) || !row.new_roles.every((role: unknown) => typeof role === "string");
        }) ||
        !Number.isInteger(auditPayload.event_count) || auditPayload.event_count < auditPayload.events.length ||
        typeof auditPayload.truncated !== "boolean" ||
        auditPayload.truncated !== (auditPayload.event_count > auditPayload.events.length) ||
        (auditPayload.verified && auditPayload.truncated)
      ) throw new Error("Role-change audit response is invalid. Stop role changes and investigate the audit service.");
      if (requestId === loadRequest.current) {
        setAccounts(rows);
        setPagination(pageInfo as AccountPagination);
        setSelected(Object.fromEntries(rows.map(account => [account.user_id, account.roles.filter(role => role !== "platform_admin")])));
        setAudit(auditPayload);
      }
    } catch (reason) {
      if (requestId === loadRequest.current && !controller.signal.aborted) {
        setAccounts([]);
        setAudit(null);
        setError(reason instanceof Error ? reason.message : "Unable to load accounts.");
      }
    } finally {
      if (requestId === loadRequest.current) setBusy(false);
    }
  }, [session?.access_token, isPlatformAdmin, page]);

  useEffect(() => {
    void load();
    return () => {
      loadRequest.current += 1;
      loadController.current?.abort();
      loadController.current = null;
    };
  }, [load]);

  const filtered = useMemo(() => accounts.filter(account =>
    (account.email ?? "").toLowerCase().includes(search.toLowerCase()) ||
    account.user_id.toLowerCase().includes(search.toLowerCase())
  ), [accounts, search]);

  async function changeAccountState(account: Account, action: "suspend" | "reinstate") {
    if (!session?.access_token || mutationInFlight.current) return;
    const reason = (stateReason[account.user_id] ?? "").trim();
    if (reason.length < 10) { setError("Enter a reason of at least 10 characters before changing account status."); return; }
    const actionLabel = action === "suspend" ? "suspend" : "reinstate";
    if (!window.confirm("Confirm " + actionLabel + " for " + (account.email ?? account.user_id) + "? This changes Supabase sign-in access and administrator roles.")) return;
    mutationInFlight.current = true;
    setStateAction(account.user_id); setError(""); setNotice("");
    try {
      const headers = { Authorization: "Bearer " + session.access_token };
      const stateResponse = await fetch(API_BASE + "/api/v1/admin/accounts/" + encodeURIComponent(account.user_id) + "/state", { headers });
      const statePayload = await stateResponse.json();
      if (!stateResponse.ok) throw new Error(statePayload.detail ?? "Unable to retrieve the latest account state.");
      const currentState = statePayload.account;
      if (!currentState || !Number.isInteger(currentState.version) || !["active", "suspended"].includes(currentState.status)) throw new Error("Account state service returned an invalid version or status.");
      if ((action === "suspend" && currentState.status !== "active") || (action === "reinstate" && currentState.status !== "suspended")) throw new Error("The account state changed. Refresh the directory before trying again.");
      const response = await fetch(API_BASE + "/api/v1/admin/accounts/" + encodeURIComponent(account.user_id) + "/" + action, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: "Bearer " + session.access_token },
        body: JSON.stringify({ reason, expected_version: currentState.version }),
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail ?? (action === "suspend" ? "Unable to suspend account." : "Unable to reinstate account."));
      setNotice(payload.message ?? (action === "suspend" ? "Account suspended." : "Account reinstated."));
      setStateReason(current => ({ ...current, [account.user_id]: "" }));
      await load();
    } catch (reasonValue) {
      setError(reasonValue instanceof Error ? reasonValue.message : "Account status change failed.");
    } finally { mutationInFlight.current = false; setStateAction(""); }
  }

  async function save(account: Account) {
    if (!session?.access_token || mutationInFlight.current) return;
    if (!audit?.verified) {
      setError("Role changes are locked until the role-change audit passes integrity verification.");
      return;
    }
    mutationInFlight.current = true;
    setSaving(account.user_id);
    setError("");
    setNotice("");
    try {
      const response = await fetch(API_BASE + "/api/v1/admin/reviewer-accounts/" + encodeURIComponent(account.user_id) + "/roles", {
        method: "PUT",
        headers: { "Content-Type": "application/json", Authorization: "Bearer " + session.access_token },
        body: JSON.stringify({ roles: [...(selected[account.user_id] ?? [])].sort() }),
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail ?? "Unable to update reviewer roles.");
      setNotice("Roles updated for " + (account.email ?? account.user_id) + ". The account should sign out and sign in again to refresh its displayed permissions.");
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to update reviewer roles.");
    } finally {
      mutationInFlight.current = false;
      setSaving("");
    }
  }

  if (!isPlatformAdmin) return <section className="reviewer-admin panel">
    <AlertCircle size={22}/><h2>Administrator access required</h2>
    <p>This page requires the platform_admin role in trusted Supabase app metadata.</p>
  </section>;

  return <section className="reviewer-admin" aria-busy={busy || Boolean(saving) || Boolean(stateAction)}>
    <div className="reviewer-admin-heading">
      <div><span className="section-eyebrow">ACCESS GOVERNANCE</span><h1>Reviewer access management</h1><p>Assign or revoke evidence-review permissions for registered Supabase accounts.</p></div>
      <button type="button" onClick={() => void load()} disabled={busy}><RefreshCw size={15}/> Refresh</button>
    </div>
    <div className="reviewer-admin-notice"><ShieldCheck size={17}/><span>Changes update trusted Supabase app metadata. The API verifies every protected request against Supabase Auth.</span></div>
    {error && <div className="reviewer-admin-error" role="alert">{error}</div>}
    {audit && <div className={audit.verified ? "reviewer-admin-notice" : "reviewer-admin-error"} role="status"><ShieldCheck size={17}/><span>Role-change audit: {audit.verified ? "verified" : audit.truncated ? "verification incomplete; history exceeds the returned page" : "integrity check failed"} · {audit.event_count} events. {audit.verified ? "Latest events appear below." : "Role changes remain locked until the complete audit history verifies."}</span></div>}
    {audit?.verified && audit.events.length > 0 && <section className="reviewer-audit-panel"><h2>Recent role changes</h2>{audit.events.slice(-10).reverse().map(event => <div className="reviewer-audit-row" key={event.event_sha256}><div><strong>{event.new_roles.length ? event.new_roles.join(", ") : "All reviewer roles revoked"}</strong><span>Account {event.target_subject} · changed by {event.actor_subject}</span><span>{new Date(event.changed_at_utc).toLocaleString()}</span></div><code>{event.event_sha256.slice(0, 16)}…</code></div>)}</section>}
    {notice && <div className="reviewer-admin-success" role="status">{notice}</div>}
    <label className="reviewer-admin-search">Filter accounts<input value={search} onChange={event => setSearch(event.target.value)} placeholder="Search by email or account ID"/></label>
    {busy && <p role="status" aria-live="polite">Loading accounts and role audit…</p>}
    {!busy && filtered.length === 0 && <p>No accounts on this page match the filter.</p>}
    <div className="reviewer-account-list" aria-busy={busy}>
      {filtered.map(account => <article className="reviewer-account-card" key={account.user_id}>
        <div className="reviewer-account-head"><UserRoundCog size={19}/><div><strong>{account.email ?? "No email address"}</strong><span>{account.user_id}</span></div><span className={account.disabled ? "reviewer-state reviewer-state--disabled" : "reviewer-state"}>{account.disabled ? "Suspended" : "Account listed"}</span></div>
        <div className="reviewer-role-options">
          <label><input type="checkbox" checked={(selected[account.user_id] ?? []).includes("artifact_reviewer")} onChange={event => setSelected(current => ({ ...current, [account.user_id]: event.target.checked ? [...(current[account.user_id] ?? []).filter(role => role !== "artifact_reviewer"), "artifact_reviewer"] : (current[account.user_id] ?? []).filter(role => role !== "artifact_reviewer") }))}/> Artifact reviewer</label>
          <label><input type="checkbox" checked={(selected[account.user_id] ?? []).includes("artifact_approver")} onChange={event => setSelected(current => ({ ...current, [account.user_id]: event.target.checked ? [...(current[account.user_id] ?? []).filter(role => role !== "artifact_approver"), "artifact_approver"] : (current[account.user_id] ?? []).filter(role => role !== "artifact_approver") }))}/> Artifact approver</label>
        </div>
        <div className="reviewer-account-foot"><span>Current roles: {account.roles.length ? account.roles.join(", ") : "None"}</span><button type="button" disabled={!audit?.verified || busy || saving === account.user_id || JSON.stringify([...(selected[account.user_id] ?? [])].sort()) === JSON.stringify(account.roles.filter(role => role !== "platform_admin"))} onClick={() => void save(account)}>{saving === account.user_id ? "Saving…" : "Save roles"}</button></div>
        <div className="account-state-controls">
          <div><strong>Account status</strong><span className={account.disabled ? "reviewer-state reviewer-state--disabled" : "reviewer-state"}>{account.disabled ? "Suspended / restricted" : "Active"}</span></div>
          <label>Reason for {account.disabled ? "reinstatement" : "suspension"}<textarea rows={2} minLength={10} maxLength={2000} value={stateReason[account.user_id] ?? ""} onChange={event => setStateReason(current => ({ ...current, [account.user_id]: event.target.value }))} placeholder="Provide at least 10 characters"/></label>
          {!account.disabled && account.roles.length === 0 && <span className="account-state-hint">This account has no governed administrator roles and is not eligible for suspension through this workspace.</span>}
          <button type="button" className={account.disabled ? "account-reinstate-button" : "account-suspend-button"} disabled={stateAction === account.user_id || (stateReason[account.user_id] ?? "").trim().length < 10 || (!account.disabled && account.roles.length === 0)} onClick={() => void changeAccountState(account, account.disabled ? "reinstate" : "suspend")}>{stateAction === account.user_id ? "Updating…" : account.disabled ? "Reinstate account" : "Suspend account"}</button>
        </div>
      </article>)}
    </div>
    <nav className="reviewer-pagination" aria-label="Administrator account pages">
      <span>Page {pagination.page} · {pagination.returned} accounts on this page</span>
      <div>
        <button type="button" onClick={() => setPage(pagination.previous_page ?? 1)} disabled={busy || page <= 1}>Previous</button>
        <button type="button" onClick={() => setPage(pagination.next_page ?? page)} disabled={busy || !pagination.has_more}>Next</button>
      </div>
    </nav>
    <p className="reviewer-pagination-note">Search filters the current page. Move between pages to search the full administrator directory.</p>
  </section>;
}
