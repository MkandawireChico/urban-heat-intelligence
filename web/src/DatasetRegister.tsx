import { useEffect, useMemo, useState } from "react";
import { AlertCircle, Database, ExternalLink, Search } from "lucide-react";

type DatasetStatus = "planned" | "assessed" | "downloaded" | "verified" | "rejected";
type DatasetRecord = {
  dataset_id: string;
  title: string;
  provider: string;
  source_url: string;
  licence: string;
  spatial_resolution: string;
  temporal_coverage: string;
  intended_use: string;
  limitations: string;
  status: DatasetStatus;
};

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";
const statusLabels: Record<DatasetStatus, string> = {
  planned: "Not retrieved",
  assessed: "Source assessed",
  downloaded: "Validation pending",
  verified: "Verified",
  rejected: "Rejected",
};
const statusClass: Record<DatasetStatus, string> = {
  planned: "pending",
  assessed: "pending",
  downloaded: "provisional",
  verified: "available",
  rejected: "warning",
};

export default function DatasetRegister() {
  const [records, setRecords] = useState<DatasetRecord[]>([]);
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<"all" | DatasetStatus>("all");
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    fetch(`${API_BASE}/api/v1/datasets`)
      .then(response => {
        if (!response.ok) throw new Error("Dataset request failed");
        return response.json() as Promise<DatasetRecord[]>;
      })
      .then(data => { if (active) setRecords(data); })
      .catch(() => { if (active) setFailed(true); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  const filtered = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    return records.filter(record => {
      const matchesStatus = status === "all" || record.status === status;
      const haystack = [record.title, record.provider, record.intended_use, record.dataset_id]
        .join(" ").toLowerCase();
      return matchesStatus && (!normalized || haystack.includes(normalized));
    });
  }, [records, query, status]);

  return <section className="panel data-table-panel">
    <div className="dataset-register-heading">
      <div><h2>Source register</h2><p>Provenance, intended use, limitations and acquisition status.</p></div>
      <span className="dataset-total"><Database size={14}/>{records.length} registered</span>
    </div>
    <div className="dataset-toolbar">
      <label className="dataset-search"><Search size={15}/><input value={query} onChange={event => setQuery(event.target.value)} placeholder="Search sources, providers or intended use" aria-label="Search dataset register"/></label>
      <label className="dataset-filter"><span>Status</span><select value={status} onChange={event => setStatus(event.target.value as "all" | DatasetStatus)} aria-label="Filter datasets by status"><option value="all">All statuses</option><option value="planned">Not retrieved</option><option value="assessed">Assessed</option><option value="downloaded">Downloaded</option><option value="verified">Verified</option><option value="rejected">Rejected</option></select></label>
    </div>
    {loading && <div className="dataset-state">Loading the source register…</div>}
    {failed && <div className="dataset-state dataset-state--error"><AlertCircle size={16}/> Data service unavailable. The register was not loaded.</div>}
    {!loading && !failed && filtered.length === 0 && <div className="dataset-state">No sources match the current search and status filter.</div>}
    {!loading && !failed && filtered.length > 0 && <div className="dataset-list">
      {filtered.map(record => <article className="dataset-card" key={record.dataset_id}>
        <div className="dataset-card-top"><div><span className="dataset-provider">{record.provider}</span><h3>{record.title}</h3></div><span className={`status status--${statusClass[record.status]}`}><span className="status-dot"/>{statusLabels[record.status]}</span></div>
        <p className="dataset-purpose">{record.intended_use}</p>
        <div className="dataset-metadata"><span><small>Licence</small><strong>{record.licence}</strong></span><span><small>Spatial resolution</small><strong>{record.spatial_resolution}</strong></span><span><small>Temporal coverage</small><strong>{record.temporal_coverage}</strong></span></div>
        <div className="dataset-limitation"><strong>Known limitations</strong><p>{record.limitations}</p></div>
        <a className="dataset-source-link" href={record.source_url} target="_blank" rel="noreferrer">Open source record <ExternalLink size={13}/></a>
      </article>)}
    </div>}
    <div className="dataset-register-footer"><span>Showing {filtered.length} of {records.length} sources</span><span>Downloaded does not mean verified.</span></div>
  </section>;
}
