import { authenticatedFetch } from "./auth/authenticatedFetch";
import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { AlertCircle, Clock3, FilePlus2, History, RefreshCw, ShieldCheck } from "lucide-react";

type DecisionRecord = {
  decision_id: string;
  title: string;
  question: string;
  status: string;
  geography: { analysis_unit: string; boundary_dataset_id: string; boundary_version: string };
  options: { option_id: string; description: string; disposition: string; reason?: string }[];
  evidence_links: { evidence_id: string; source_version: string; limitations: string[] }[];
  data_links: { dataset_id: string; version: string; validation_status: string }[];
  assumptions: { assumption_id: string; description: string; origin: string; validation_status: string; owner: string }[];
  method: { description: string; version: string; parameters: Record<string, unknown> };
  constraints: { constraint: string; status: string }[];
  equity_assessment: { status: string; assessment_id: string; unresolved_impacts: string[] };
  uncertainty: string[];
  missing_data: string[];
  exclusions: { item: string; reason: string }[];
  review: { reviewer: string; review_date?: string; comments: string; unresolved_conditions: string[] };
  decision: { outcome: string; decision_maker: string; rationale: string; conditions: string[] };
  monitoring: { indicator: string; owner: string; cadence: string; review_trigger: string }[];
};
type Envelope = { decision_id: string; version: number; record_hash: string; record: DecisionRecord };
type MonitoringLink = {
  plan_id: string;
  version: number;
  record_hash: string;
  manifest: { decision_id?: string | null; site_id?: string; feasibility_assessment_id?: string; boundary_version?: string; evidence_references?: string[]; decision_record_version?: number; decision_record_hash?: string; evidence_reference_snapshot?: Array<{evidence_id: string; source_version: string; decision_source_version: string; review_status: string; relevance_to_blantyre: string; linked_to_decision: boolean}> };
  assessment: { site_id?: string; indicators?: unknown[]; status?: string };
};

type AuditEquityItem = { analysis_run_id?: string; result?: { metric_id?: string; status?: string; value?: number | null } };
type AuditScenarioItem = { analysis_run_id?: string; result?: { scenario_count?: number; results?: unknown[] } };
type History = { decision_id: string; verified: boolean; events: { version: number; action: string; previous_hash: string; event_hash: string; recorded_at: string; record: DecisionRecord }[] };


