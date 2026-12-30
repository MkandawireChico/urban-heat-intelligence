import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, RefreshCw } from "lucide-react";
import { useAuth } from "./auth/AuthContext";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";
type AuditEvent = {
  event_id: number; chain_position: number; event_uuid: string; occurred_at: string;
  actor_subject: string; actor_email?: string | null; action: string;
  target_subject?: string | null; target_email?: string | null; outcome: string;
  reason?: string | null; request_id?: string | null; details?: Record<string, unknown>;
  previous_event_hash?: string | null; event_hash: string; calculated_event_hash: string;
};
type AuditPage = { verified: boolean; events: AuditEvent[]; next_before_event_id: number | null; chain_head?: { last_chain_position: number; last_event_hash: string } | null; verification_scope: string; returned: number; limit: number };

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isNullableString(value: unknown): boolean {
  return value === null || typeof value === "string";
}

function validateAuditPage(value: unknown): AuditPage {
  if (!isRecord(value)) throw new Error("The audit API returned an invalid page.");
  const page = value;
  if (
    typeof page.verified !== "boolean" ||
    !Array.isArray(page.events) ||
    !Number.isInteger(page.returned) || (page.returned as number) < 0 ||
    page.returned !== page.events.length ||
    !Number.isInteger(page.limit) || (page.limit as number) < 1 || (page.limit as number) > 500 ||
    page.events.length > (page.limit as number) ||
    (page.next_before_event_id !== null && (!Number.isInteger(page.next_before_event_id) || (page.next_before_event_id as number) < 1)) ||
    typeof page.verification_scope !== "string" || !page.verification_scope.trim()
  ) throw new Error("The audit API returned invalid page metadata.");

  const events = page.events.map((value, index): AuditEvent => {
    if (!isRecord(value)) throw new Error(`Audit event ${index + 1} is invalid.`);
    const event = value;
    if (
      !Number.isInteger(event.event_id) || (event.event_id as number) < 1 ||
      !Number.isInteger(event.chain_position) || (event.chain_position as number) < 1 ||
      typeof event.event_uuid !== "string" || !event.event_uuid.trim() ||
      typeof event.occurred_at !== "string" || !Number.isFinite(Date.parse(event.occurred_at)) ||
      typeof event.actor_subject !== "string" || !event.actor_subject.trim() ||
      !isNullableString(event.actor_email) ||
      typeof event.action !== "string" || !event.action.trim() ||
      !isNullableString(event.target_subject) ||
      !isNullableString(event.target_email) ||
      !["succeeded", "rejected", "failed"].includes(String(event.outcome)) ||
      !isNullableString(event.reason) ||
      !isNullableString(event.request_id) ||
      !isRecord(event.details) ||
      !isNullableString(event.previous_event_hash) ||
      (event.previous_event_hash !== null && !/^[a-f0-9]{64}$/i.test(event.previous_event_hash as string)) ||
      typeof event.event_hash !== "string" || !/^[a-f0-9]{64}$/i.test(event.event_hash) ||
      typeof event.calculated_event_hash !== "string" || !/^[a-f0-9]{64}$/i.test(event.calculated_event_hash)
    ) throw new Error(`Audit event ${index + 1} has invalid identity, metadata or hash fields.`);
    return event as unknown as AuditEvent;
  });

  if (events.some((event, index) => index > 0 && (
    event.event_id <= events[index - 1].event_id ||
    event.chain_position <= events[index - 1].chain_position
  ))) throw new Error("Audit events are not in ascending chain order.");
  if (page.next_before_event_id !== null && (
    events.length === 0 || page.next_before_event_id !== events[0].event_id
  )) throw new Error("Audit pagination cursor does not match the oldest event on the page.");

  let chainHead: AuditPage["chain_head"] = null;
  if (page.chain_head !== null && page.chain_head !== undefined) {
    if (
      !isRecord(page.chain_head) ||
      !Number.isInteger(page.chain_head.last_chain_position) ||
      (page.chain_head.last_chain_position as number) < 1 ||
      typeof page.chain_head.last_event_hash !== "string" ||
      !/^[a-f0-9]{64}$/i.test(page.chain_head.last_event_hash)
    ) throw new Error("The audit chain-head metadata is invalid.");
    chainHead = {
      last_chain_position: page.chain_head.last_chain_position as number,
      last_event_hash: page.chain_head.last_event_hash,
    };
  }
  return {
    verified: page.verified,
    events,
    next_before_event_id: page.next_before_event_id as number | null,
    chain_head: chainHead,
    verification_scope: page.verification_scope,
    returned: page.returned as number,
    limit: page.limit as number,
  };
}

