import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { AlertCircle, CheckCircle2, ClipboardCheck } from "lucide-react";
import GeoJSONIntakeWorkbench from "./GeoJSONIntakeWorkbench";
import UnifiedDataQualityWorkbench from "./UnifiedDataQualityWorkbench";

type Check = { check_id: string; label: string; status: "pass" | "warning" | "fail" | "not_assessed"; detail: string };
type Report = {
  assessment_status: string;
  decision_gate: "hold" | "review_required";
  dataset_id: string;
  file_name: string;
  file_size_bytes: number;
  sha256_recorded: string;
  checksum_verified: boolean;
  checks: Check[];
  limitations: string[];
};
function validateDataQualityReport(value: unknown): Report {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error("Data-quality service returned an invalid report.");
  }
  const report = value as Record<string, unknown>;
  if (
    report.assessment_status !== "metadata_assessment" ||
    !["hold", "review_required"].includes(String(report.decision_gate)) ||
    typeof report.dataset_id !== "string" || !report.dataset_id.trim() ||
    typeof report.file_name !== "string" || !report.file_name.trim() ||
    !Number.isSafeInteger(report.file_size_bytes) || (report.file_size_bytes as number) <= 0 ||
    typeof report.sha256_recorded !== "string" || !/^[a-f0-9]{64}$/i.test(report.sha256_recorded) ||
    report.checksum_verified !== false ||
    !Array.isArray(report.checks) || !report.checks.length ||
    !Array.isArray(report.limitations) || !report.limitations.every(item => typeof item === "string" && item.trim())
  ) throw new Error("Data-quality report failed metadata, checksum-boundary or decision-gate validation.");

  const checks = report.checks.map((entry, index) => {
    if (typeof entry !== "object" || entry === null || Array.isArray(entry)) {
      throw new Error(`Data-quality check ${index + 1} is invalid.`);
    }
    const check = entry as Record<string, unknown>;
    if (
      typeof check.check_id !== "string" || !check.check_id.trim() ||
      typeof check.label !== "string" || !check.label.trim() ||
      !["pass", "warning", "fail", "not_assessed"].includes(String(check.status)) ||
      typeof check.detail !== "string" || !check.detail.trim()
    ) throw new Error(`Data-quality check ${index + 1} has invalid fields.`);
    return check as unknown as Check;
  });
  if (new Set(checks.map(check => check.check_id)).size !== checks.length) {
    throw new Error("Data-quality report contains duplicate check identifiers.");
  }
  return { ...report, checks } as unknown as Report;
}

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";
const optionalNumber = (value: FormDataEntryValue | null) => value === null || value === "" ? null : Number(value);
const optionalString = (value: FormDataEntryValue | null) => value === null || value === "" ? null : String(value);

