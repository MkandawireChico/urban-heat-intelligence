import { useEffect, useRef, useState } from "react";
import { useAuth } from "./auth/AuthContext";
import type { FormEvent } from "react";
import { AlertCircle, CheckCircle2, FileUp, RefreshCw, ShieldAlert } from "lucide-react";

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

function validateGeoJSONReport(value: unknown): IntakeReport {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error("Spatial intake report is invalid.");
  }
  const report = value as Record<string, unknown>;
  const counts = ["file_size_bytes", "feature_count", "unique_id_count", "missing_id_count", "missing_name_count"];
  const validCounts = counts.every(key => {
    const count = report[key];
    return typeof count === "number" && Number.isSafeInteger(count) && count >= 0;
  });
  const bounds = report.bounds_wgs84;
  const validBounds = Array.isArray(bounds) && bounds.length === 4 &&
    bounds.every(item => typeof item === "number" && Number.isFinite(item)) &&
    (bounds[0] as number) <= (bounds[2] as number) &&
    (bounds[1] as number) <= (bounds[3] as number);
  if (report.intake_status !== "uploaded_pending_review" ||
    !["hold", "review_required"].includes(String(report.decision_gate)) ||
    typeof report.dataset_id !== "string" || !report.dataset_id.trim() ||
    typeof report.original_filename !== "string" || !report.original_filename.trim() ||
    typeof report.stored_filename !== "string" || !report.stored_filename.trim() ||
    typeof report.sha256 !== "string" || !/^[a-f0-9]{64}$/i.test(report.sha256) ||
    typeof report.source_version !== "string" || !report.source_version.trim() ||
    report.stored_bytes_verified !== true ||
    !validCounts ||
    !Array.isArray(report.geometry_types) || !report.geometry_types.every(item => typeof item === "string") ||
    !validBounds ||
    !Array.isArray(report.duplicate_ids) || !report.duplicate_ids.every(item => typeof item === "string") ||
    typeof report.source_name !== "string" || typeof report.source_url !== "string" ||
    typeof report.licence !== "string" || typeof report.intended_use !== "string" ||
    typeof report.inspected_at_utc !== "string" || Number.isNaN(Date.parse(report.inspected_at_utc)) ||
    !Array.isArray(report.limitations) || !report.limitations.every(item => typeof item === "string")) {
    throw new Error("Spatial intake report failed identity, checksum or inspection validation.");
  }
  return report as unknown as IntakeReport;
}

function validateGeoJSONInventory(value: unknown): IntakeRecord[] {
  if (typeof value !== "object" || value === null || Array.isArray(value) || !Array.isArray((value as Record<string, unknown>).records)) {
    throw new Error("Spatial intake response did not contain a record list.");
  }
  const records = (value as { records: unknown[] }).records.map((entry, index) => {
    if (typeof entry !== "object" || entry === null || Array.isArray(entry)) {
      throw new Error(`Spatial intake record ${index + 1} is invalid.`);
    }
    const row = entry as Record<string, unknown>;
    if (
      typeof row.dataset_id !== "string" || !row.dataset_id.trim() ||
      typeof row.original_filename !== "string" || !row.original_filename.trim() ||
      !Number.isSafeInteger(row.file_size_bytes) || (row.file_size_bytes as number) < 0 ||
      typeof row.sha256 !== "string" || !/^[a-f0-9]{64}$/i.test(row.sha256) ||
      typeof row.source_version !== "string" || typeof row.source_name !== "string" ||
      typeof row.source_url !== "string" || typeof row.licence !== "string" ||
      typeof row.intended_use !== "string" ||
      typeof row.inspected_at_utc !== "string" || Number.isNaN(Date.parse(row.inspected_at_utc)) ||
      row.integrity_status !== "stored_bytes_match" && row.integrity_status !== "stored_file_missing" && row.integrity_status !== "stored_bytes_mismatch" ||
      row.intake_status !== "uploaded_pending_review" || row.catalogue_promoted !== false
    ) throw new Error(`Spatial intake record ${index + 1} has invalid identity, checksum or review metadata.`);
    return row as unknown as IntakeRecord;
  });
  if (new Set(records.map(record => record.dataset_id)).size !== records.length) {
    throw new Error("Spatial intake contains duplicate dataset identifiers.");
  }
  return records;
}