export default function AdminAuditWorkspace() {
  const { session, isPlatformAdmin } = useAuth();
  const [page, setPage] = useState<AuditPage | null>(null);
  const [cursor, setCursor] = useState<number | null>(null);
  const [history, setHistory] = useState<Array<number | null>>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [search, setSearch] = useState("");
  const [outcome, setOutcome] = useState("all");
  const [action, setAction] = useState("all");
  const [selected, setSelected] = useState<AuditEvent | null>(null);
  const detailCloseRef = useRef<HTMLButtonElement>(null);
  const detailDialogRef = useRef<HTMLDivElement>(null);
  const returnFocusRef = useRef<HTMLTableRowElement | null>(null);
  const loadRequestId = useRef(0);
  const loadController = useRef<AbortController | null>(null);

  const load = useCallback(async (before: number | null) => {
    if (!session?.access_token || !isPlatformAdmin) return;
    loadController.current?.abort();
    const controller = new AbortController();
    loadController.current = controller;
    const requestId = ++loadRequestId.current;
    setBusy(true); setError(""); setNotice(""); setPage(null); setSelected(null);
    try {
      const params = new URLSearchParams({ limit: "100" });
      if (before !== null) params.set("before_event_id", String(before));
      const response = await fetch(API_BASE + "/api/v1/admin/audit-events?" + params.toString(), {
        headers: { Authorization: "Bearer " + session.access_token },
        signal: controller.signal,
      });
      const payload = await response.json().catch(() => null) as unknown;
      if (!response.ok) {
        const detail = isRecord(payload) && typeof payload.detail === "string" ? payload.detail : "Unable to retrieve administrator audit events.";
        throw new Error(detail);
      }
      const validatedPage = validateAuditPage(payload);
      if (requestId !== loadRequestId.current) return;
      setPage(validatedPage);
      if (!validatedPage.verified) setNotice("Integrity verification failed for this page. Treat the records as untrusted until investigated.");
    } catch (reason) { if (requestId === loadRequestId.current && !controller.signal.aborted) setError(reason instanceof Error ? reason.message : "Unable to retrieve audit events."); }
    finally { if (requestId === loadRequestId.current) { setBusy(false); loadController.current = null; } }
  }, [session?.access_token, isPlatformAdmin]);

  useEffect(() => {
    void load(cursor);
    return () => {
      loadRequestId.current += 1;
      loadController.current?.abort();
      loadController.current = null;
    };
  }, [load, cursor]);

  useEffect(() => {
    if (!selected) return;
    detailCloseRef.current?.focus();
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setSelected(null);
        window.setTimeout(() => returnFocusRef.current?.focus(), 0);
        return;
      }
      if (event.key !== "Tab") return;
      const dialog = detailDialogRef.current;
      if (!dialog) return;
      const focusable = Array.from(dialog.querySelectorAll<HTMLElement>(
        'button:not([disabled]), a[href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
      )).filter(element => element.getAttribute("aria-hidden") !== "true");
      if (!focusable.length) {
        event.preventDefault();
        return;
      }
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && (document.activeElement === first || !dialog.contains(document.activeElement))) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && (document.activeElement === last || !dialog.contains(document.activeElement))) {
        event.preventDefault();
        first.focus();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [selected]);

  const actions = useMemo(() => [...new Set((page?.events ?? []).map(event => event.action))].sort(), [page]);
  const filtered = useMemo(() => (page?.events ?? []).filter(event => {
    const text = [event.actor_subject, event.actor_email, event.action, event.target_subject, event.target_email, event.reason, event.request_id].filter(Boolean).join(" ").toLowerCase();
    return (outcome === "all" || event.outcome === outcome)
      && (action === "all" || event.action === action)
      && (!search.trim() || text.includes(search.trim().toLowerCase()));
  }), [page, outcome, action, search]);

  function nextPage() {
    if (page?.next_before_event_id) {
      setHistory(current => [...current, cursor]);
      setCursor(page.next_before_event_id);
      setSelected(null);
    }
  }
  function previousPage() {
    if (!history.length) return;
    const previous = history[history.length - 1];
    setHistory(current => current.slice(0, -1));
    setCursor(previous);
    setSelected(null);
  }

  if (!isPlatformAdmin) return <section className="reviewer-admin panel"><AlertCircle size={22}/><h2>Administrator access required</h2><p>This workspace requires the platform_admin role and verified MFA.</p></section>;

  return <section className="admin-audit" aria-busy={busy}>
    <header className="reviewer-admin-heading"><div><span className="section-eyebrow">SECURITY & ACCOUNTABILITY</span><h1>Administrator audit log</h1><p>Review administrator actions, affected accounts and audit-chain verification.</p></div><button type="button" onClick={() => void load(cursor)} disabled={busy}><RefreshCw size={15}/> Refresh</button></header>
    {error && <div className="reviewer-admin-error" role="alert"><AlertCircle size={16}/>{error}</div>}
    {notice && <div className={page?.verified ? "reviewer-admin-notice" : "reviewer-admin-error"} role="status"><AlertCircle size={16}/>{notice}</div>}
    <div className="admin-audit-summary" aria-live="polite">
      <div><span>Page integrity</span><strong className={page?.verified ? "audit-verified" : "audit-unverified"}>{page ? (page.verified ? "Verified" : "Verification failed") : "Not checked"}</strong></div>
      <div><span>Events on page</span><strong>{page?.returned ?? 0}</strong></div>
      <div><span>Chain head position</span><strong>{page?.chain_head?.last_chain_position ?? "Unavailable"}</strong></div>
      <div><span>Page size</span><strong>{page?.limit ?? 100}</strong></div>
    </div>
    <div className="admin-audit-filters">
      <input aria-label="Search current audit page" placeholder="Search actor, target, action, reason or request ID" value={search} onChange={e => setSearch(e.target.value)}/>
      <select aria-label="Filter by outcome" value={outcome} onChange={e => setOutcome(e.target.value)}><option value="all">All outcomes</option><option value="succeeded">Succeeded</option><option value="rejected">Rejected</option><option value="failed">Failed</option></select>
      <select aria-label="Filter by action" value={action} onChange={e => setAction(e.target.value)}><option value="all">All actions</option>{actions.map(value => <option key={value} value={value}>{value}</option>)}</select>
    </div>
    <div className="admin-audit-table-wrap" aria-busy={busy}><table className="admin-audit-table"><thead><tr><th>Time</th><th>Actor</th><th>Action</th><th>Target</th><th>Outcome</th><th>Chain position</th></tr></thead><tbody>
      {filtered.map(event => <tr key={event.event_uuid} ref={selected?.event_uuid === event.event_uuid ? returnFocusRef : undefined} onClick={e => { returnFocusRef.current = e.currentTarget; setSelected(event); }} tabIndex={0} aria-label={`Open audit event ${event.action} by ${event.actor_email ?? event.actor_subject}`} onKeyDown={e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); returnFocusRef.current = e.currentTarget; setSelected(event); } }}>
        <td>{new Date(event.occurred_at).toLocaleString()}</td><td>{event.actor_email ?? event.actor_subject}</td><td>{event.action}</td><td>{event.target_email ?? event.target_subject ?? "—"}</td><td><span className={"audit-outcome audit-" + event.outcome}>{event.outcome}</span></td><td>{event.chain_position}</td>
      </tr>)}
      {!busy && filtered.length === 0 && <tr><td colSpan={6}>No events match the current page filters.</td></tr>}
    </tbody></table></div>
    <div className="admin-audit-pagination"><span>Showing {filtered.length} of {page?.returned ?? 0} events on this page</span><div><button type="button" onClick={previousPage} disabled={busy || history.length === 0}>Newer events</button><button type="button" onClick={nextPage} disabled={busy || !page?.next_before_event_id}>Older events</button></div></div>
    {page && <details className="admin-audit-scope"><summary>Integrity verification scope</summary><p>{page.verification_scope}</p><p>Current page events are hash-checked. Adjacent records inside this page are chain-checked. A page beginning after the first event does not prove the integrity of omitted earlier events.</p></details>}
    {selected && <div ref={detailDialogRef} className="admin-audit-detail" role="dialog" aria-modal="true" aria-labelledby="admin-audit-detail-title"><div className="admin-audit-detail-head"><h2 id="admin-audit-detail-title">Audit event details</h2><button ref={detailCloseRef} type="button" onClick={() => { setSelected(null); window.setTimeout(() => returnFocusRef.current?.focus(), 0); }}>Close</button></div>
      <dl><dt>Event UUID</dt><dd>{selected.event_uuid}</dd><dt>Actor</dt><dd>{selected.actor_email ?? selected.actor_subject}</dd><dt>Target</dt><dd>{selected.target_email ?? selected.target_subject ?? "Not recorded"}</dd><dt>Action / outcome</dt><dd>{selected.action} / {selected.outcome}</dd><dt>Reason</dt><dd>{selected.reason ?? "Not recorded"}</dd><dt>Request ID</dt><dd>{selected.request_id ?? "Not recorded"}</dd><dt>Previous hash</dt><dd>{selected.previous_event_hash ?? "Genesis event"}</dd><dt>Stored hash</dt><dd>{selected.event_hash}</dd><dt>Calculated hash</dt><dd>{selected.calculated_event_hash}</dd></dl>
      <h3>Event details</h3><pre>{JSON.stringify(selected.details ?? {}, null, 2)}</pre>
    </div>}
  </section>;
}
