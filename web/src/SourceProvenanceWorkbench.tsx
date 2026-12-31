import { useEffect, useMemo, useState } from "react";
import { AlertCircle, ClipboardCheck, Download, RefreshCw } from "lucide-react";

type ProvenanceStatus = "not_recorded" | "partial" | "complete";
type Item = {
  dataset_id: string;
  title: string;
  catalogue_status: string;
  provenance_status: ProvenanceStatus;
  source_version: string | null;
  acquired_at: string | null;
  source_sha256: string | null;
  artifact_reference: string | null;
  validation_status: "not_started" | "passed" | "failed" | "not_applicable";
  validation_report_sha256: string | null;
  reviewed_at: string | null;
  reviewer: string | null;
  review_notes: string | null;
  missing_fields: string[];
  source_record_count: number;
  source_record_ids: string[];
};
type SourceRecord = {
  provenance_dataset_id: string;
  catalogue_source_id: string;
  relationship: string;
  record_status: string;
  provider: string | null;
  licence: string | null;
  source_url: string | null;
  source_version: string | null;
  acquired_at: string | null;
  retrieved_at: string | null;
  recorded_sha256: string | null;
  checksum_scope: string | null;
  artifact_references: string[];
  notes: string | null;
  record_details: Record<string, unknown>;
};
type Payload = {
  schema_version: "1.0.0";
  status: "source_provenance_register";
  notice: string;
  total_sources: number;
  recorded_sources: number;
  complete_sources: number;
  unrecognized_record_count: number;
  source_record_count: number;
  source_records: SourceRecord[];
  items: Item[];
};
const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

function validate(value: unknown): Payload {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error("Source provenance response is not an object.");
  }
  const payload = value as Record<string, unknown>;
  if (
    payload.schema_version !== "1.0.0" || payload.status !== "source_provenance_register" ||
    typeof payload.notice !== "string" || !payload.notice.trim() || !Array.isArray(payload.items) ||
    !Number.isInteger(payload.total_sources) || !Number.isInteger(payload.recorded_sources) ||
    !Number.isInteger(payload.complete_sources) ||
    typeof payload.unrecognized_record_count !== "number" ||
    !Number.isInteger(payload.unrecognized_record_count) ||
    !Number.isInteger(payload.source_record_count) ||
    !Array.isArray(payload.source_records) ||
    payload.unrecognized_record_count < 0 ||
    payload.total_sources !== payload.items.length ||
    (payload.recorded_sources as number) < 0 ||
    (payload.complete_sources as number) < 0 ||
    (payload.recorded_sources as number) > (payload.total_sources as number) ||
    (payload.complete_sources as number) > (payload.recorded_sources as number)
  ) throw new Error("Source provenance summary failed validation.");
  const items = payload.items.map((value, index): Item => {
    if (typeof value !== "object" || value === null || Array.isArray(value)) {
      throw new Error(`Source provenance item ${index + 1} is invalid.`);
    }
    const item = value as Record<string, unknown>;
    const nullableText = ["source_version", "acquired_at", "source_sha256", "artifact_reference",
      "validation_report_sha256", "reviewed_at", "reviewer", "review_notes"];
    if (
      typeof item.dataset_id !== "string" || !item.dataset_id.trim() ||
      typeof item.title !== "string" || !item.title.trim() ||
      typeof item.catalogue_status !== "string" ||
      !["not_recorded", "partial", "complete"].includes(String(item.provenance_status)) ||
      !["not_started", "passed", "failed", "not_applicable"].includes(String(item.validation_status)) ||
      !Array.isArray(item.missing_fields) || !item.missing_fields.every(field => typeof field === "string") ||
      !Number.isInteger(item.source_record_count) || !Array.isArray(item.source_record_ids) ||
      !item.source_record_ids.every(field => typeof field === "string") ||
      nullableText.some(field => item[field] !== null && typeof item[field] !== "string")
    ) throw new Error(`Source provenance item ${index + 1} has invalid fields.`);
    if (
      item.provenance_status === "complete" &&
      ((item.missing_fields as unknown[]).length !== 0 || item.validation_status === "failed")
    ) {
      throw new Error("A complete provenance record must not list missing fields or carry a failed validation status.");
    }
    return item as unknown as Item;
  });
  if (new Set(items.map(item => item.dataset_id)).size !== items.length) {
    throw new Error("Source provenance contains duplicate dataset IDs.");
  }
  const sourceRecords = payload.source_records.map((value, index): SourceRecord => {
    if (typeof value !== "object" || value === null || Array.isArray(value)) {
      throw new Error("Source provenance record " + (index + 1) + " is invalid.");
    }
    const record = value as Record<string, unknown>;
    const nullableText = ["provider", "licence", "source_url", "source_version", "acquired_at",
      "retrieved_at", "recorded_sha256", "checksum_scope", "notes"];
    if (
      typeof record.provenance_dataset_id !== "string" || !record.provenance_dataset_id.trim() ||
      typeof record.catalogue_source_id !== "string" || !record.catalogue_source_id.trim() ||
      typeof record.relationship !== "string" || typeof record.record_status !== "string" ||
      !Array.isArray(record.artifact_references) ||
      !record.artifact_references.every(item => typeof item === "string") ||
      typeof record.record_details !== "object" || record.record_details === null ||
      Array.isArray(record.record_details) ||
      nullableText.some(field => record[field] !== null && typeof record[field] !== "string")
    ) throw new Error("Source provenance record " + (index + 1) + " has invalid fields.");
    return record as unknown as SourceRecord;
  });
  if (
    payload.recorded_sources !== items.filter(item => item.provenance_status !== "not_recorded").length ||
    payload.complete_sources !== items.filter(item => item.provenance_status === "complete").length ||
    payload.source_record_count !== sourceRecords.length ||
    items.some(item => item.source_record_count !== sourceRecords.filter(record =>
      record.catalogue_source_id === item.dataset_id
    ).length)
  ) throw new Error("Source provenance counts do not match the listed records.");
  return { ...payload, items, source_records: sourceRecords } as unknown as Payload;
}

