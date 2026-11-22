import { useEffect, useMemo, useState } from "react";
import { AlertCircle, BookOpen, ExternalLink, Filter, Search, ShieldCheck } from "lucide-react";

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

export default function EvidenceLibrary() {
  const [payload, setPayload] = useState<EvidencePayload | null>(null);
  const [failed, setFailed] = useState(false);
  const [query, setQuery] = useState("");
  const [type, setType] = useState("all");
  const [relevance, setRelevance] = useState("all");
  useEffect(() => {
    let active = true;
    fetch(`${API_BASE}/api/v1/evidence`)
      .then(response => { if (!response.ok) throw new Error("Evidence register request failed"); return response.json() as Promise<EvidencePayload>; })
      .then(data => { if (active) setPayload(data); })
      .catch(() => { if (active) setFailed(true); });
    return () => { active = false; };
  }, []);
  const records = payload?.records ?? [];
  const types = useMemo(() => [...new Set(records.map(record => record.evidence_type))].sort(), [records]);
  const visible = useMemo(() => records.filter(record => {
    const haystack = [record.title, record.publisher, record.findings_summary, ...record.authors, ...record.linked_decisions].join(" ").toLowerCase();
    return (!query || haystack.includes(query.toLowerCase())) && (type === "all" || record.evidence_type === type) && (relevance === "all" || record.relevance_to_blantyre === relevance);
  }), [records, query, type, relevance]);
  if (failed) return <div className="evidence-state"><AlertCircle size={20}/><strong>Evidence service unavailable</strong><span>Start the API to load the evidence register. No source records are inferred in the browser.</span></div>;
  if (!payload) return <div className="api-loading">Loading evidence register…</div>;
  return <section className="evidence-library">
    <div className="evidence-summary">
      <div><span className="evidence-kicker">REGISTERED SOURCES</span><strong>{records.length}</strong><small>Records with traceable source metadata</small></div>
      <div><span className="evidence-kicker">APPRAISED</span><strong>{records.filter(record => record.review_status === "appraised").length}</strong><small>Completed critical appraisals</small></div>
      <div><span className="evidence-kicker">LOCAL RELEVANCE</span><strong>{records.filter(record => record.relevance_to_blantyre === "direct").length}</strong><small>Direct Blantyre evidence only</small></div>
    </div>
    <div className="evidence-notice"><ShieldCheck size={17}/><span>{payload.notice}</span></div>
    <div className="evidence-toolbar">
      <label className="evidence-search"><Search size={15}/><input aria-label="Search evidence" placeholder="Search titles, authors, findings…" value={query} onChange={event => setQuery(event.target.value)}/></label>
      <label className="evidence-filter"><Filter size={14}/><select aria-label="Filter by evidence type" value={type} onChange={event => setType(event.target.value)}><option value="all">All evidence types</option>{types.map(item => <option key={item} value={item}>{item}</option>)}</select></label>
      <label className="evidence-filter"><select aria-label="Filter by local relevance" value={relevance} onChange={event => setRelevance(event.target.value)}><option value="all">All local relevance</option><option value="direct">Direct</option><option value="contextual">Contextual</option><option value="uncertain">Uncertain</option><option value="not_assessed">Not assessed</option></select></label>
    </div>
    {visible.length === 0 ? <div className="evidence-empty"><div><BookOpen size={24}/></div><h2>{records.length ? "No matching evidence" : "The evidence register is ready"}</h2><p>{records.length ? "Change the search or filters to view other records." : "No publications have been entered yet. This avoids presenting unverified citations or assumed findings as established evidence."}</p><span>{records.length ? "Try a broader search." : "Source intake and critical appraisal workflows are the next steps."}</span></div> : <div className="evidence-record-list">{visible.map(record => <article className="evidence-record" key={record.evidence_id}>
      <div className="evidence-record-top"><span>{record.evidence_type}</span><span className={`evidence-review evidence-review--${record.review_status}`}>{record.review_status.replace("_", " ")}</span></div>
      <h3>{record.title}</h3><p className="evidence-byline">{record.authors.join(", ")}{record.publication_year ? ` · ${record.publication_year}` : ""}{record.publisher ? ` · ${record.publisher}` : ""}</p>
      <p className="evidence-finding">{record.findings_summary}</p>
      <div className="evidence-meta"><span><strong>Geography</strong>{record.geography || "Not recorded"}</span><span><strong>Climate context</strong>{record.climate_context || "Not recorded"}</span><span><strong>Blantyre relevance</strong>{record.relevance_to_blantyre.replace("_", " ")}</span></div>
      {record.limitations.length > 0 && <p className="evidence-limit"><strong>Limitations:</strong> {record.limitations.join("; ")}</p>}
      <a href={record.source_url} target="_blank" rel="noreferrer">Open original source <ExternalLink size={13}/></a>
    </article>)}</div>}
    <p className="evidence-footnote">Evidence type, methodological quality and local relevance are separate judgements. Review status does not imply endorsement. A study from another city or climate zone must not be treated as direct evidence for Blantyre.</p>
  </section>;
}