function validateMonitoringLinks(value: unknown): MonitoringLink[] {
  if (!Array.isArray(value)) throw new Error("Monitoring register response must be a list.");
  const links = value.map((entry, index) => {
    if (typeof entry !== "object" || entry === null || Array.isArray(entry)) throw new Error(`Monitoring record ${index + 1} is invalid.`);
    const item = entry as Record<string, unknown>;
    const manifest = item.manifest as Record<string, unknown> | null;
    const assessment = item.assessment as Record<string, unknown> | null;
    if (typeof item.plan_id !== "string" || !item.plan_id.trim() ||
      !Number.isInteger(item.version) || (item.version as number) < 1 ||
      typeof item.record_hash !== "string" || !/^[a-f0-9]{64}$/i.test(item.record_hash) ||
      !manifest || manifest.plan_id !== item.plan_id || !assessment ||
      assessment.plan_id !== item.plan_id || !Array.isArray(assessment.indicators) ||
      typeof manifest.intervention_id !== "string" || !manifest.intervention_id.trim() ||
      typeof manifest.site_id !== "string" || !manifest.site_id.trim() ||
      typeof manifest.geography !== "string" || !manifest.geography.trim() ||
      typeof manifest.boundary_version !== "string" || !manifest.boundary_version.trim() ||
      typeof manifest.feasibility_assessment_id !== "string" || !manifest.feasibility_assessment_id.trim() ||
      !Array.isArray(manifest.evidence_references) ||
      !manifest.evidence_references.every(reference => typeof reference === "string" && reference.trim()) ||
      (manifest.decision_id !== null && manifest.decision_id !== undefined && typeof manifest.decision_id !== "string")) {
      throw new Error(`Monitoring record ${index + 1} has invalid identity or cross-reference metadata.`);
    }
    if (new Set(manifest.evidence_references as string[]).size !== (manifest.evidence_references as string[]).length) {
      throw new Error(`Monitoring record ${index + 1} contains duplicate evidence references.`);
    }

    const hasDecisionVersion = manifest.decision_record_version !== undefined;
    const hasDecisionHash = manifest.decision_record_hash !== undefined;
    if (hasDecisionVersion !== hasDecisionHash ||
      (hasDecisionVersion && (!Number.isInteger(manifest.decision_record_version) ||
        (manifest.decision_record_version as number) < 1 ||
        typeof manifest.decision_record_hash !== "string" ||
        !/^[a-f0-9]{64}$/i.test(manifest.decision_record_hash)))) {
      throw new Error(`Monitoring record ${index + 1} has an invalid pinned decision reference.`);
    }
    if (manifest.evidence_reference_snapshot !== undefined) {
      if (!Array.isArray(manifest.evidence_reference_snapshot)) throw new Error(`Monitoring record ${index + 1} has an invalid evidence snapshot.`);
      const snapshotIds = manifest.evidence_reference_snapshot.map((entry, snapshotIndex) => {
        if (typeof entry !== "object" || entry === null || Array.isArray(entry)) throw new Error(`Monitoring evidence snapshot ${snapshotIndex + 1} is invalid.`);
        const snapshot = entry as Record<string, unknown>;
        if (typeof snapshot.evidence_id !== "string" ||
          !(manifest.evidence_references as string[]).includes(snapshot.evidence_id) ||
          typeof snapshot.source_version !== "string" || !snapshot.source_version.trim() ||
          typeof snapshot.decision_source_version !== "string" || !snapshot.decision_source_version.trim() ||
          !["unreviewed", "screened", "appraised", "excluded"].includes(String(snapshot.review_status)) ||
          !["direct", "contextual", "uncertain", "not_assessed"].includes(String(snapshot.relevance_to_blantyre)) ||
          typeof snapshot.linked_to_decision !== "boolean") throw new Error(`Monitoring evidence snapshot ${snapshotIndex + 1} has invalid fields.`);
        return snapshot.evidence_id;
      });
      if (new Set(snapshotIds).size !== snapshotIds.length ||
        (snapshotIds.length > 0 && !hasDecisionVersion)) throw new Error(`Monitoring record ${index + 1} has unpinned or duplicate evidence snapshots.`);
    }
    return item as unknown as MonitoringLink;
  });
  if (new Set(links.map(item => item.plan_id)).size !== links.length) throw new Error("Monitoring register contains duplicate plan IDs.");
  return links;
}

function validateDecisionEnvelope(value: unknown): Envelope {
  if (typeof value !== "object" || value === null) {
    throw new Error("The decision register returned an invalid record.");
  }
  const envelope = value as Record<string, unknown>;
  if (
    typeof envelope.decision_id !== "string" || !envelope.decision_id.trim() ||
    !Number.isInteger(envelope.version) || (envelope.version as number) < 1 ||
    typeof envelope.record_hash !== "string" || !/^[a-f0-9]{64}$/i.test(envelope.record_hash) ||
    typeof envelope.record !== "object" || envelope.record === null
  ) {
    throw new Error("A decision record is missing a valid ID, version, hash or record body.");
  }
  const record = envelope.record as Record<string, unknown>;
  const geography = record.geography as Record<string, unknown> | null;
  if (
    record.decision_id !== envelope.decision_id ||
    typeof record.title !== "string" || !record.title.trim() ||
    typeof record.question !== "string" || !record.question.trim() ||
    typeof record.status !== "string" || !record.status.trim() ||
    typeof geography !== "object" || geography === null ||
    typeof geography.analysis_unit !== "string" ||
    typeof geography.boundary_dataset_id !== "string" ||
    typeof geography.boundary_version !== "string"
  ) {
    throw new Error(`Decision record ${envelope.decision_id} has inconsistent identity or required fields.`);
  }
  return envelope as unknown as Envelope;
}

function validateDecisionRegister(value: unknown): Envelope[] {
  if (!Array.isArray(value)) {
    throw new Error("The decision register response must be a list.");
  }
  const records = value.map(validateDecisionEnvelope);
  const ids = records.map(item => item.decision_id);
  if (new Set(ids).size !== ids.length) {
    throw new Error("The decision register returned duplicate decision IDs.");
  }
  return records;
}

