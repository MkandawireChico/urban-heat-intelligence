import { useEffect, useMemo, useState } from "react";
import { AlertCircle, Database, Download, ExternalLink, RefreshCw, Search } from "lucide-react";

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

function validateDatasetRegister(value: unknown): DatasetRecord[] {
  if (!Array.isArray(value)) throw new Error("Dataset register response must be a list.");
  const allowedStatuses = new Set<DatasetStatus>(["planned", "assessed", "downloaded", "verified", "rejected"]);
  const records = value.map((entry, index): DatasetRecord => {
    if (typeof entry !== "object" || entry === null) {
      throw new Error(`Dataset record ${index + 1} is invalid.`);
    }
    const record = entry as Record<string, unknown>;
    const requiredText: (keyof Omit<DatasetRecord, "status">)[] = [
      "dataset_id", "title", "provider", "source_url", "licence",
      "spatial_resolution", "temporal_coverage", "intended_use", "limitations",
    ];
    if (
      requiredText.some(key => typeof record[key] !== "string") ||
      typeof record.status !== "string" ||
      !allowedStatuses.has(record.status as DatasetStatus) ||
      !(record.dataset_id as string).trim() ||
      !(record.title as string).trim()
    ) {
      throw new Error(`Dataset record ${index + 1} is missing required metadata or has an unknown status.`);
    }
    let source: URL;
    try { source = new URL(record.source_url as string); }
    catch { throw new Error(`Dataset record ${index + 1} has an invalid source URL.`); }
    if (source.protocol !== "https:" || !source.hostname) {
      throw new Error(`Dataset record ${index + 1} source URL must use HTTPS.`);
    }
    return record as unknown as DatasetRecord;
  });
  if (new Set(records.map(record => record.dataset_id)).size !== records.length) {
    throw new Error("Dataset register contains duplicate dataset IDs.");
  }
  return records;
}

export default function DatasetRegister() {
  const [records, setRecords] = useState<DatasetRecord[]>([]);
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<"all" | DatasetStatus>("all");
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState(false);
  const [retryKey, setRetryKey] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setFailed(false);
    fetch(`${API_BASE}/api/v1/datasets`)
      .then(response => {
        if (!response.ok) throw new Error("Dataset request failed");
        return response.json() as Promise<unknown>;
      })
      .then(data => { if (active) setRecords(validateDatasetRegister(data)); })
      .catch(() => { if (active) setFailed(true); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [retryKey]);

  const filtered = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    return records.filter(record => {
      const matchesStatus = status === "all" || record.status === status;
      const haystack = [record.title, record.provider, record.intended_use, record.dataset_id]
        .join(" ").toLowerCase();
      return matchesStatus && (!normalized || haystack.includes(normalized));
    });
  }, [records, query, status]);

  const counts = useMemo(() => ({
    planned: records.filter(record => record.status === "planned").length,
    assessed: records.filter(record => record.status === "assessed").length,
    downloaded: records.filter(record => record.status === "downloaded").length,
    verified: records.filter(record => record.status === "verified").length,
    rejected: records.filter(record => record.status === "rejected").length,
  }), [records]);

  function exportRegister() {
    const columns: (keyof DatasetRecord)[] = [
      "dataset_id", "title", "provider", "source_url", "licence",
      "spatial_resolution", "temporal_coverage", "intended_use", "limitations", "status",
    ];
    const quote = (value: unknown) => {
      let text = String(value ?? "");
      if (/^[\s]*[=+\-@]/.test(text)) text = `'${text}`;
      return `"${text.replaceAll('"', '""')}"`;
    };
    const csv = [
      columns.join(","),
      ...filtered.map(record => columns.map(column => quote(record[column])).join(",")),
    ].join("\r\n");
    const blob = new Blob(["\uFEFF", csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "urban-heat-intelligence-data-register.csv";
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }

  return <section className="panel data-table-panel">
    <div className="dataset-register-heading">
      <div><h2>Source register</h2><p>Provenance, intended use, limitations and acquisition status.</p></div>
      <div className="dataset-heading-actions"><span className="dataset-total"><Database size={14}/>{loading ? "Loading" : failed ? "Unavailable" : `${records.length} registered`}</span><button className="dataset-export-button" onClick={exportRegister} disabled={loading || failed || filtered.length === 0}><Download size={14}/> Export filtered CSV</button></div>
    </div>
    <p className="dataset-register-notice">Workflow status describes recorded acquisition and review steps. A verified source record does not, by itself, certify scientific fitness or support a heat-risk conclusion.</p>
    {!loading && !failed && <div className="dataset-status-summary">
      <span><strong>{counts.verified}</strong> verified</span>
      <span><strong>{counts.downloaded}</strong> downloaded</span>
      <span><strong>{counts.assessed}</strong> assessed</span>
      <span><strong>{counts.planned}</strong> planned</span>
      <span><strong>{counts.rejected}</strong> rejected</span>
    </div>}
    <div className="dataset-toolbar">
      <label className="dataset-search"><Search size={15}/><input value={query} onChange={event => setQuery(event.target.value)} placeholder="Search sources, providers or intended use" aria-label="Search dataset register"/></label>
      <label className="dataset-filter"><span>Status</span><select value={status} onChange={event => setStatus(event.target.value as "all" | DatasetStatus)} aria-label="Filter datasets by status"><option value="all">All statuses</option><option value="planned">Not retrieved</option><option value="assessed">Assessed</option><option value="downloaded">Downloaded</option><option value="verified">Verified</option><option value="rejected">Rejected</option></select></label>
    </div>
    {loading && <div className="dataset-state">Loading the source register…</div>}
    {failed && <div className="dataset-state dataset-state--error"><AlertCircle size={16}/><span>Data service unavailable. The register was not loaded.</span><button type="button" onClick={() => setRetryKey(value => value + 1)}><RefreshCw size={14}/> Retry source register</button></div>}
    {!loading && !failed && filtered.length === 0 && <div className="dataset-state dataset-state--empty">{records.length === 0 ? "No datasets are registered yet." : <><span>No sources match the current search and status filter.</span><button type="button" onClick={() => { setQuery(""); setStatus("all"); }}>Clear filters</button></>}</div>}
    {!loading && !failed && filtered.length > 0 && <div className="dataset-list">
      {filtered.map(record => <article className="dataset-card" key={record.dataset_id}>
        <div className="dataset-card-top"><div><span className="dataset-provider">{record.provider}</span><h3>{record.title}</h3></div><span className={`status status--${statusClass[record.status]}`}><span className="status-dot"/>{statusLabels[record.status]}</span></div>
        <p className="dataset-purpose">{record.intended_use}</p>
        <div className="dataset-metadata"><span><small>Licence</small><strong>{record.licence}</strong></span><span><small>Spatial resolution</small><strong>{record.spatial_resolution}</strong></span><span><small>Temporal coverage</small><strong>{record.temporal_coverage}</strong></span></div>
        <div className="dataset-limitation"><strong>Known limitations</strong><p>{record.limitations}</p></div>
        <a className="dataset-source-link" href={record.source_url} target="_blank" rel="noreferrer">Open source record <ExternalLink size={13}/></a>
      </article>)}
    </div>}
    {!loading && !failed && <div className="dataset-register-footer"><span>Showing {filtered.length} of {records.length} sources</span></div>}
  </section>;
}
