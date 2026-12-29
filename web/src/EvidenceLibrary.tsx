import { useEffect, useMemo, useState } from "react";
import { AlertCircle, BookOpen, ExternalLink, Filter, Search } from "lucide-react";

type EvidenceRecord = {
  evidence_id: string;
  title: string;
  authors: string[];
  publication_year: number | null;
  publisher: string;
  source_url: string;
  evidence_type: string;
  geography: string;
  climate_context: string;
  spatial_temporal_scope: string;
  method_summary: string;
  population_or_setting: string;
  findings_summary: string;
  limitations: string[];
  relevance_to_blantyre: "direct" | "contextual" | "uncertain" | "not_assessed";
  review_status: "unreviewed" | "screened" | "appraised" | "excluded";
  linked_decisions: string[];
  source_version: string;
  last_reviewed: string | null;
  reviewer_notes: string;
};
type EvidencePayload = {
  schema_version: string;
  status: string;
  notice: string;
  records: EvidenceRecord[];
};
const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

function validateEvidencePayload(value: unknown): EvidencePayload {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error("Evidence register returned an invalid response.");
  }
  const payload = value as Record<string, unknown>;
  if (
    typeof payload.schema_version !== "string" || !payload.schema_version.trim() ||
    payload.status !== "evidence_register" ||
    typeof payload.notice !== "string" ||
    !Array.isArray(payload.records)
  ) throw new Error("Evidence register metadata is incomplete.");

  const records = payload.records.map((entry, index) => {
    if (typeof entry !== "object" || entry === null || Array.isArray(entry)) {
      throw new Error(`Evidence record ${index + 1} is invalid.`);
    }
    const record = entry as Record<string, unknown>;
    const listFields = ["authors", "limitations", "linked_decisions"] as const;
    const textFields = [
      "evidence_id", "title", "publisher", "source_url", "evidence_type",
      "geography", "climate_context", "spatial_temporal_scope", "method_summary",
      "population_or_setting", "findings_summary", "source_version", "reviewer_notes",
    ] as const;
    if (
      textFields.some(key => typeof record[key] !== "string") ||
      listFields.some(key => !Array.isArray(record[key]) || !(record[key] as unknown[]).every(item => typeof item === "string")) ||
      (record.publication_year !== null && (!Number.isInteger(record.publication_year) || (record.publication_year as number) < 1800 || (record.publication_year as number) > 2100)) ||
      (record.last_reviewed !== null && (typeof record.last_reviewed !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(record.last_reviewed))) ||
      !["direct", "contextual", "uncertain", "not_assessed"].includes(String(record.relevance_to_blantyre)) ||
      !["unreviewed", "screened", "appraised", "excluded"].includes(String(record.review_status))
    ) throw new Error(`Evidence record ${index + 1} has invalid fields.`);
    let source: URL;
    try { source = new URL(record.source_url as string); }
    catch { throw new Error(`Evidence record ${index + 1} has an invalid source URL.`); }
    if (source.protocol !== "https:" || !source.hostname) {
      throw new Error(`Evidence record ${index + 1} source URL must use HTTPS.`);
    }
    if (
      !(record.evidence_id as string).trim() ||
      !(record.title as string).trim() ||
      (record.review_status === "appraised" && (
        typeof record.last_reviewed !== "string" ||
        typeof record.reviewer_notes !== "string" || !record.reviewer_notes.trim()
      )) ||
      (record.relevance_to_blantyre === "direct" && !String(record.geography).toLowerCase().includes("blantyre"))
    ) throw new Error(`Evidence record ${index + 1} failed its appraisal or local-relevance requirements.`);
    return record as unknown as EvidenceRecord;
  });
  if (new Set(records.map(record => record.evidence_id)).size !== records.length) {
    throw new Error("Evidence register contains duplicate evidence IDs.");
  }
  return { ...payload, records } as unknown as EvidencePayload;
}