function validateDecisionHistory(value: unknown, expectedDecisionId: string, expectedVersion?: number, expectedRecordHash?: string): History {
  if (typeof value !== "object" || value === null) {
    throw new Error("The decision history API returned an invalid response.");
  }
  const candidate = value as Record<string, unknown>;
  if (
    candidate.decision_id !== expectedDecisionId ||
    typeof candidate.verified !== "boolean" ||
    !Array.isArray(candidate.events) ||
    candidate.events.length === 0
  ) {
    throw new Error("The decision history response is missing required integrity or event data.");
  }
  const seenHashes = new Set<string>();
  let previousVersion = 0;
  let previousHash = "";
  let previousTimestamp = Number.NEGATIVE_INFINITY;
  const events = candidate.events.map((entry, index) => {
    if (typeof entry !== "object" || entry === null) {
      throw new Error(`Audit event ${index + 1} is invalid.`);
    }
    const event = entry as Record<string, unknown>;
    const timestamp = typeof event.recorded_at === "string" ? Date.parse(event.recorded_at) : Number.NaN;
    if (
      !Number.isInteger(event.version) ||
      (event.version as number) !== previousVersion + 1 ||
      typeof event.action !== "string" || !event.action.trim() ||
      typeof event.previous_hash !== "string" || event.previous_hash !== previousHash ||
      typeof event.event_hash !== "string" || !/^[a-f0-9]{64}$/i.test(event.event_hash) ||
      seenHashes.has(event.event_hash) ||
      !Number.isFinite(timestamp) || timestamp < previousTimestamp ||
      typeof event.record !== "object" || event.record === null ||
      (event.record as Record<string, unknown>).decision_id !== expectedDecisionId
    ) {
      throw new Error(`Audit event ${index + 1} has invalid, duplicated or out-of-order history data.`);
    }
    previousVersion = event.version as number;
    previousHash = event.event_hash as string;
    previousTimestamp = timestamp;
    seenHashes.add(event.event_hash);
    return event as unknown as History["events"][number];
  });
  if (expectedVersion !== undefined && previousVersion !== expectedVersion) {
    throw new Error("Decision history does not end at the current register version.");
  }
  if (expectedRecordHash !== undefined && previousHash !== expectedRecordHash) {
    throw new Error("Decision history final hash does not match the current register snapshot.");
  }
  return {
    decision_id: expectedDecisionId,
    verified: candidate.verified,
    events,
  };
}

function getAuditAttachments(record: DecisionRecord) {
  const parameters = record.method.parameters;
  const rawScenario = parameters.scenario_sensitivity;
  const scenario = typeof rawScenario === "object" && rawScenario !== null
    ? rawScenario as AuditScenarioItem
    : null;
  const rawEquity = parameters.equity_assessments;
  const equity = Array.isArray(rawEquity) ? rawEquity as AuditEquityItem[] : [];
  return { scenario, equity };
}

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

async function apiFailureMessage(response: Response, fallback: string): Promise<string> {
  try {
    const payload = await response.json() as unknown;
    if (typeof payload === "object" && payload !== null && !Array.isArray(payload)) {
      const detail = (payload as Record<string, unknown>).detail;
      if (typeof detail === "string") return detail;
    }
  } catch {
    // Keep the fallback when the server returns a non-JSON error.
  }
  return fallback;
}


function makeRecord(title: string, question: string, unit: string, boundaryId: string, boundaryVersion: string): DecisionRecord {
  const id = `DEC-${crypto.randomUUID()}`;
  return {
    decision_id: id,
    title,
    question,
    status: "proposed",
    geography: { analysis_unit: unit, boundary_dataset_id: boundaryId, boundary_version: boundaryVersion },
    options: [],
    evidence_links: [],
    data_links: [],
    assumptions: [],
    method: { description: "Method to be declared before alternatives are compared.", version: "1.0.0", parameters: {} },
    constraints: [],
    equity_assessment: { status: "not_assessed", assessment_id: "", unresolved_impacts: ["Equity assessment pending"] },
    uncertainty: ["Uncertainty assessment pending"],
    missing_data: ["Evidence and data links have not yet been added"],
    exclusions: [],
    review: { reviewer: "", comments: "", unresolved_conditions: [] },
    decision: { outcome: "pending", decision_maker: "", rationale: "", conditions: [] },
    monitoring: [],
  };
}

