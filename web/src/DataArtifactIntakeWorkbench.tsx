import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { AlertCircle, FileUp, RefreshCw } from "lucide-react";
import { useAuth } from "./auth/AuthContext";

type ArtifactRecord = {
  dataset_id: string;
  original_filename: string;
  profile: string;
  profile_report?: { status: string; profile_label: string; blocking_issues: string[]; unverified_declarations: string[]; pixel_values_inspected?: boolean; pixel_value_scope?: string; checks: Array<{check:string;status:string;observed?:unknown;expected?:string}> };
  source_name: string;
  source_version: string;
  file_size_bytes: number;
  sha256: string;
  integrity_status: "stored_bytes_match" | "stored_file_missing" | "stored_bytes_mismatch";
  inspection: Record<string, unknown>;
  inspected_at_utc: string;
};
type GridComparison = {
  dataset_id: string;
  profile: string;
  status: string;
  grid_aligned: boolean;
  action: string;
  candidate_crs?: string;
  reference_crs?: string;
  candidate_resolution?: number[];
  reference_resolution?: number[];
  candidate_dimensions?: { width?: number; height?: number };
  reference_dimensions?: { width?: number; height?: number };
  same_dimensions?: boolean;
  bounds_overlap?: { intersects: boolean; bounds: number[] | null } | null;
  origin_offset_pixels?: { columns: number; rows: number };
  validation_evidence?: {
    schema_version: string;
    captured_at_utc: string;
    evidence_status: string;
    approval_granted: boolean;
    evidence_sha256: string;
    candidate: { dataset_id: string; sha256: string; source_version: string; profile_status?: string };
    reference: { dataset_id: string; sha256: string; source_version?: string; profile_status?: string };
    limitations: string[];
  };
  validity_support?: {
    status: string;
    overlap_pixel_count?: number;
    candidate_valid_pixel_count?: number;
    reference_valid_pixel_count?: number;
    both_valid_pixel_count?: number;
    either_valid_pixel_count?: number;
    shared_valid_fraction?: number;
    jaccard_valid_support?: number | null;
    notice?: string;
  };
};
type ReviewEvent = { version: number; reviewer: string; reviewer_roles?: string[]; identity_verified?: boolean; disposition: string; reason: string; reviewed_at_utc: string; event_sha256: string; evidence_sha256: string };
type ReviewHistory = { current_version: number; verified: boolean; events: ReviewEvent[] };
type ArtifactReport = ArtifactRecord & {
  grid_compatibility?: {
    status: string;
    compared_dataset_count: number;
    excluded_reference_count: number;
    notice: string;
    comparisons: GridComparison[];
  } | null;
  decision_gate: "hold" | "review_required";
  stored_bytes_verified: true;
  limitations: string[];
};
const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

function validateArtifactInventory(value: unknown): ArtifactRecord[] {
  if (typeof value !== "object" || value === null || Array.isArray(value) || !Array.isArray((value as Record<string, unknown>).records)) {
    throw new Error("Artifact inventory response did not contain a record list.");
  }
  const records = (value as { records: unknown[] }).records.map((entry, index) => {
    if (typeof entry !== "object" || entry === null || Array.isArray(entry)) {
      throw new Error(`Artifact inventory record ${index + 1} is invalid.`);
    }
    const row = entry as Record<string, unknown>;
    if (
      typeof row.dataset_id !== "string" || !row.dataset_id.trim() ||
      typeof row.original_filename !== "string" || !row.original_filename.trim() ||
      typeof row.profile !== "string" || !row.profile.trim() ||
      typeof row.source_name !== "string" || typeof row.source_version !== "string" ||
      !Number.isSafeInteger(row.file_size_bytes) || (row.file_size_bytes as number) < 0 ||
      typeof row.sha256 !== "string" || !/^[a-f0-9]{64}$/i.test(row.sha256) ||
      !["stored_bytes_match", "stored_file_missing", "stored_bytes_mismatch"].includes(String(row.integrity_status)) ||
      typeof row.inspection !== "object" || row.inspection === null || Array.isArray(row.inspection) ||
      typeof row.inspected_at_utc !== "string" || Number.isNaN(Date.parse(row.inspected_at_utc))
    ) throw new Error(`Artifact inventory record ${index + 1} has invalid identity, checksum or inspection metadata.`);
    return row as unknown as ArtifactRecord;
  });
  if (new Set(records.map(record => record.dataset_id)).size !== records.length) {
    throw new Error("Artifact inventory contains duplicate dataset identifiers.");
  }
  return records;
}