export default function DataQualityWorkbench() {
  const [report, setReport] = useState<Report | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const requestInFlight = useRef(false);
  const requestController = useRef<AbortController | null>(null);

  useEffect(() => () => {
    requestController.current?.abort();
    requestController.current = null;
    requestInFlight.current = false;
  }, []);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (requestInFlight.current) return;
    requestInFlight.current = true;
    const controller = new AbortController();
    requestController.current = controller;
    setError("");
    setReport(null);
    setBusy(true);
    const form = new FormData(event.currentTarget);
    const body = {
      dataset_id: String(form.get("dataset_id")),
      file_name: String(form.get("file_name")),
      file_size_bytes: Number(form.get("file_size_bytes")),
      sha256: String(form.get("sha256")),
      retrieved_date: String(form.get("retrieved_date")),
      data_start: optionalString(form.get("data_start")),
      data_end: optionalString(form.get("data_end")),
      declared_crs: optionalString(form.get("declared_crs")),
      expected_crs: optionalString(form.get("expected_crs")),
      feature_count: optionalNumber(form.get("feature_count")),
      invalid_geometry_count: optionalNumber(form.get("invalid_geometry_count")),
      missing_required_count: optionalNumber(form.get("missing_required_count")),
      required_value_count: optionalNumber(form.get("required_value_count")),
      nodata_cell_count: optionalNumber(form.get("nodata_cell_count")),
      total_cell_count: optionalNumber(form.get("total_cell_count")),
    };
    const countChecks: Array<[string, number | null, number | null]> = [
      ["Invalid geometries", body.invalid_geometry_count, body.feature_count],
      ["Missing required values", body.missing_required_count, body.required_value_count],
      ["NoData cells", body.nodata_cell_count, body.total_cell_count],
    ];
    const impossibleCount = countChecks.find(([, observed, total]) =>
      observed !== null && total !== null && observed > total
    );
    if (impossibleCount) {
      setError(`${impossibleCount[0]} cannot exceed the corresponding total.`);
      requestInFlight.current = false;
      setBusy(false);
      return;
    }
    const suppliedCounts = [body.file_size_bytes, body.feature_count, body.invalid_geometry_count, body.missing_required_count, body.required_value_count, body.nodata_cell_count, body.total_cell_count].filter((value): value is number => value !== null);
    if (suppliedCounts.some(value => !Number.isSafeInteger(value) || value < 0) || body.file_size_bytes <= 0) {
      setError("File size and validation counts must be whole, non-negative safe integers. File size must be greater than zero.");
      requestInFlight.current = false;
      setBusy(false);
      return;
    }
    if (body.data_start && body.data_end && body.data_start > body.data_end) {
      setError("Observation start must be on or before the observation end.");
      requestInFlight.current = false;
      setBusy(false);
      return;
    }
    try {
      const response = await fetch(`${API_BASE}/api/v1/data-quality/assess`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
        signal: controller.signal,
      });
      const payload = await response.json() as unknown;
      if (!response.ok) {
        const detail = typeof payload === "object" && payload !== null
          ? (payload as { detail?: unknown }).detail
          : undefined;
        throw new Error(typeof detail === "string" ? detail : "Assessment request failed.");
      }
      setReport(validateDataQualityReport(payload));
    } catch (reason) {
      if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : "Assessment service unavailable.");
    } finally {
      if (requestController.current === controller) requestController.current = null;
      requestInFlight.current = false;
      if (!controller.signal.aborted) setBusy(false);
    }
  }
  return <><section className="panel quality-workbench" aria-busy={busy}>
    <div className="quality-heading"><div><span className="quality-eyebrow">DATA QUALITY REVIEW</span><h2>Metadata assessment</h2><p>Enter file details and results from completed validation checks.</p></div><div className="quality-heading-icon"><ClipboardCheck size={19}/></div></div>
    <form className="quality-form" onSubmit={submit} aria-busy={busy}><fieldset disabled={busy} className="quality-form-fields" onChange={() => { setReport(null); setError(""); }}>
      <div className="quality-form-section"><h3>File identity and provenance</h3><div className="quality-fields">
        <label>Dataset ID<input name="dataset_id" required maxLength={120} placeholder="e.g. worldpop-population"/></label>
        <label>File name<input name="file_name" required maxLength={255} placeholder="population_2025.tif"/></label>
        <label>File size (bytes)<input name="file_size_bytes" type="number" min="1" required placeholder="File size in bytes"/></label>
        <label>Retrieval date<input name="retrieved_date" type="date" required/></label>
        <label className="quality-field-wide">SHA-256 digest<input name="sha256" required pattern="[a-fA-F0-9]{64}" minLength={64} maxLength={64} placeholder="64 hexadecimal characters"/></label>
      </div></div>
      <div className="quality-form-section"><h3>Spatial and temporal reference</h3><div className="quality-fields">
        <label>Declared CRS<input name="declared_crs" placeholder="e.g. EPSG:4326"/></label>
        <label>Expected CRS<input name="expected_crs" placeholder="e.g. EPSG:4326"/></label>
        <label>Observation start<input name="data_start" type="date"/></label>
        <label>Observation end<input name="data_end" type="date"/></label>
      </div></div>
      <div className="quality-form-section"><h3>Validation summaries</h3><p>Enter counts from an independent validation report. Leave fields blank when a check has not been performed.</p><div className="quality-fields">
        <label>Feature count<input name="feature_count" type="number" min="0" placeholder="Vector datasets"/></label>
        <label>Invalid geometry count<input name="invalid_geometry_count" type="number" min="0" placeholder="Vector datasets"/></label>
        <label>Missing required values<input name="missing_required_count" type="number" min="0" placeholder="Attribute checks"/></label>
        <label>Total required values<input name="required_value_count" type="number" min="0" placeholder="Attribute checks"/></label>
        <label>NoData cell count<input name="nodata_cell_count" type="number" min="0" placeholder="Raster datasets"/></label>
        <label>Total raster cells<input name="total_cell_count" type="number" min="0" placeholder="Raster datasets"/></label>
      </div></div>
      <div className="quality-submit-row"><span>Blank checks are reported as not assessed.</span><button type="submit" disabled={busy}>{busy ? "Assessing…" : "Generate quality report"}</button></div>
    </fieldset></form>
    {error && <div className="quality-error" role="alert"><AlertCircle size={16}/>{error}</div>}
    {report && <div className="quality-report" role="region" aria-label="Data quality screening report" aria-live="polite">
      <div className="quality-report-title"><div><span className="quality-eyebrow">SCREENING REPORT</span><h3>{report.file_name}</h3><p>{report.dataset_id} · {report.file_size_bytes.toLocaleString()} bytes</p></div><span className={report.decision_gate === "hold" ? "quality-gate quality-gate--hold" : "quality-gate"}>{report.decision_gate === "hold" ? "Hold for correction" : "Manual review required"}</span></div>
      <div className="quality-check-list">{report.checks.map(check => <div className="quality-check" key={check.check_id}><span className={`quality-check-icon quality-check-icon--${check.status}`}>{check.status === "pass" ? <CheckCircle2 size={15}/> : check.status === "fail" ? <AlertCircle size={15}/> : <ClipboardCheck size={15}/>}</span><div><strong>{check.label}</strong><span>{check.detail}</span></div><em>{check.status.replace("_", " ")}</em></div>)}</div>
      <details className="quality-limitations"><summary>Assessment details</summary><ul>{report.limitations.map(item => <li key={item}>{item}</li>)}</ul><p>Recorded digest: <code>{report.sha256_recorded}</code></p><p>Checksum verified from file bytes: <strong>No</strong></p></details>
    </div>}
  </section><UnifiedDataQualityWorkbench /><GeoJSONIntakeWorkbench /></>;
}