export default function DecisionLogWorkbench() {
  const [records, setRecords] = useState<Envelope[]>([]);
  const [monitoringLinks, setMonitoringLinks] = useState<MonitoringLink[]>([]);
  const [monitoringLinksError, setMonitoringLinksError] = useState("");
  const [monitoringLinksLoading, setMonitoringLinksLoading] = useState(false);
  const recordsRequestId = useRef(0);
  const monitoringLinksRequestId = useRef(0);
  const recordsController = useRef<AbortController | null>(null);
  const monitoringLinksController = useRef<AbortController | null>(null);
  const historyController = useRef<AbortController | null>(null);
  const [title, setTitle] = useState("");
  const [question, setQuestion] = useState("");
  const [unit, setUnit] = useState("Blantyre planning area");
  const [boundaryId, setBoundaryId] = useState("");
  const [boundaryVersion, setBoundaryVersion] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const [history, setHistory] = useState<History | null>(null);
  const [historyLoading, setHistoryLoading] = useState(false);
  const historyRequestId = useRef(0);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const createInFlight = useRef(false);
  const [recordSearch, setRecordSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");

  const loadRecords = useCallback(async () => {
    historyRequestId.current += 1;
    historyController.current?.abort();
    historyController.current = null;
    setHistory(null);
    setHistoryLoading(false);
    recordsController.current?.abort();
    const controller = new AbortController();
    recordsController.current = controller;
    const requestId = ++recordsRequestId.current;
    setLoading(true);
    setError("");
    try {
      const response = await authenticatedFetch(`${API_BASE}/api/v1/decisions`, { signal: controller.signal });
      if (!response.ok) throw new Error(await apiFailureMessage(response, "Decision register is unavailable."));
      const body = await response.json() as unknown;
      const loadedRecords = validateDecisionRegister(body);
      if (requestId === recordsRequestId.current) setRecords(loadedRecords);
    } catch (caught) {
      if (!controller.signal.aborted && requestId === recordsRequestId.current) {
        setError(caught instanceof Error ? caught.message : "Unable to load decision records.");
      }
    } finally {
      if (recordsController.current === controller) recordsController.current = null;
      if (requestId === recordsRequestId.current) setLoading(false);
    }
  }, []);

  const loadMonitoringLinks = useCallback(async () => {
    monitoringLinksController.current?.abort();
    const controller = new AbortController();
    monitoringLinksController.current = controller;
    const requestId = ++monitoringLinksRequestId.current;
    setMonitoringLinksLoading(true);
    setMonitoringLinksError("");
    setMonitoringLinks([]);
    try {
      const response = await authenticatedFetch(`${API_BASE}/api/v1/monitoring-plans`, { signal: controller.signal });
      if (!response.ok) throw new Error(await apiFailureMessage(response, `Monitoring register unavailable (HTTP ${response.status}).`));
      const loadedLinks = validateMonitoringLinks(await response.json() as unknown);
      if (requestId === monitoringLinksRequestId.current) setMonitoringLinks(loadedLinks);
    } catch (reason) {
      if (!controller.signal.aborted && requestId === monitoringLinksRequestId.current) {
        setMonitoringLinks([]);
        setMonitoringLinksError(reason instanceof Error ? reason.message : "Monitoring links unavailable.");
      }
    } finally {
      if (monitoringLinksController.current === controller) monitoringLinksController.current = null;
      if (requestId === monitoringLinksRequestId.current) setMonitoringLinksLoading(false);
    }
  }, []);

  useEffect(() => { void loadMonitoringLinks(); }, [loadMonitoringLinks]);

  useEffect(() => { void loadRecords(); }, [loadRecords]);

  useEffect(() => () => {
    recordsRequestId.current += 1;
    monitoringLinksRequestId.current += 1;
    historyRequestId.current += 1;
    recordsController.current?.abort();
    monitoringLinksController.current?.abort();
    historyController.current?.abort();
  }, []);

  const filteredRecords = records.filter(item => {
    const query = recordSearch.trim().toLowerCase();
    const matchesQuery = !query || [
      item.decision_id, item.record.title, item.record.question,
      item.record.geography.analysis_unit, item.record.geography.boundary_dataset_id,
      item.record.status,
    ].some(value => value.toLowerCase().includes(query));
    return matchesQuery && (statusFilter === "all" || item.record.status === statusFilter);
  });

  function exportRegister(format: "csv" | "json") {
    const exportedAt = new Date().toISOString();
    const monitoringRegisterStatus = monitoringLinksLoading
      ? "loading"
      : monitoringLinksError
        ? "unavailable"
        : "loaded";
    const linkedRows = records.flatMap(item => {
      const links = monitoringLinks.filter(link => link.manifest.decision_id === item.decision_id);
      return (links.length ? links : [null]).map(link => ({item, link}));
    });
    const limitations = [
      "Monitoring links are current cross-register lookups, not reciprocal immutable audit events.",
      "A monitoring plan's pinned decision version and hash identify the version recorded when the plan was saved; a mismatch does not rewrite the historical plan.",
      "Feasibility assessment IDs are operator-supplied references. They do not prove a versioned or approved feasibility assessment exists.",
      "Evidence references and version matches do not establish source authenticity, scientific validity or intervention effectiveness.",
      "The export does not authenticate users or establish decision authority."
    ];
    if (format === "json") {
      const payload = {
        export_type: "decision_register_with_monitoring_links",
        exported_at: exportedAt,
        monitoring_register_status: monitoringRegisterStatus,
        decisions: records.map(item => ({
          ...item,
          monitoring_plans: monitoringLinks.filter(link => link.manifest.decision_id === item.decision_id).map(link => ({
            plan_id: link.plan_id,
            version: link.version,
            record_hash: link.record_hash,
            site_id: link.manifest.site_id ?? null,
            feasibility_assessment_id: link.manifest.feasibility_assessment_id ?? null,
            boundary_version: link.manifest.boundary_version ?? null,
            boundary_matches_decision: link.manifest.boundary_version === item.record.geography.boundary_version,
            evidence_references: link.manifest.evidence_references ?? [],
            evidence_version_conflict_count: link.manifest.evidence_reference_snapshot?.filter(snapshot => snapshot.source_version !== snapshot.decision_source_version).length ?? 0,
            decision_pin: link.manifest.decision_record_version ? {
              version: link.manifest.decision_record_version,
              record_hash: link.manifest.decision_record_hash ?? null,
              matches_current: link.manifest.decision_record_version === item.version && link.manifest.decision_record_hash === item.record_hash
            } : null
          }))
        })),
        limitations
      };
      const blob = new Blob([JSON.stringify(payload, null, 2)], {type: "application/json"});
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "urban-heat-decision-register-with-monitoring-links.json";
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      return;
    }

    const columns = [
      "decision_id", "decision_version", "decision_record_hash", "title", "question", "status",
      "analysis_unit", "boundary_dataset_id", "decision_boundary_version", "monitoring_link_status",
      "monitoring_plan_id", "monitoring_plan_version", "monitoring_record_hash", "site_id",
      "monitoring_boundary_version", "boundary_matches_decision", "feasibility_assessment_id",
      "evidence_references", "evidence_version_conflict_count", "pinned_decision_version",
      "pinned_decision_hash", "pinned_decision_matches_current"
    ];
    const quote = (value: unknown) => {
      let text = value === null || value === undefined ? "" : String(value);
      if (typeof value === "string" && /^[\s]*[=+\-@]/.test(text)) text = "'" + text;
      return '"' + text.replace(/"/g, '""') + '"';
    };
    const rows = linkedRows.map(({item, link}) => [
      item.decision_id, item.version, item.record_hash, item.record.title, item.record.question,
      item.record.status, item.record.geography.analysis_unit, item.record.geography.boundary_dataset_id,
      item.record.geography.boundary_version, monitoringRegisterStatus,
      link?.plan_id ?? "", link?.version ?? "", link?.record_hash ?? "", link?.manifest.site_id ?? "",
      link?.manifest.boundary_version ?? "",
      link ? link.manifest.boundary_version === item.record.geography.boundary_version : "",
      link?.manifest.feasibility_assessment_id ?? "",
      link?.manifest.evidence_references?.join(" | ") ?? "",
      link?.manifest.evidence_reference_snapshot?.filter(snapshot => snapshot.source_version !== snapshot.decision_source_version).length ?? "",
      link?.manifest.decision_record_version ?? "", link?.manifest.decision_record_hash ?? "",
      link ? Boolean(link.manifest.decision_record_version &&
        link.manifest.decision_record_version === item.version &&
        link.manifest.decision_record_hash === item.record_hash) : ""
    ]);
    const csv = [columns, ...rows].map(row => row.map(quote).join(",")).join("\r\n");
    const blob = new Blob(["\uFEFF", csv], {type: "text/csv;charset=utf-8"});
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = "urban-heat-decision-register-with-monitoring-links.csv";
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  async function createRecord(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (createInFlight.current) return;
    createInFlight.current = true;
    setSaving(true);
    setError("");
    try {
      const response = await authenticatedFetch(`${API_BASE}/api/v1/decisions`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ record: makeRecord(title.trim(), question.trim(), unit.trim(), boundaryId.trim(), boundaryVersion.trim()) }),
      });
      const result = await response.json() as unknown;
      if (!response.ok) {
        const detail = typeof result === "object" && result !== null
          ? (result as { detail?: string }).detail
          : undefined;
        throw new Error(typeof detail === "string" ? detail : "Decision record creation failed.");
      }
      const created = validateDecisionEnvelope(result);
      setTitle("");
      setQuestion("");
      await loadRecords();
      setSelected(created.decision_id);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to create decision record.");
    } finally {
      createInFlight.current = false;
      setSaving(false);
    }
  }

  async function viewHistory(decisionId: string) {
    historyController.current?.abort();
    const controller = new AbortController();
    historyController.current = controller;
    const requestId = ++historyRequestId.current;
    setSelected(decisionId);
    setHistory(null);
    setHistoryLoading(true);
    setError("");
    try {
      const response = await authenticatedFetch(`${API_BASE}/api/v1/decisions/${encodeURIComponent(decisionId)}/history`, { signal: controller.signal });
      if (!response.ok) throw new Error(await apiFailureMessage(response, "Decision history is unavailable."));
      const body = await response.json() as unknown;
      const currentEnvelope = records.find(item => item.decision_id === decisionId);
      const loadedHistory = validateDecisionHistory(body, decisionId, currentEnvelope?.version, currentEnvelope?.record_hash);
      if (requestId === historyRequestId.current) setHistory(loadedHistory);
    } catch (caught) {
      if (!controller.signal.aborted && requestId === historyRequestId.current) {
        setError(caught instanceof Error ? caught.message : "Unable to load decision history.");
      }
    } finally {
      if (historyController.current === controller) historyController.current = null;
      if (requestId === historyRequestId.current) setHistoryLoading(false);
    }
  }

  function downloadHistory(format: "json" | "csv") {
    if (!history) return;
    const payload = {
      export_type: "decision_audit_history",
      exported_at: new Date().toISOString(),
      decision_id: history.decision_id,
      hash_chain_verified: history.verified,
      verification_scope: "API-reported hash-chain verification at export time",
      events: history.events,
      limitations: [
        "A verified hash chain establishes record integrity, not author identity or factual accuracy.",
        "Export does not independently authenticate evidence sources or decision authority.",
        "Do not treat a proposed or reviewed record as an approved policy decision."
      ]
    };
    let content: string;
    let mime: string;
    let extension: string;
    if (format === "json") {
      content = JSON.stringify(payload, null, 2);
      mime = "application/json";
      extension = "json";
    } else {
      const columns = ["decision_id", "version", "action", "recorded_at", "status", "title", "event_hash", "hash_chain_verified"];
      const quote = (value: unknown) => {
        let text = value === null || value === undefined ? "" : String(value);
        // Prevent spreadsheet applications from evaluating user-controlled text as formulas.
        if (typeof value === "string" && /^[\s]*[=+\-@]/.test(text)) text = `'${text}`;
        return '"' + text.replace(/"/g, '""') + '"';
      };
      const rows = history.events.map(event => [
        history.decision_id, event.version, event.action, event.recorded_at,
        event.record.status, event.record.title, event.event_hash, history.verified
      ]);
      content = [columns, ...rows].map(row => row.map(quote).join(",")).join("\r\n");
      mime = "text/csv;charset=utf-8";
      extension = "csv";
    }
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `${history.decision_id.toLowerCase()}-audit-history.${extension}`;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return <div className="decision-workbench" aria-busy={loading || saving || historyLoading || monitoringLinksLoading}>
    <div className="decision-intro"><div><h2>Decision register</h2><p>Record the question, geography, evidence and review trail for each planning choice.</p></div><button type="button" className="decision-refresh" onClick={() => void loadRecords()} disabled={loading}><RefreshCw size={14}/> Refresh</button></div>
    <div className="decision-warning"><ShieldCheck size={16}/><span>Records are versioned and auditable. All signed-in project accounts currently share the same planning records. Planning roles, organisation-level separation and record ownership are not yet implemented. Do not enter personal or confidential information.</span></div>
    <form className="decision-create-form" onSubmit={createRecord} aria-busy={saving}>
      <fieldset className="decision-create-fieldset" disabled={saving}>
      <h3><FilePlus2 size={15}/> Create a proposed decision</h3>
      <label className="decision-field"><span>Decision title</span><input required maxLength={180} value={title} onChange={event => setTitle(event.target.value)} placeholder="e.g. Appraise shaded public waiting areas"/></label>
      <label className="decision-field"><span>Decision question</span><textarea required maxLength={1000} rows={2} value={question} onChange={event => setQuestion(event.target.value)} placeholder="What planning question needs a documented answer?"/></label>
      <div className="decision-fields">
        <label className="decision-field"><span>Analysis unit</span><input required value={unit} onChange={event => setUnit(event.target.value)}/></label>
        <label className="decision-field"><span>Boundary dataset ID</span><input required value={boundaryId} onChange={event => setBoundaryId(event.target.value)} placeholder="Enter registered dataset ID"/></label>
        <label className="decision-field"><span>Boundary version</span><input required value={boundaryVersion} onChange={event => setBoundaryVersion(event.target.value)} placeholder="Enter exact source version"/></label>
      </div>
      <div className="decision-create-footer"><span>New records start as proposed. No approval is implied.</span><button type="submit" disabled={saving}>{saving ? "Saving…" : "Create decision record"}</button></div>
      </fieldset>
    </form>
    {error && <div className="decision-error" role="alert"><AlertCircle size={15}/>{error}</div>}
    <section className="decision-list-section">
      <div className="decision-list-heading"><div><h3>Recorded decisions</h3><p>{error ? "Register data unavailable. Refresh after the API recovers." : `${filteredRecords.length} of ${records.length} records shown`}</p></div><div className="decision-history-actions"><button type="button" className="decision-refresh" onClick={() => void loadMonitoringLinks()} disabled={monitoringLinksLoading}>{monitoringLinksLoading ? "Refreshing links…" : "Refresh links"}</button>{!error && records.length > 0 && <><button type="button" className="decision-refresh" onClick={() => exportRegister("csv")}>Export linked CSV</button><button type="button" className="decision-refresh" onClick={() => exportRegister("json")}>Export linked JSON</button></>}<span className="decision-count">{records.length}</span></div></div>
      {!error && records.length > 0 && <div className="decision-fields">
        <label className="decision-field"><span>Search records</span><input type="search" value={recordSearch} onChange={event => setRecordSearch(event.target.value)} placeholder="Search title, ID, geography or question"/></label>
        <label className="decision-field"><span>Filter by status</span><select value={statusFilter} onChange={event => setStatusFilter(event.target.value)}><option value="all">All statuses</option>{Array.from(new Set(records.map(item => item.record.status))).sort().map(status => <option key={status} value={status}>{status.replace(/_/g, " ")}</option>)}</select></label>
      </div>}
      {loading && <p className="decision-empty">Loading decision register…</p>}
      {!loading && !error && records.length === 0 && <div className="decision-empty"><Clock3 size={20}/><strong>No decision records yet</strong><span>Create a proposed record to start an auditable review trail.</span></div>}
      {!loading && !error && records.length > 0 && filteredRecords.length === 0 && <div className="decision-empty">No records match the current search and status filter.</div>}
      <div className="decision-record-list" aria-busy={loading}>{filteredRecords.map(item => <article className={selected === item.decision_id ? "decision-record decision-record--active" : "decision-record"} key={item.decision_id}>
        <div className="decision-record-main"><span>{item.decision_id} · VERSION {item.version}</span><strong>{item.record.title}</strong><p>{item.record.question}</p><small>{item.record.geography.analysis_unit} · {item.record.status.replace(/_/g, " ")}</small>
          {monitoringLinks.filter(link => link.manifest.decision_id === item.decision_id).length > 0 && <div className="decision-monitoring-links">
            <b>Linked monitoring plans</b>
            {monitoringLinks.filter(link => link.manifest.decision_id === item.decision_id).map(link => <span key={link.plan_id}>
              {link.plan_id} · v{link.version} · {link.manifest.site_id} · {link.assessment.indicators?.length ?? 0} indicators
              <small>Boundary {link.manifest.boundary_version === item.record.geography.boundary_version ? "matches decision" : `differs from decision (${link.manifest.boundary_version})`} · feasibility ref {link.manifest.feasibility_assessment_id} (operator-supplied) · {link.manifest.evidence_references?.length ?? 0} evidence refs · {link.manifest.evidence_reference_snapshot?.filter(snapshot => snapshot.source_version !== snapshot.decision_source_version).length ?? 0} evidence version conflicts · {link.manifest.evidence_reference_snapshot?.filter(snapshot => snapshot.review_status !== "appraised").length ?? 0} matched sources not appraised · {link.manifest.decision_record_version ? `decision snapshot v${link.manifest.decision_record_version}${link.manifest.decision_record_version === item.version && link.manifest.decision_record_hash === item.record_hash ? " · matches current" : ` · current v${item.version}`}` : "decision version not pinned"} · SHA-256 {link.record_hash.slice(0, 12)}…</small>
            </span>)}
          </div>}
        </div>
        <button type="button" onClick={() => void viewHistory(item.decision_id)}><History size={14}/> Audit history</button>
      </article>)}</div>
      {monitoringLinksLoading && <p className="decision-empty" role="status" aria-live="polite">Loading linked monitoring plans…</p>}
      {monitoringLinksError && <p className="decision-empty" role="alert">Monitoring cross-links unavailable: {monitoringLinksError}</p>}
    </section>
    {historyLoading && <p className="decision-empty" role="status" aria-live="polite">Loading audit history…</p>}
    {history && <section className="decision-history">
      <div className="decision-list-heading"><div><h3>Audit history · {history.decision_id}</h3><p>Append-only version events and integrity check.</p></div><div className="decision-history-actions"><button type="button" className="decision-refresh" onClick={() => downloadHistory("csv")}>Export CSV</button><button type="button" className="decision-refresh" onClick={() => downloadHistory("json")}>Export JSON</button><span className={history.verified ? "decision-verified" : "decision-unverified"}>{history.verified ? "Chain verified" : "Verification failed"}</span></div></div>
      {history.events.map(event => {
        const attachments = getAuditAttachments(event.record);
        return <article className="decision-event" key={event.version}>
          <span>VERSION {event.version} · {event.action.toUpperCase()}</span>
          <strong>{event.record.status.replace(/_/g, " ")}</strong>
          <small>{new Date(event.recorded_at).toLocaleString()}</small>
          {attachments.scenario && <div className="decision-event-attachment"><b>Scenario sensitivity</b><span>{attachments.scenario.result?.scenario_count ?? "?"} scenarios · {attachments.scenario.result?.results?.length ?? 0} options · {attachments.scenario.analysis_run_id ?? "run ID unavailable"}</span></div>}
          {attachments.equity.map((item, index) => <div className="decision-event-attachment" key={item.analysis_run_id ?? index}><b>Equity assessment · {item.result?.metric_id ?? "metric"}</b><span>{item.result?.status?.replace(/_/g, " ") ?? "status unavailable"} · {item.analysis_run_id ?? "run ID unavailable"}</span></div>)}
          <code>{event.event_hash}</code>
        </article>;
      })}
    </section>}
  </div>;
}
