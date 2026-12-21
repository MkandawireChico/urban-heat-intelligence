import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { AlertCircle, CheckCircle2, FileUp, ShieldAlert } from "lucide-react";

type IntakeRecord = {
  dataset_id: string;
  original_filename: string;
  file_size_bytes: number;
  sha256: string;
  source_version: string;
  integrity_status: "stored_bytes_match" | "stored_file_missing" | "stored_bytes_mismatch";
  source_name: string;
  source_url: string;
  licence: string;
  intended_use: string;
  inspected_at_utc: string;
  intake_status: "uploaded_pending_review";
  catalogue_promoted: false;
};
type IntakeReport = {
  intake_status: "uploaded_pending_review";
  decision_gate: "hold" | "review_required";
  dataset_id: string;
  original_filename: string;
  stored_filename: string;
  file_size_bytes: number;
  sha256: string;
  source_version: string;
  stored_bytes_verified: true;
  feature_count: number;
  geometry_types: string[];
  bounds_wgs84: [number, number, number, number];
  unique_id_count: number;
  missing_id_count: number;
  missing_name_count: number;
  duplicate_ids: string[];
  source_name: string;
  source_url: string;
  licence: string;
  intended_use: string;
  inspected_at_utc: string;
  limitations: string[];
};

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

export default function GeoJSONIntakeWorkbench() {
  const [report, setReport] = useState<IntakeReport | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [inventory, setInventory] = useState<IntakeRecord[]>([]);
  const [inventoryError, setInventoryError] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    let active = true;
    fetch(`${API_BASE}/api/v1/data-intake/geojson`)
      .then(async response => {
        if (!response.ok) throw new Error("Intake inventory is unavailable.");
        return await response.json() as { records: IntakeRecord[] };
      })
      .then(payload => {
        if (active) {
          setInventory(payload.records);
          setInventoryError("");
        }
      })
      .catch(reason => {
        if (active) setInventoryError(reason instanceof Error ? reason.message : "Unable to load intake inventory.");
      });
    return () => { active = false; };
  }, [refreshKey]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setReport(null);
    const form = event.currentTarget;
    const selected = form.elements.namedItem("file");
    const file = selected instanceof HTMLInputElement ? selected.files?.[0] : undefined;
    if (!file) {
      setError("Select a GeoJSON file first.");
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      setError("The file exceeds the 10 MiB upload limit.");
      return;
    }
    setBusy(true);
    try {
      const body = new FormData(form);
      const response = await fetch(`${API_BASE}/api/v1/data-intake/geojson`, {
        method: "POST",
        body,
      });
      const payload = await response.json() as IntakeReport | { detail?: string };
      if (!response.ok) {
        throw new Error("detail" in payload && payload.detail ? payload.detail : "GeoJSON intake failed.");
      }
      setReport(payload as IntakeReport);
      setRefreshKey(value => value + 1);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Intake service unavailable.");
    } finally {
      setBusy(false);
    }
  }

  return <section className="panel geojson-intake-workbench">
    <div className="quality-heading">
      <div><span className="quality-eyebrow">FILE-AWARE DATA INTAKE</span><h2>Upload spatial boundary</h2><p>Upload a Polygon or MultiPolygon GeoJSON. The server inspects the file bytes and stores an immutable copy with its checksum and source declaration.</p></div>
      <div className="quality-heading-icon"><FileUp size={19}/></div>
    </div>
    <div className="quality-caveat"><ShieldAlert size={17}/><span>Upload does not establish legal authority, source authenticity, topology or fitness for analysis. Every accepted file stays pending independent review. The catalogue is not promoted automatically.</span></div>
    <form className="quality-form" onSubmit={submit}>
      <div className="quality-form-section"><h3>File and dataset identity</h3><div className="quality-fields">
        <label>Dataset ID<input name="dataset_id" required maxLength={120} pattern="[A-Za-z0-9][A-Za-z0-9._-]{0,119}" placeholder="e.g. blantyre-wards-2026"/></label>
        <label className="quality-field-wide">GeoJSON file<input name="file" type="file" accept=".geojson,.json,application/geo+json,application/json" required/></label>
        <label>Identifier field<input name="id_field" defaultValue="source_id" maxLength={120} required/></label>
        <label>Area name field<input name="name_field" defaultValue="ward_name" maxLength={120} required/></label>
      </div></div>
      <div className="quality-form-section"><h3>Source provenance</h3><div className="quality-fields">
        <label>Source or custodian<input name="source_name" required maxLength={200} placeholder="Publishing organisation"/></label>
        <label>Licence<input name="licence" required maxLength={120} placeholder="e.g. CC BY 4.0"/></label>
        <label>Source version or release<input name="source_version" required maxLength={200} placeholder="Publisher release, edition or date"/></label>
        <label className="quality-field-wide">Source URL<input name="source_url" type="url" required placeholder="https://..."/></label>
        <label className="quality-field-wide">Intended use<input name="intended_use" required maxLength={500} placeholder="Describe the proposed analytical or planning use"/></label>
      </div></div>
      <div className="quality-submit-row"><span>GeoJSON only · maximum 10 MiB · HTTPS source required</span><button type="submit" disabled={busy}>{busy ? "Inspecting and storing…" : "Inspect and upload GeoJSON"}</button></div>
    </form>
    {error && <div className="quality-error" role="alert"><AlertCircle size={16}/>{error}</div>}
    {report && <div className="quality-report" aria-live="polite">
      <div className="quality-report-title"><div><span className="quality-eyebrow">FILE INSPECTION RESULT</span><h3>{report.original_filename}</h3><p>{report.dataset_id} · {report.file_size_bytes.toLocaleString()} bytes · {report.feature_count} features</p></div><span className={report.decision_gate === "hold" ? "quality-gate quality-gate--hold" : "quality-gate"}>{report.decision_gate === "hold" ? "Hold for correction" : "Independent review required"}</span></div>
      <div className="geojson-intake-summary">
        <div><span>Geometry</span><strong>{report.geometry_types.join(", ")}</strong></div>
        <div><span>Unique IDs</span><strong>{report.unique_id_count}</strong></div>
        <div><span>Missing IDs</span><strong>{report.missing_id_count}</strong></div>
        <div><span>Missing names</span><strong>{report.missing_name_count}</strong></div>
        <div><span>Duplicate IDs</span><strong>{report.duplicate_ids.length}</strong></div>
        <div><span>Catalogue status</span><strong>Not promoted</strong></div>
      </div>
      <div className="quality-limitations"><strong>SHA-256 checksum</strong><p><code>{report.sha256}</code></p><p><CheckCircle2 size={13}/> Recomputed from uploaded bytes and checked again against the stored copy.</p><strong>Source version</strong><p>{report.source_version}</p><strong>Validation boundaries</strong><ul>{report.limitations.map(item => <li key={item}>{item}</li>)}</ul></div>
    </div>}
    <div className="geojson-inventory">
      <div className="geojson-inventory-heading"><div><span className="quality-eyebrow">PERSISTED INTAKE REGISTER</span><h3>Uploaded spatial files</h3><p>Original uploads and provenance manifests. Stored-byte checksums are recomputed when the inventory loads.</p></div><span>{inventory.length} records</span></div>
      {inventoryError && <div className="quality-error" role="alert"><AlertCircle size={15}/>{inventoryError}</div>}
      {!inventoryError && inventory.length === 0 && <p className="geojson-inventory-empty">No GeoJSON files have been uploaded to this environment.</p>}
      {inventory.map(item => <article className="geojson-inventory-item" key={item.dataset_id}>
        <div className="geojson-inventory-item-main"><strong>{item.dataset_id}</strong><span>{item.original_filename} · {item.file_size_bytes.toLocaleString()} bytes</span><small>{item.source_name} · {item.licence} · Version: {item.source_version}</small></div>
        <div className="geojson-inventory-item-status"><span>{item.integrity_status === "stored_bytes_match" ? "Stored checksum matches" : item.integrity_status === "stored_file_missing" ? "Stored file missing" : "Checksum mismatch"}</span><code>{item.sha256.slice(0, 12)}…</code></div>
        <small className="geojson-inventory-date">{new Date(item.inspected_at_utc).toLocaleString()}</small>
      </article>)}
      <p className="geojson-inventory-notice">Inventory entries are not verified datasets. Catalogue status remains unchanged until an independent review process is completed.</p>
    </div>
  </section>;
}