function validateReviewHistory(value: unknown, datasetId: string): ReviewHistory {
  if (typeof value !== "object" || value === null || Array.isArray(value)) throw new Error("Review history response is invalid.");
  const payload = value as Record<string, unknown>;
  if (payload.dataset_id !== datasetId || payload.verified !== true || !Number.isSafeInteger(payload.current_version) ||
    (payload.current_version as number) < 0 || !Array.isArray(payload.events) ||
    payload.events.length !== payload.current_version) throw new Error("Review history metadata failed validation.");
  const events = payload.events.map((entry, index): ReviewEvent => {
    if (typeof entry !== "object" || entry === null || Array.isArray(entry)) throw new Error("Review event " + (index + 1) + " is invalid.");
    const event = entry as Record<string, unknown>;
    if (event.version !== index + 1 || typeof event.reviewer !== "string" || !event.reviewer.trim() ||
      !Array.isArray(event.reviewer_roles) || !event.reviewer_roles.every(role => typeof role === "string" && role.trim()) ||
      event.identity_verified !== true || typeof event.disposition !== "string" ||
      !["approve_screening_evidence", "reject_screening_evidence", "request_revision"].includes(event.disposition) ||
      typeof event.reason !== "string" || !event.reason.trim() || typeof event.reviewed_at_utc !== "string" ||
      Number.isNaN(Date.parse(event.reviewed_at_utc)) || typeof event.event_sha256 !== "string" || !/^[a-f0-9]{64}$/i.test(event.event_sha256) ||
      typeof event.evidence_sha256 !== "string" || !/^[a-f0-9]{64}$/i.test(event.evidence_sha256)) {
      throw new Error("Review event " + (index + 1) + " failed metadata validation.");
    }
    return event as unknown as ReviewEvent;
  });
  return { current_version: payload.current_version as number, verified: true, events };
}
async function readIntakeFailure(response: Response, fallback: string): Promise<{message: string; code?: string}> {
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

export default function DataArtifactIntakeWorkbench() {
  const [records, setRecords] = useState<ArtifactRecord[]>([]);
  const [report, setReport] = useState<ArtifactReport | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const submitInFlight = useRef(false);
  const reviewInFlight = useRef(false);
  const historyRequestIds = useRef<Record<string, number>>({});
  const historyControllers = useRef<Record<string, AbortController>>({});
  const reviewController = useRef<AbortController | null>(null);
  const [profile, setProfile] = useState("generic");
  const { session, user, roles, loading: authLoading } = useAuth();
  const canReview = roles.includes("artifact_reviewer") || roles.includes("artifact_approver");
  const canApprove = roles.includes("artifact_approver");
  const [reviewReason, setReviewReason] = useState("");
  const [reviewDisposition, setReviewDisposition] = useState("approve_screening_evidence");
  const [reviewBusy, setReviewBusy] = useState(false);
  const [reviewMessage, setReviewMessage] = useState("");
  const [reviewHistories, setReviewHistories] = useState<Record<string, ReviewHistory>>({});
  const [storageUnavailable, setStorageUnavailable] = useState(false);
  const [inventoryLoading, setInventoryLoading] = useState(false);

  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    if (authLoading) {
      setInventoryLoading(true);
      return () => { active = false; };
    }
    if (!session?.access_token) {
      setRecords([]);
      setInventoryLoading(false);
      setError("Sign in with a verified account to access the data-intake register.");
      return () => { active = false; };
    }
    setInventoryLoading(true);
    fetch(`${API_BASE}/api/v1/data-intake/artifacts`, {
      signal: controller.signal,
      headers: {Authorization: `Bearer ${session.access_token}`},
    })
      .then(async response => {
        if (!response.ok) {
          const failure = await readIntakeFailure(response, "Artifact inventory is unavailable.");
          if (active && failure.code === "durable_artifact_storage_unavailable") setStorageUnavailable(true);
          throw new Error(failure.message);
        }
        if (active) setStorageUnavailable(false);
        return await response.json() as unknown;
      })
      .then(payload => { if (active) { setRecords(validateArtifactInventory(payload)); setError(""); } })
      .catch(reason => { if (active) setError(reason instanceof Error ? reason.message : "Unable to load artifact inventory."); })
      .finally(() => { if (active) setInventoryLoading(false); });
    return () => { active = false; controller.abort(); };
  }, [refresh, session?.access_token, authLoading]);

  useEffect(() => () => {
    Object.values(historyControllers.current).forEach(controller => controller.abort());
    historyControllers.current = {};
    reviewController.current?.abort();
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitInFlight.current) return;
    setError("");
    setReport(null);
    const form = event.currentTarget;
    const selected = form.elements.namedItem("file");
    const file = selected instanceof HTMLInputElement ? selected.files?.[0] : undefined;
    if (!session?.access_token) { setError("Sign in with a verified account before uploading data."); return; }
    if (storageUnavailable) { setError("Data-intake storage is disabled on this deployment. No file was saved."); return; }
    if (!file) { setError("Select a CSV or GeoTIFF file."); return; }
    if (file.size > 50 * 1024 * 1024) { setError("The file exceeds the 50 MiB limit."); return; }
    submitInFlight.current = true;
    setBusy(true);
    try {
      const response = await fetch(`${API_BASE}/api/v1/data-intake/artifacts`, { method: "POST", headers: session?.access_token ? { Authorization: `Bearer ${session.access_token}` } : {}, body: new FormData(form) });
      if (!response.ok) {
        const failure = await readIntakeFailure(response, "Artifact intake failed.");
        if (failure.code === "durable_artifact_storage_unavailable") setStorageUnavailable(true);
        throw new Error(failure.message);
      }
      const payload = await response.json() as ArtifactReport;
      setReport(payload);
      form.reset();
      setRefresh(value => value + 1);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Artifact intake service unavailable.");
    } finally {
      submitInFlight.current = false;
      setBusy(false);
    }
  }

  async function submitEvidenceReview(event: FormEvent<HTMLFormElement>, comparison: GridComparison) {
    event.preventDefault();
    if (!report || !comparison.validation_evidence || !session?.access_token || reviewInFlight.current) return;
    reviewInFlight.current = true;
    reviewController.current?.abort();
    const controller = new AbortController();
    reviewController.current = controller;
    setReviewBusy(true);
    setReviewMessage("");
    try {
      const historyResponse = await fetch(`${API_BASE}/api/v1/data-intake/artifacts/${encodeURIComponent(report.dataset_id)}/reviews`, {
        signal: controller.signal,
        headers: {Authorization: `Bearer ${session.access_token}`},
      });
      if (!historyResponse.ok) throw new Error("Unable to load the current review version.");
      const history = validateReviewHistory(await historyResponse.json() as unknown, report.dataset_id);
      const response = await fetch(`${API_BASE}/api/v1/data-intake/artifacts/${encodeURIComponent(report.dataset_id)}/reviews`, {
        method: "POST",
        signal: controller.signal,
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${session.access_token}` },
        body: JSON.stringify({
          disposition: reviewDisposition, reason: reviewReason,
          evidence_sha256: comparison.validation_evidence.evidence_sha256,
          candidate_sha256: comparison.validation_evidence.candidate.sha256,
          expected_version: history.current_version,
        }),
      });
      const payload = await response.json() as unknown;
      if (typeof payload !== "object" || payload === null || Array.isArray(payload)) {
        throw new Error("Reviewer decision response is invalid.");
      }
      const result = payload as Record<string, unknown>;
      if (!response.ok) {
        throw new Error(typeof result.detail === "string" ? result.detail : "Reviewer decision was not saved.");
      }
      if (!Number.isSafeInteger(result.version) || (result.version as number) < 1 ||
        typeof result.event_sha256 !== "string" || !/^[a-f0-9]{64}$/i.test(result.event_sha256)) {
        throw new Error("Reviewer decision response failed version and event-checksum validation.");
      }
      setReviewMessage(`Decision recorded as version ${result.version}. Event SHA-256: ${result.event_sha256}`);
      setReviewReason("");
      const refreshed = await fetch(`${API_BASE}/api/v1/data-intake/artifacts/${encodeURIComponent(report.dataset_id)}/reviews`, {
        signal: controller.signal,
        headers: {Authorization: `Bearer ${session.access_token}`},
      });
      if (refreshed.ok) {
        const saved = validateReviewHistory(await refreshed.json() as unknown, report.dataset_id);
        setReviewHistories(current => ({ ...current, [report.dataset_id]: saved }));
      }
    } catch (reason) {
      if (!controller.signal.aborted) setReviewMessage(reason instanceof Error ? reason.message : "Reviewer decision failed.");
    } finally {
      if (reviewController.current === controller) reviewController.current = null;
      reviewInFlight.current = false;
      setReviewBusy(false);
    }
  }

  async function loadReviewHistory(datasetId: string) {
    historyControllers.current[datasetId]?.abort();
    const controller = new AbortController();
    historyControllers.current[datasetId] = controller;
    const requestId = (historyRequestIds.current[datasetId] ?? 0) + 1;
    historyRequestIds.current[datasetId] = requestId;
    try {
      const response = await fetch(`${API_BASE}/api/v1/data-intake/artifacts/${encodeURIComponent(datasetId)}/reviews`, {
        signal: controller.signal,
        headers: session?.access_token ? {Authorization: `Bearer ${session.access_token}`} : {},
      });
      const body = await response.json() as unknown;
      if (!response.ok) {
        const detail = typeof body === "object" && body !== null && "detail" in body && typeof body.detail === "string" ? body.detail : "Review history is unavailable.";
        throw new Error(detail);
      }
      const payload = validateReviewHistory(body, datasetId);
      if (historyRequestIds.current[datasetId] === requestId) {
        setReviewHistories(current => ({ ...current, [datasetId]: payload }));
      }
    } catch (reason) {
      if (!controller.signal.aborted && historyRequestIds.current[datasetId] === requestId) {
        setError(reason instanceof Error ? reason.message : "Unable to load review history.");
      }
    } finally {
      if (historyControllers.current[datasetId] === controller) delete historyControllers.current[datasetId];
    }
  }

  return <section className="panel geojson-intake-workbench" aria-busy={busy || reviewBusy}>
    <div className="quality-heading">
      <div><span className="quality-eyebrow">FILE-AWARE DATA INTAKE</span><h2>Upload raster and tabular data</h2><p>Register CSV tables and GeoTIFF candidates with source version, SHA-256 and a persisted review record.</p></div>
      <div className="quality-heading-actions">
        <button type="button" className="button button--secondary" onClick={() => setRefresh(value => value + 1)} disabled={inventoryLoading || authLoading || !session}><RefreshCw size={14}/>{inventoryLoading ? "Refreshing…" : "Refresh inventory"}</button>
        <div className="quality-heading-icon"><FileUp size={19}/></div>
      </div>
    </div>
    <div className="quality-auth-state" role="status" aria-live="polite"><strong>{authLoading ? "Checking Supabase session…" : user ? `Signed in as ${user.email ?? user.id}` : "Sign in required for verified data intake"}</strong><span>{user ? (roles.length ? `Account roles: ${roles.join(", ")}` : "Your account has no artifact review role. Uploads remain attributed to your verified account.") : "Use the account control in the top bar. Anonymous uploads are disabled in this workspace."}</span></div>
    {storageUnavailable ? (
      <div className="quality-error" role="status">Data-intake uploads and review manifests are disabled on this deployment until durable object storage is configured. No file was saved.</div>
    ) : (
    <form className="quality-form" onSubmit={submit} aria-busy={busy}>
      <div className="quality-form-section"><h3>File and dataset identity</h3><div className="quality-fields">
        <label>Dataset validation profile<select name="profile" value={profile} onChange={event => setProfile(event.target.value)}><option value="generic">Generic structure review</option><option value="worldpop_population_raster">WorldPop population raster</option><option value="worldpop_population_table">WorldPop population table</option><option value="landsat_lst_raster">Landsat surface-temperature raster</option><option value="landsat_scene_table">Landsat scene inventory table</option><option value="sentinel2_ndvi_raster">Sentinel-2 NDVI raster</option><option value="sentinel2_ndvi_table">Sentinel-2 NDVI planning-area table</option><option value="worldcover_class_raster">ESA WorldCover classification raster</option><option value="worldcover_class_table">ESA WorldCover planning-area class table</option></select></label>
        <label>Dataset ID<input name="dataset_id" required maxLength={120} pattern="[A-Za-z0-9][A-Za-z0-9._-]{0,119}" placeholder="e.g. worldpop-blantyre-2025"/></label>
        <label className="quality-field-wide">CSV or GeoTIFF file<input name="file" type="file" accept=".csv,.tif,.tiff,text/csv,image/tiff" required disabled={busy || authLoading || !session || storageUnavailable}/></label>
      </div></div>
      <div className="quality-form-section"><h3>Source provenance</h3><div className="quality-fields">
        <label>Source or custodian<input name="source_name" required maxLength={200}/></label>
        <label>Licence<input name="licence" required maxLength={120}/></label>
        <label>Source version or release<input name="source_version" required maxLength={200}/></label>
        <label className="quality-field-wide">Source URL<input name="source_url" type="url" required placeholder="https://..."/></label>
        <label className="quality-field-wide">Intended use<input name="intended_use" required maxLength={500}/></label>
      </div></div>
      {profile !== "generic" && <div className="quality-form-section"><h3>Dataset-specific declarations</h3><p>Enter metadata from the source documentation or original sidecar. Record the values supplied by the source documentation or original sidecar.</p><div className="quality-fields">
        {(profile.startsWith("worldpop_")) && <><label>Source product<input name="source_product" defaultValue="WorldPop Global2 R2025A"/></label><label>Data year<input name="data_year" inputMode="numeric" placeholder="2025"/></label></>}
        {profile === "worldpop_population_raster" && <><label>Spatial resolution<select name="spatial_resolution" defaultValue=""><option value="">Select resolution</option><option value="100m">100 m</option><option value="1km">1 km</option></select></label><label>Raster variable<input name="raster_variable" defaultValue="population"/></label><label>Units<input name="units" defaultValue="people_per_cell"/></label><label>NoData value<input name="nodata_value" placeholder="-99999"/></label><label className="quality-field-wide">Source boundary SHA-256<input name="boundary_sha256" placeholder="64 hexadecimal characters"/></label></>}
        {profile === "worldpop_population_table" && <label>Population type<input name="population_type" placeholder="Total population, age/sex layer, etc."/></label>}
        {profile === "landsat_lst_raster" && <><label>Source product<input name="source_product" defaultValue="Landsat Collection 2 Level-2"/></label><label>Scene ID<input name="scene_id"/></label><label>Acquisition date<input name="acquired_at" type="date"/></label><label>Platform<input name="platform" placeholder="Landsat 8 or Landsat 9"/></label><label>Raster variable<input name="raster_variable" defaultValue="surface_temperature"/></label><label>STAC band asset<input name="band_asset" defaultValue="lwir11"/></label><label>Units<select name="units" defaultValue=""><option value="">Select units</option><option value="scaled_dn">Scaled DN</option><option value="kelvin">Kelvin</option><option value="degrees_celsius">Degrees Celsius</option></select></label><label>QA assets<input name="qa_assets" placeholder="qa_pixel, qa_radsat, st_qa"/></label><label className="quality-field-wide">Source boundary SHA-256<input name="boundary_sha256" placeholder="64 hexadecimal characters"/></label></>}
        {profile === "landsat_scene_table" && <><label>Source product<input name="source_product" defaultValue="Landsat Collection 2 Level-2"/></label><label>STAC collection<input name="stac_collection" defaultValue="landsat-c2-l2"/></label></>}
        {profile === "sentinel2_ndvi_raster" && <><label>Source product<input name="source_product" defaultValue="Sentinel-2"/></label><label>Scene ID<input name="scene_id"/></label><label>Acquisition date<input name="acquired_at" type="date"/></label><label>Raster variable<input name="raster_variable" defaultValue="ndvi"/></label><label>Red asset<input name="red_asset" defaultValue="B04"/></label><label>NIR asset<input name="nir_asset" defaultValue="B08"/></label><label>Cloud mask asset<input name="cloud_mask_asset" defaultValue="SCL"/></label><label className="quality-field-wide">Source boundary SHA-256<input name="boundary_sha256" placeholder="64 hexadecimal characters"/></label></>}
        {profile === "sentinel2_ndvi_table" && <><label>Source product<input name="source_product" defaultValue="Sentinel-2"/></label><label>Index definition<input name="index_definition" defaultValue="(B08-B04)/(B08+B04)"/></label><label>Cloud mask asset<input name="cloud_mask_asset" defaultValue="SCL"/></label></>}
        {profile === "worldcover_class_raster" && <><label>Source product<input name="source_product" defaultValue="ESA WorldCover"/></label><label>Classification year<input name="classification_year" defaultValue="2021"/></label><label>WorldCover version<input name="worldcover_version" defaultValue="v200"/></label><label>Spatial resolution<input name="spatial_resolution" defaultValue="10m"/></label><label>Raster variable<input name="raster_variable" defaultValue="land_cover_class"/></label><label>Class scheme<input name="class_scheme" defaultValue="ESA_WorldCover_11_class"/></label><label className="quality-field-wide">Source boundary SHA-256<input name="boundary_sha256" placeholder="64 hexadecimal characters"/></label></>}
        {profile === "worldcover_class_table" && <><label>Source product<input name="source_product" defaultValue="ESA WorldCover"/></label><label>Classification year<input name="classification_year" defaultValue="2021"/></label><label>WorldCover version<input name="worldcover_version" defaultValue="v200"/></label></>}
      </div></div>}
      <div className="quality-submit-row"><span>CSV / GeoTIFF · maximum 50 MiB · HTTPS source required</span><button type="submit" disabled={busy || authLoading || !session}>{busy ? "Inspecting and storing…" : "Inspect and upload file"}</button></div>
    </form>
    )}
    {error && <div className="quality-error" role="alert"><AlertCircle size={16}/>{error}</div>}
    {report && <div className="quality-report" role="region" aria-label="Uploaded file inspection report" aria-live="polite">
      <div className="quality-report-title"><div><span className="quality-eyebrow">FILE INSPECTION RESULT</span><h3>{report.original_filename}</h3><p>{report.dataset_id} · {report.file_size_bytes.toLocaleString()} bytes · {String(report.inspection.format ?? "file")}</p></div><span className="quality-gate">{report.decision_gate === "hold" ? "Hold for correction" : "Independent review required"}</span></div>
      <div className="quality-limitations"><strong>SHA-256 checksum</strong><p><code>{report.sha256}</code></p><strong>Dataset profile</strong><p>{report.profile_report?.profile_label}: {report.profile_report?.status ?? "not reported"}</p>{report.profile_report?.blocking_issues?.length ? <ul>{report.profile_report.blocking_issues.map(item => <li key={item}>{item}</li>)}</ul> : null}{report.profile_report?.checks?.length ? <><strong>File and boundary checks</strong><ul>{report.profile_report.checks.map(item => <li key={item.check}><span>{item.status === "pass" ? "Passed" : item.status === "fail" ? "Failed" : item.status === "declared_unverified" ? "Declared, not independently verified" : item.status}: {item.check}</span>{item.expected ? <small>Expected: {item.expected}</small> : null}{item.observed !== undefined ? <small>Observed: {typeof item.observed === "string" ? item.observed : JSON.stringify(item.observed)}</small> : null}</li>)}</ul></> : null}<strong>Inspection summary</strong>{report.inspection.raster_metadata_status === "inspected" ? <p>GeoTIFF metadata read from file.</p> : null}{report.profile_report?.pixel_values_inspected ? <p>Pixel screening: {report.profile_report.pixel_value_scope}</p> : null}{report.grid_compatibility ? <><strong>Cross-dataset grid compatibility</strong><p>{report.grid_compatibility.compared_dataset_count} checksum-verified raster comparison(s); {report.grid_compatibility.excluded_reference_count} reference(s) excluded.</p>{report.grid_compatibility.comparisons.length ? <ul>{report.grid_compatibility.comparisons.map(item => <li key={item.dataset_id}><span>{item.dataset_id}: {item.status.replaceAll("_", " ")}</span><small>Resolution: {item.candidate_resolution?.join(" × ") ?? "unknown"} vs {item.reference_resolution?.join(" × ") ?? "unknown"}; dimensions: {item.candidate_dimensions?.width ?? "?"} × {item.candidate_dimensions?.height ?? "?"} vs {item.reference_dimensions?.width ?? "?"} × {item.reference_dimensions?.height ?? "?"}; extent overlap: {item.bounds_overlap ? (item.bounds_overlap.intersects ? "yes" : "no") : "unknown"}.</small><small>{item.action}</small>{item.validity_support ? <small>Valid-data mask overlap: {item.validity_support.status.replaceAll("_", " ")}; shared valid fraction: {item.validity_support.shared_valid_fraction ?? "not calculated"}; Jaccard support: {item.validity_support.jaccard_valid_support ?? "not calculated"}; shared valid pixels: {item.validity_support.both_valid_pixel_count?.toLocaleString() ?? "not calculated"} / {item.validity_support.overlap_pixel_count?.toLocaleString() ?? "not calculated"}.</small> : null}{item.validation_evidence ? <><small>Evidence snapshot: {item.validation_evidence.evidence_status}; captured {new Date(item.validation_evidence.captured_at_utc).toLocaleString()}.</small><small>Evidence SHA-256: <code>{item.validation_evidence.evidence_sha256}</code></small><small>Candidate {item.validation_evidence.candidate.dataset_id} ({item.validation_evidence.candidate.profile_status ?? "status unavailable"}) · reference {item.validation_evidence.reference.dataset_id} ({item.validation_evidence.reference.profile_status ?? "status unavailable"}). Scientific approval granted: no.</small><form className="quality-fields" onSubmit={event => submitEvidenceReview(event, item)}><label>Decision<select value={reviewDisposition} onChange={event => setReviewDisposition(event.target.value)}><option value="approve_screening_evidence" disabled={!canApprove}>Approve screening evidence record</option><option value="reject_screening_evidence">Reject screening evidence record</option><option value="request_revision">Request revision</option></select></label><label className="quality-field-wide">Review rationale<textarea value={reviewReason} onChange={event => setReviewReason(event.target.value)} required minLength={10} maxLength={4000}/></label><div className="quality-submit-row"><button type="submit" disabled={reviewBusy || !session || !canReview || (reviewDisposition === "approve_screening_evidence" && !canApprove) || !reviewReason.trim()}>{reviewBusy ? "Saving decision…" : "Record reviewer decision"}</button></div></form></> : null}</li>)}</ul> : <p>No matching, checksum-verified raster reference was available.</p>}<small>{report.grid_compatibility.notice}</small></> : null}<pre>{JSON.stringify(report.inspection, null, 2)}</pre><strong>Validation boundaries</strong><ul>{report.limitations.map(item => <li key={item}>{item}</li>)}</ul></div>
      {reviewMessage && <p role="status">{reviewMessage}</p>}
      {reviewHistories[report.dataset_id] && <div><strong>Verified reviewer history · version {reviewHistories[report.dataset_id].current_version}</strong><ul>{reviewHistories[report.dataset_id].events.map(event => <li key={event.event_sha256}>{event.version}. {event.disposition.replaceAll("_", " ")} by {event.reviewer} ({event.reviewer_roles?.join(", ") ?? "role unavailable"}) · {new Date(event.reviewed_at_utc).toLocaleString()} · {event.reason}<small>Event hash: <code>{event.event_sha256}</code></small></li>)}</ul></div>}
    </div>}
    <div className="geojson-inventory" aria-busy={busy || inventoryLoading}>
      <div className="geojson-inventory-heading"><div><span className="quality-eyebrow">PERSISTED INTAKE REGISTER</span><h3>Uploaded raster and tabular files</h3><p>Stored checksums are recomputed whenever the inventory loads.</p></div><span>{records.length} records</span></div>
      {inventoryLoading && <p className="geojson-inventory-empty" role="status" aria-live="polite">Loading persisted intake records…</p>}
      {!inventoryLoading && !storageUnavailable && !error && records.length === 0 && <p className="geojson-inventory-empty">No raster or tabular files have been uploaded.</p>}
      {!inventoryLoading && records.map(item => <article className="geojson-inventory-item" key={item.dataset_id}>
        <div className="geojson-inventory-item-main"><strong>{item.dataset_id}</strong><span>{item.original_filename} · {item.profile} · {item.file_size_bytes.toLocaleString()} bytes</span><small>{item.source_name} · Version: {item.source_version}</small></div>
        <div className="geojson-inventory-item-status"><span>{item.integrity_status === "stored_bytes_match" ? "Stored checksum matches" : item.integrity_status === "stored_file_missing" ? "Stored file missing" : "Checksum mismatch"}</span><code>{item.sha256.slice(0, 12)}…</code></div>
        <small className="geojson-inventory-date">{new Date(item.inspected_at_utc).toLocaleString()}</small><button type="button" onClick={() => loadReviewHistory(item.dataset_id)}>Load reviewer history</button>{reviewHistories[item.dataset_id] && <div><small>History integrity: {reviewHistories[item.dataset_id].verified ? "verified" : "failed"} · {reviewHistories[item.dataset_id].current_version} decision(s)</small><ul>{reviewHistories[item.dataset_id].events.map(event => <li key={event.event_sha256}>{event.version}. {event.disposition.replaceAll("_", " ")} · {event.reviewer} ({event.reviewer_roles?.join(", ") ?? "role unavailable"}) · {event.reason}</li>)}</ul></div>}
      </article>)}
    </div>
  </section>;
}
