import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { AlertCircle, ClipboardCheck } from "lucide-react";

type UnifiedCheck = {
  check_id: string;
  category: string;
  status: "passed" | "review_required" | "hold" | "not_assessed";
  source_sha256: string;
  summary: string;
  limitations: string[];
  reviewed_by?: string | null;
  reviewed_at?: string | null;
};
type UnifiedReport = {
  record_type: string;
  overall_status: "hold" | "review_required" | "ready_for_analysis";
  required_categories: string[];
  missing_categories: string[];
  check_count: number;
  status_counts: Record<string, number>;
  checks: Array<UnifiedCheck & { declared_status: string; review_note: string | null }>;
  manifest_sha256: string | null;
  limitations: string[];
};

function validateUnifiedReport(value: unknown): UnifiedReport {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error("Unified quality API returned an invalid report.");
  }
  const report = value as Record<string, unknown>;
  const validStatuses = new Set(["passed", "review_required", "hold", "not_assessed"]);
  const requiredCategories = report.required_categories as unknown[];
  const missingCategories = report.missing_categories as unknown[];
  if (
    report.record_type !== "unified_data_quality_assessment" ||
    !["hold", "review_required", "ready_for_analysis"].includes(String(report.overall_status)) ||
    !Array.isArray(report.required_categories) ||
    !report.required_categories.every(item => typeof item === "string" && item.trim()) ||
    new Set(requiredCategories).size !== requiredCategories.length ||
    !Array.isArray(report.missing_categories) ||
    !report.missing_categories.every(item => typeof item === "string" && item.trim()) ||
    new Set(missingCategories).size !== missingCategories.length ||
    missingCategories.some(item => !requiredCategories.includes(item)) ||
    (report.overall_status === "ready_for_analysis" && missingCategories.length > 0) ||
    !Number.isInteger(report.check_count) ||
    !Array.isArray(report.checks) ||
    report.check_count !== report.checks.length ||
    typeof report.status_counts !== "object" || report.status_counts === null || Array.isArray(report.status_counts) ||
    !Array.isArray(report.limitations) ||
    !report.limitations.every(item => typeof item === "string") ||
    (report.manifest_sha256 !== null && (typeof report.manifest_sha256 !== "string" || !/^[a-f0-9]{64}$/i.test(report.manifest_sha256)))
  ) throw new Error("Unified quality report metadata or check count failed validation.");

  const checks = report.checks.map((entry, index) => {
    if (typeof entry !== "object" || entry === null || Array.isArray(entry)) {
      throw new Error(`Quality check ${index + 1} is invalid.`);
    }
    const check = entry as Record<string, unknown>;
    if (
      typeof check.check_id !== "string" || !check.check_id.trim() ||
      typeof check.category !== "string" || !check.category.trim() ||
      typeof check.status !== "string" || !validStatuses.has(check.status) ||
      typeof check.declared_status !== "string" || !validStatuses.has(check.declared_status) ||
      typeof check.source_sha256 !== "string" || !/^[a-f0-9]{64}$/i.test(check.source_sha256) ||
      typeof check.summary !== "string" ||
      !Array.isArray(check.limitations) || !check.limitations.every(item => typeof item === "string") ||
      (check.review_note !== null && typeof check.review_note !== "string") ||
      (check.reviewed_by !== undefined && check.reviewed_by !== null && typeof check.reviewed_by !== "string") ||
      (check.reviewed_at !== undefined && check.reviewed_at !== null && (typeof check.reviewed_at !== "string" || !Number.isFinite(Date.parse(check.reviewed_at))))
    ) throw new Error(`Quality check ${index + 1} has invalid metadata or provenance.`);
    return check as unknown as UnifiedReport["checks"][number];
  });
  if (new Set(checks.map(check => check.check_id)).size !== checks.length) {
    throw new Error("Unified quality report contains duplicate check IDs.");
  }
  const actualCounts = Object.fromEntries([...validStatuses].map(status => [
    status, checks.filter(check => check.status === status).length
  ]));
  const suppliedCounts = report.status_counts as Record<string, unknown>;
  if (Object.entries(actualCounts).some(([status, count]) => suppliedCounts[status] !== count)) {
    throw new Error("Unified quality status totals do not match the individual checks.");
  }
  return report as unknown as UnifiedReport;
}

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";
const example = {
  checks: [
    {
      check_id: "boundary-review-v1",
      category: "boundary",
      status: "passed",
      source_sha256: "REPLACE_WITH_THE_SUPPORTING_REPORT_SHA256",
      summary: "Describe the boundary QA report and review outcome.",
      limitations: ["Boundary legal authority has not been established."],
      reviewed_by: "Reviewer name",
      reviewed_at: "YYYY-MM-DD"
    }
  ]
};