export default function EvidenceLibrary() {
  const [payload, setPayload] = useState<EvidencePayload | null>(null);
  const [failed, setFailed] = useState(false);
  const [error, setError] = useState("");
  const [retryKey, setRetryKey] = useState(0);
  const [query, setQuery] = useState("");
  const [type, setType] = useState("all");
  const [relevance, setRelevance] = useState("all");
  const [reviewStatus, setReviewStatus] = useState("all");
  useEffect(() => {
    let active = true;
    setFailed(false);
    setError("");
    setPayload(null);
    fetch(`${API_BASE}/api/v1/evidence`)
      .then(response => { if (!response.ok) throw new Error("Evidence register request failed"); return response.json() as Promise<unknown>; })
      .then(data => { if (active) setPayload(validateEvidencePayload(data)); })
      .catch(reason => {
        if (active) {
          setFailed(true);
          setError(reason instanceof Error ? reason.message : "Evidence register validation failed.");
        }
      });
    return () => { active = false; };
  }, [retryKey]);
  const records = payload?.records ?? [];
  const types = useMemo(() => [...new Set(records.map(record => record.evidence_type))].sort(), [records]);
  const visible = useMemo(() => records.filter(record => {
    const haystack = [record.evidence_id, record.title, record.publisher, record.findings_summary, record.method_summary, record.geography, record.climate_context, record.spatial_temporal_scope, record.source_version, ...record.authors, ...record.linked_decisions].join(" ").toLowerCase();
    return (!query || haystack.includes(query.trim().toLowerCase())) && (type === "all" || record.evidence_type === type) && (relevance === "all" || record.relevance_to_blantyre === relevance) && (reviewStatus === "all" || record.review_status === reviewStatus);
  }), [records, query, type, relevance, reviewStatus]);
  if (failed) return <div className="evidence-state" role="alert"><AlertCircle size={20}/><strong>Evidence service unavailable</strong><span>{error || "No source records are inferred in the browser."}</span><button type="button" onClick={() => setRetryKey(value => value + 1)}>Retry evidence register</button></div>;
  if (!payload) return <div className="api-loading" role="status" aria-live="polite">Loading evidence register…</div>;
  return <section className="evidence-library" aria-busy={!payload}>
    <div className="evidence-summary">
      <div><span className="evidence-kicker">REGISTERED SOURCES</span><strong>{records.length}</strong><small>Records with traceable source metadata</small></div>
      <div><span className="evidence-kicker">APPRAISED</span><strong>{records.filter(record => record.review_status === "appraised").length}</strong><small>Completed critical appraisals</small></div>
      <div><span className="evidence-kicker">LOCAL RELEVANCE</span><strong>{records.filter(record => record.relevance_to_blantyre === "direct").length}</strong><small>Direct Blantyre evidence only</small></div>
    </div>
    <div className="evidence-toolbar"><button type="button" onClick={() => { const snapshot = { exported_at: new Date().toISOString(), export_type: "evidence_register_snapshot", schema_version: payload.schema_version, status: payload.status, notice: payload.notice, record_count: records.length, records, interpretation: "Register metadata and reviewer declarations are not independent source authentication or a quality certification." }; const blob = new Blob([JSON.stringify(snapshot, null, 2)], { type: "application/json;charset=utf-8" }); const url = URL.createObjectURL(blob); const link = document.createElement("a"); link.href = url; link.download = "urban-heat-evidence-register.json"; document.body.appendChild(link); link.click(); link.remove(); window.setTimeout(() => URL.revokeObjectURL(url), 1000); }}>Export evidence register JSON</button></div>
    <div className="evidence-toolbar">
      <label className="evidence-search"><Search size={15}/><input aria-label="Search evidence" placeholder="Search titles, authors, findings…" value={query} onChange={event => setQuery(event.target.value)}/></label>
      <label className="evidence-filter"><Filter size={14}/><select aria-label="Filter by evidence type" value={type} onChange={event => setType(event.target.value)}><option value="all">All evidence types</option>{types.map(item => <option key={item} value={item}>{item}</option>)}</select></label>
      <label className="evidence-filter"><select aria-label="Filter by local relevance" value={relevance} onChange={event => setRelevance(event.target.value)}><option value="all">All local relevance</option><option value="direct">Direct</option><option value="contextual">Contextual</option><option value="uncertain">Uncertain</option><option value="not_assessed">Not assessed</option></select></label>
      <label className="evidence-filter"><select aria-label="Filter by appraisal status" value={reviewStatus} onChange={event => setReviewStatus(event.target.value)}><option value="all">All review statuses</option><option value="unreviewed">Unreviewed</option><option value="screened">Screened</option><option value="appraised">Appraised</option><option value="excluded">Excluded</option></select></label>
    </div>
    <p className="evidence-result-count" role="status">Showing {visible.length} of {records.length} evidence records</p>
    {visible.length === 0 ? <div className="evidence-empty"><div><BookOpen size={24}/></div><h2>{records.length ? "No matching evidence" : "The evidence register is ready"}</h2><p>{records.length ? "Change the search or filters to view other records." : "No publications have been added yet."}</p><span>{records.length ? "Try a broader search or clear the active filters." : "Source intake and critical appraisal workflows are the next steps."}</span>{records.length > 0 && <button type="button" onClick={() => { setQuery(""); setType("all"); setRelevance("all"); setReviewStatus("all"); }}>Clear filters</button>}</div> : <div className="evidence-record-list" aria-label="Evidence records">{visible.map(record => <article className="evidence-record" key={record.evidence_id}>
      <div className="evidence-record-top"><span>{record.evidence_type}</span><span className={`evidence-review evidence-review--${record.review_status}`}>{record.review_status.replace("_", " ")}</span></div>
      <h3>{record.title}</h3><p className="evidence-byline">{record.authors.join(", ")}{record.publication_year ? ` · ${record.publication_year}` : ""}{record.publisher ? ` · ${record.publisher}` : ""}</p>
      <p className="evidence-finding">{record.findings_summary}</p>
      <details className="evidence-detail">
        <summary>Methods, scope and appraisal notes</summary>
        <div className="evidence-detail-grid">
          <div><strong>Method summary</strong><span>{record.method_summary || "Not recorded"}</span></div>
          <div><strong>Population or setting</strong><span>{record.population_or_setting || "Not recorded"}</span></div>
          <div><strong>Spatial and temporal scope</strong><span>{record.spatial_temporal_scope || "Not recorded"}</span></div>
          <div><strong>Source version</strong><span>{record.source_version || "Not recorded"}</span></div>
          <div><strong>Last reviewed</strong><span>{record.last_reviewed || "Not reviewed"}</span></div>
          <div><strong>Linked decisions</strong><span>{record.linked_decisions.length ? record.linked_decisions.join(", ") : "No decisions linked"}</span></div>
        </div>
        {record.reviewer_notes && <p className="evidence-reviewer-notes"><strong>Reviewer notes:</strong> {record.reviewer_notes}</p>}
      </details>
      <div className="evidence-meta"><span><strong>Geography</strong>{record.geography || "Not recorded"}</span><span><strong>Climate context</strong>{record.climate_context || "Not recorded"}</span><span><strong>Blantyre relevance</strong>{record.relevance_to_blantyre.replace("_", " ")}</span></div>
      {record.limitations.length > 0 && <p className="evidence-limit"><strong>Limitations:</strong> {record.limitations.join("; ")}</p>}
      <a href={record.source_url} target="_blank" rel="noreferrer">Open original source <ExternalLink size={13}/></a>
    </article>)}</div>}
    <section className="evidence-appraisal-guide">
      <div><span className="evidence-kicker">REVIEW PROTOCOL</span><h3>How evidence enters the register</h3><p>Every record requires inspection of the original source. Reviewers should record what the source supports, what remains uncertain and where transfer to Blantyre is limited.</p></div>
      <ol>
        <li><strong>Source integrity</strong><span>Confirm the original publication, authorship, date, version, persistent identifier and full source link.</span></li>
        <li><strong>Study design</strong><span>Assess sampling, comparison group, measurement validity, confounding, missing data and analytical methods.</span></li>
        <li><strong>Outcome relevance</strong><span>Separate measured land-surface temperature, air temperature, indoor conditions, exposure and health outcomes.</span></li>
        <li><strong>Transferability</strong><span>Assess climate, urban form, population, intervention design, spatial scale and implementation context.</span></li>
        <li><strong>Decision linkage</strong><span>Record the exact indicator, intervention or planning decision informed by the source, including limits.</span></li>
      </ol>
    </section>
  </section>;
}