export default function SourceProvenanceWorkbench() {
  const [payload, setPayload] = useState<Payload | null>(null);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const [filter, setFilter] = useState<"all" | ProvenanceStatus>("all");
  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    setPayload(null);
    setError("");
    fetch(`${API_BASE}/api/v1/source-provenance`, { signal: controller.signal })
      .then(response => {
        if (!response.ok) throw new Error(`Source provenance request failed (${response.status}).`);
        return response.json() as Promise<unknown>;
      })
      .then(value => { if (active) setPayload(validate(value)); })
      .catch(reason => { if (active) setError(reason instanceof Error ? reason.message : "Unable to load source provenance."); });
    return () => { active = false; controller.abort(); };
  }, [retry]);
  const visible = useMemo(
    () => (payload?.items ?? []).filter(item => filter === "all" || item.provenance_status === filter),
    [payload, filter],
  );
  function exportSnapshot() {
    if (!payload) return;
    const blob = new Blob([JSON.stringify({
      exported_at: new Date().toISOString(),
      export_type: "source_provenance_register",
      ...payload,
      interpretation: "Completeness reflects recorded metadata and reviewer declarations. It does not independently authenticate the source or certify scientific suitability.",
    }, null, 2)], { type: "application/json;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "urban-heat-source-provenance.json";
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }
  return <section className="panel data-table-panel">
    <div className="dataset-register-heading">
      <div><h2>Source records and history</h2><p>Review each source version, downloaded file, checksum, validation result and reviewer record.</p></div>
      <div className="dataset-heading-actions">
        <span className="dataset-total"><ClipboardCheck size={14}/>{payload?.complete_sources ?? "—"} complete</span>
        <button className="dataset-export-button" type="button" onClick={exportSnapshot} disabled={!payload}><Download size={14}/> Export source history JSON</button>
      </div>
    </div>
    {error && <div className="dataset-state dataset-state--error" role="alert"><AlertCircle size={16}/><span>{error}</span><button type="button" onClick={() => setRetry(value => value + 1)}><RefreshCw size={14}/> Retry</button></div>}
    {!payload && !error && <div className="dataset-state" role="status" aria-live="polite">Loading source records and review history…</div>}
    {payload && <>
      <div className="dataset-status-summary">
        <span><strong>{payload.total_sources}</strong> catalogue sources</span>
        <span><strong>{payload.recorded_sources}</strong> catalogue families with provenance</span>
        <span><strong>{payload.source_record_count}</strong> source-specific records</span>
        <span><strong>{payload.complete_sources}</strong> complete review events</span>
        <span><strong>{payload.total_sources - payload.recorded_sources}</strong> not recorded</span>
      </div>
      {payload.unrecognized_record_count > 0 && <div className="dataset-state" role="status">
        {payload.unrecognized_record_count} manifest records do not match the catalogue lineage-event schema and are excluded from lineage counts.
      </div>}
      <div className="dataset-toolbar">
        <label className="dataset-filter"><span>Lineage status</span><select value={filter} onChange={event => setFilter(event.target.value as "all" | ProvenanceStatus)}><option value="all">All sources</option><option value="not_recorded">Not recorded</option><option value="partial">Partial</option><option value="complete">Complete</option></select></label>
      </div>
      <div className="dataset-list" aria-busy={!payload}>
        {visible.length === 0 ? <div className="dataset-state dataset-state--empty"><ClipboardCheck size={18}/><strong>No sources match this filter</strong><span>Choose another lineage status to view the registered sources.</span><button type="button" onClick={() => setFilter("all")}>Show all sources</button></div> : visible.map(item => <article className="dataset-card" key={item.dataset_id}>
          <div className="dataset-card-top"><div><span className="dataset-provider">{item.dataset_id} · catalogue: {item.catalogue_status}</span><h3>{item.title}</h3></div><span className={`status status--${item.provenance_status === "complete" ? "available" : item.provenance_status === "partial" ? "provisional" : "pending"}`}><span className="status-dot"/>{item.provenance_status.replace("_", " ")}</span></div>
          <div className="dataset-metadata">
            <span><small>Source version</small><strong>{item.source_version ?? "Not recorded"}</strong></span>
            <span><small>Acquired at</small><strong>{item.acquired_at ?? "Not recorded"}</strong></span>
            <span><small>Validation</small><strong>{item.validation_status.replace("_", " ")}</strong></span>
            <span><small>Reviewer</small><strong>{item.reviewer ?? "Not recorded"}</strong></span>
            <span><small>Reviewed at</small><strong>{item.reviewed_at ?? "Not recorded"}</strong></span>
            <span><small>Artifact reference</small><strong>{item.artifact_reference ?? "Not recorded"}</strong></span>
          </div>
          {payload.source_records.filter(record => record.catalogue_source_id === item.dataset_id).length > 0 && <div className="dataset-limitation">
            <strong>Source-specific records ({item.source_record_count})</strong>
            {payload.source_records.filter(record => record.catalogue_source_id === item.dataset_id).map(record => <div className="dataset-limitation" key={record.provenance_dataset_id}>
              <p><strong>{record.provenance_dataset_id}</strong></p>
              <p>{record.relationship.replaceAll("_", " ")} · {record.record_status.replaceAll("_", " ")}</p>
              <p>Provider: {record.provider ?? "Not recorded"} · Licence: {record.licence ?? "Not recorded"}</p>
              <p>Version: {record.source_version ?? "Not recorded"} · Acquired: {record.acquired_at ?? "Not recorded"} · Retrieved: {record.retrieved_at ?? "Not recorded"}</p>
              <p>Recorded checksum: {record.recorded_sha256 ?? "Not recorded"}{record.checksum_scope ? " (" + record.checksum_scope + ")" : ""}</p>
              {record.source_url && <p><a href={record.source_url} target="_blank" rel="noreferrer">Source metadata</a></p>}
              {record.artifact_references.length > 0 && <p>Artifacts: {record.artifact_references.join(", ")}</p>}
              {record.notes && <p>{record.notes}</p>}
            </div>)}
          </div>}
          <div className="dataset-limitation"><strong>Source SHA-256</strong><p className="provenance-hash">{item.source_sha256 ?? "Not recorded"}</p></div>
          {item.validation_report_sha256 && <div className="dataset-limitation"><strong>Validation report SHA-256</strong><p className="provenance-hash">{item.validation_report_sha256}</p></div>}
          {item.missing_fields.length > 0 && <div className="dataset-limitation"><strong>Outstanding formal review-event fields</strong><p>{item.missing_fields.join(", ")}</p></div>}
          {item.review_notes && <div className="dataset-limitation"><strong>Review notes</strong><p>{item.review_notes}</p></div>}
        </article>)}
      </div>
      <div className="dataset-register-footer"><span>Showing {visible.length} of {payload.total_sources} sources</span></div>
    </>}
  </section>;
}