export default function UnifiedDataQualityWorkbench() {
  const [manifest, setManifest] = useState(JSON.stringify({ checks: [] }, null, 2));
  const [report, setReport] = useState<UnifiedReport | null>(null);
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
    let payload: unknown;
    try {
      payload = JSON.parse(manifest);
    } catch {
      setError("The manifest is not valid JSON.");
      requestInFlight.current = false;
      return;
    }
    setBusy(true);
    try {
      const response = await fetch(`${API_BASE}/api/v1/data-quality/compile`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        signal: controller.signal,
      });
      const result = await response.json() as unknown;
      if (!response.ok) {
        const detail = typeof result === "object" && result !== null
          ? (result as { detail?: string }).detail
          : undefined;
        throw new Error(typeof detail === "string" ? detail : "Assessment request failed.");
      }
      setReport(validateUnifiedReport(result));
    } catch (reason) {
      if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : "Assessment service unavailable.");
    } finally {
      if (requestController.current === controller) requestController.current = null;
      requestInFlight.current = false;
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  return <section className="panel unified-quality-workbench" aria-busy={busy}>
    <div className="quality-heading">
      <div>
        <span className="quality-eyebrow">DATA QUALITY REVIEW</span>
        <h2>Data quality assessment</h2>
        <p>Submit one review record for each required category. Each record must reference its supporting report by SHA-256 digest.</p>
      </div>
      <div className="quality-heading-icon"><ClipboardCheck size={19}/></div>
    </div>
    <form className="quality-form" onSubmit={submit} aria-busy={busy}><fieldset disabled={busy} className="quality-form-fields">
      <div className="quality-form-section">
        <h3>Review manifest</h3>
        <p>Supply one check for each required category: boundary, raster_compatibility, provenance, temporal, units, coverage and analytical_fitness. Use the schema in schemas/data-quality-manifest.schema.json.</p>
        <label className="quality-field-wide">JSON manifest
          <textarea className="unified-quality-editor" value={manifest} onChange={event => { setReport(null); setError(""); setManifest(event.target.value); }} spellCheck={false} rows={12} aria-label="Unified data quality JSON manifest"/>
        </label>
        <div className="quality-submit-row">
          <button type="button" className="quality-secondary-button" onClick={() => { setReport(null); setError(""); setManifest(JSON.stringify(example, null, 2)); }}>Load example structure</button>
          <button type="submit" disabled={busy}>{busy ? "Compiling…" : "Compile assessment"}</button>
        </div>
      </div>
    </fieldset></form>
    {error && <div className="quality-error" role="alert"><AlertCircle size={16}/>{error}</div>}
    {report && <div className="quality-report" role="region" aria-label="Unified quality assessment result" aria-live="polite">
      <div className="quality-report-title">
        <div><span className="quality-eyebrow">ASSESSMENT RESULT</span><h3>{report.check_count} review records</h3><p>{report.missing_categories.length} required categories missing</p></div>
        <span className={`quality-gate ${report.overall_status === "hold" ? "quality-gate--hold" : report.overall_status === "ready_for_analysis" ? "quality-gate--ready" : ""}`}>{report.overall_status.replaceAll("_", " ")}</span>
      </div>
      <div className="unified-quality-counts">
        {Object.entries(report.status_counts).map(([status, count]) => <div key={status}><strong>{count}</strong><span>{status.replaceAll("_", " ")}</span></div>)}
      </div>
      {report.missing_categories.length > 0 && <p className="unified-quality-missing"><strong>Missing:</strong> {report.missing_categories.join(", ")}</p>}
      <div className="quality-check-list">
        {report.checks.map(check => <div className="quality-check" key={check.check_id}><span className="quality-check-icon"><ClipboardCheck size={15}/></span><div><strong>{check.category.replaceAll("_", " ")}</strong><span>{check.summary}{check.review_note ? ` ${check.review_note}` : ""}</span></div><em>{check.status.replaceAll("_", " ")}</em></div>)}
      </div>
      <details className="quality-limitations"><summary>Assessment details</summary><ul>{report.limitations.map(item => <li key={item}>{item}</li>)}</ul>{report.manifest_sha256 && <p>Manifest SHA-256: <code>{report.manifest_sha256}</code></p>}<button type="button" className="quality-secondary-button" onClick={() => { const snapshot = { exported_at: new Date().toISOString(), export_type: "unified_data_quality_assessment", report, interpretation: "A compiled attestation summary does not independently verify source files or certify scientific fitness." }; const blob = new Blob([JSON.stringify(snapshot, null, 2)], { type: "application/json;charset=utf-8" }); const url = URL.createObjectURL(blob); const link = document.createElement("a"); link.href = url; link.download = "urban-heat-unified-quality-assessment.json"; document.body.appendChild(link); link.click(); link.remove(); URL.revokeObjectURL(url); }}>Export assessment JSON</button></details>
    </div>}
  </section>;
}