async function readApiFailure(response: Response, fallback: string): Promise<{message: string; code?: string}> {
  try {
    const payload = await response.json() as unknown;
    if (typeof payload === "object" && payload !== null && !Array.isArray(payload)) {
      const value = payload as Record<string, unknown>;
      const message = typeof value.detail === "string" ? value.detail : fallback;
      return typeof value.code === "string" ? {message, code: value.code} : {message};
    }
  } catch {
    // Keep the authored fallback when the server returns a non-JSON error.
  }
  return {message: fallback};
}

export default function GeoJSONIntakeWorkbench() {
  const [report, setReport] = useState<IntakeReport | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [inventory, setInventory] = useState<IntakeRecord[]>([]);
  const [inventoryError, setInventoryError] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);
  const [storageUnavailable, setStorageUnavailable] = useState(false);
  const [inventoryLoading, setInventoryLoading] = useState(false);
  const submitInFlight = useRef(false);
  const {session, user, loading: authLoading} = useAuth();

  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    if (authLoading) {
      setInventoryLoading(true);
      return () => { active = false; };
    }
    if (!session?.access_token) {
      setInventory([]);
      setInventoryLoading(false);
      setInventoryError("Sign in with a verified account to access the spatial intake register.");
      return () => { active = false; };
    }
    setInventoryLoading(true);
    fetch(`${API_BASE}/api/v1/data-intake/geojson`, {
      signal: controller.signal,
      headers: {Authorization: `Bearer ${session.access_token}`},
    })
      .then(async response => {
        if (!response.ok) {
          const failure = await readApiFailure(response, "Intake inventory is unavailable.");
          if (active && failure.code === "durable_artifact_storage_unavailable") setStorageUnavailable(true);
          throw new Error(failure.message);
        }
        if (active) setStorageUnavailable(false);
        return await response.json() as unknown;
      })
      .then(payload => {
        if (active) {
          setInventory(validateGeoJSONInventory(payload));
          setInventoryError("");
        }
      })
      .catch(reason => {
        if (active) setInventoryError(reason instanceof Error ? reason.message : "Unable to load intake inventory.");
      })
      .finally(() => { if (active) setInventoryLoading(false); });
    return () => { active = false; controller.abort(); };
  }, [refreshKey, session?.access_token, authLoading]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitInFlight.current) return;
    setError("");
    setReport(null);
    const form = event.currentTarget;
    const selected = form.elements.namedItem("file");
    const file = selected instanceof HTMLInputElement ? selected.files?.[0] : undefined;
    if (!session?.access_token) {
      setError("Sign in with a verified account before uploading spatial data.");
      return;
    }
    if (storageUnavailable) {
      setError("Data-intake storage is disabled on this deployment. No file was saved.");
      return;
    }
    if (!file) {
      setError("Select a GeoJSON file first.");
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      setError("The file exceeds the 10 MiB upload limit.");
      return;
    }
    submitInFlight.current = true;
    setBusy(true);
    try {
      const body = new FormData(form);
      const response = await fetch(`${API_BASE}/api/v1/data-intake/geojson`, {
        method: "POST",
        headers: {Authorization: `Bearer ${session.access_token}`},
        body,
      });
      if (!response.ok) {
        const failure = await readApiFailure(response, "GeoJSON intake failed.");
        if (failure.code === "durable_artifact_storage_unavailable") setStorageUnavailable(true);
        throw new Error(failure.message);
      }
      const payload = validateGeoJSONReport(await response.json() as unknown);
      if (payload.dataset_id !== String(new FormData(form).get("dataset_id") ?? "").trim()) {
        throw new Error("Spatial intake response dataset ID does not match the submitted dataset.");
      }
      setReport(payload);
      setRefreshKey(value => value + 1);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Intake service unavailable.");
    } finally {
      submitInFlight.current = false;
      setBusy(false);
    }
  }

  return <section className="panel geojson-intake-workbench" aria-busy={busy || authLoading || inventoryLoading}>
    <div className="quality-heading">
      <div><span className="quality-eyebrow">FILE-AWARE DATA INTAKE</span><h2>Upload spatial boundary</h2><p>Upload a Polygon or MultiPolygon GeoJSON. The server inspects the file bytes and stores an immutable copy with its checksum and source declaration.</p></div>
      <div className="quality-heading-icon"><FileUp size={19}/></div>
    </div>
    <div className="quality-caveat"><ShieldAlert size={17}/><span>Upload does not establish legal authority, source authenticity, topology or fitness for analysis. Every accepted file stays pending independent review. The catalogue is not promoted automatically.</span></div>
    <div className="quality-auth-state" role="status"><strong>{authLoading ? "Checking Supabase session…" : user ? `Signed in as ${user.email ?? user.id}` : "Sign in required for verified spatial intake"}</strong><span>{storageUnavailable ? "Persistent file storage is not configured on this deployment." : user ? "Uploads require a verified account and remain pending independent review." : "Use the account control in the top bar before accessing the intake register."}</span></div>
    {storageUnavailable ? (
      <div className="quality-error" role="status">Data-intake uploads and review manifests are disabled on this deployment until durable object storage is configured. No file was saved.</div>
    ) : (
    <form className="quality-form" onSubmit={submit} aria-busy={busy}>
      <div className="quality-form-section"><h3>File and dataset identity</h3><div className="quality-fields">
        <label>Dataset ID<input name="dataset_id" required disabled={busy || authLoading || !session} maxLength={120} pattern="[A-Za-z0-9][A-Za-z0-9._-]{0,119}" placeholder="e.g. blantyre-wards-2026"/></label>
        <label className="quality-field-wide">GeoJSON file<input name="file" type="file" accept=".geojson,.json,application/geo+json,application/json" required disabled={busy || authLoading || !session || storageUnavailable}/></label>
        <label>Identifier field<input name="id_field" defaultValue="source_id" maxLength={120} required disabled={busy || authLoading || !session}/></label>
        <label>Area name field<input name="name_field" defaultValue="ward_name" maxLength={120} required disabled={busy || authLoading || !session}/></label>
      </div></div>
      <div className="quality-form-section"><h3>Source provenance</h3><div className="quality-fields">
        <label>Source or custodian<input name="source_name" required maxLength={200} placeholder="Publishing organisation"/></label>
        <label>Licence<input name="licence" required maxLength={120} placeholder="e.g. CC BY 4.0"/></label>
        <label>Source version or release<input name="source_version" required maxLength={200} placeholder="Publisher release, edition or date"/></label>
        <label className="quality-field-wide">Source URL<input name="source_url" type="url" required placeholder="https://..."/></label>
        <label className="quality-field-wide">Intended use<input name="intended_use" required maxLength={500} placeholder="Describe the proposed analytical or planning use"/></label>
      </div></div>
      <div className="quality-submit-row"><span>GeoJSON only · maximum 10 MiB · HTTPS source required</span><button type="submit" disabled={busy || authLoading || !session}>{busy ? "Inspecting and storing…" : "Inspect and upload GeoJSON"}</button></div>
    </form>
    )}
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
      {inventoryLoading && <p className="geojson-inventory-empty" role="status" aria-live="polite">Loading spatial intake records…</p>}
      {!inventoryLoading && !inventoryError && inventory.length === 0 && <p className="geojson-inventory-empty">No GeoJSON files have been uploaded to this environment.</p>}
      {!inventoryLoading && inventory.map(item => <article className="geojson-inventory-item" key={item.dataset_id}>
        <div className="geojson-inventory-item-main"><strong>{item.dataset_id}</strong><span>{item.original_filename} · {item.file_size_bytes.toLocaleString()} bytes</span><small>{item.source_name} · {item.licence} · Version: {item.source_version}</small></div>
        <div className="geojson-inventory-item-status"><span>{item.integrity_status === "stored_bytes_match" ? "Stored checksum matches" : item.integrity_status === "stored_file_missing" ? "Stored file missing" : "Checksum mismatch"}</span><code>{item.sha256.slice(0, 12)}…</code></div>
        <small className="geojson-inventory-date">{new Date(item.inspected_at_utc).toLocaleString()}</small>
      </article>)}
      <p className="geojson-inventory-notice">Inventory entries are not verified datasets. Catalogue status remains unchanged until an independent review process is completed.</p>
    </div>
  </section>;
}
