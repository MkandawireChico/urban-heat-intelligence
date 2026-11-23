import { useState } from "react";
import type { FormEvent } from "react";
import { AlertCircle, ClipboardCheck, ShieldAlert } from "lucide-react";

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

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setReport(null);
    let payload: unknown;
    try {
      payload = JSON.parse(manifest);
    } catch {
      setError("The manifest is not valid JSON.");
      return;
    }
    setBusy(true);
    try {
      const response = await fetch(`${API_BASE}/api/v1/data-quality/compile`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      const result = await response.json() as UnifiedReport | { detail?: string };
      if (!response.ok) {
        throw new Error("detail" in result && result.detail ? result.detail : "Assessment request failed.");
      }
      setReport(result as UnifiedReport);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Assessment service unavailable.");
    } finally {
      setBusy(false);
    }
  }

  return <section className="panel unified-quality-workbench">
    <div className="quality-heading">
      <div>
        <span className="quality-eyebrow">CROSS-DATASET GOVERNANCE</span>
        <h2>Unified quality assessment</h2>
        <p>Compile seven independent review records. Each record points to a supporting report by its SHA-256 digest.</p>
      </div>
      <div className="quality-heading-icon"><ClipboardCheck size={19}/></div>
    </div>
    <div className="quality-caveat">
      <ShieldAlert size={17}/>
      <span>The compiler checks attestations, not source files. A ready result is a screening gate. It does not verify evidence, certify scientific fitness or approve catalogue promotion.</span>
    </div>
    <form className="quality-form" onSubmit={submit}>
      <div className="quality-form-section">
        <h3>Review manifest</h3>
        <p>Supply one check for each required category: boundary, raster_compatibility, provenance, temporal, units, coverage and analytical_fitness. Use the schema in schemas/data-quality-manifest.schema.json.</p>
        <label className="quality-field-wide">JSON manifest
          <textarea className="unified-quality-editor" value={manifest} onChange={event => setManifest(event.target.value)} spellCheck={false} rows={12} aria-label="Unified data quality JSON manifest"/>
        </label>
        <div className="quality-submit-row">
          <button type="button" className="quality-secondary-button" onClick={() => setManifest(JSON.stringify(example, null, 2))}>Load example structure</button>
          <button type="submit" disabled={busy}>{busy ? "Compiling…" : "Compile assessment"}</button>
        </div>
      </div>
    </form>
    {error && <div className="quality-error" role="alert"><AlertCircle size={16}/>{error}</div>}
    {report && <div className="quality-report" aria-live="polite">
      <div className="quality-report-title">
        <div><span className="quality-eyebrow">UNIFIED SCREENING RESULT</span><h3>{report.check_count} review records</h3><p>{report.missing_categories.length} required categories missing</p></div>
        <span className={`quality-gate ${report.overall_status === "hold" ? "quality-gate--hold" : report.overall_status === "ready_for_analysis" ? "quality-gate--ready" : ""}`}>{report.overall_status.replaceAll("_", " ")}</span>
      </div>
      <div className="unified-quality-counts">
        {Object.entries(report.status_counts).map(([status, count]) => <div key={status}><strong>{count}</strong><span>{status.replaceAll("_", " ")}</span></div>)}
      </div>
      {report.missing_categories.length > 0 && <p className="unified-quality-missing"><strong>Missing:</strong> {report.missing_categories.join(", ")}</p>}
      <div className="quality-check-list">
        {report.checks.map(check => <div className="quality-check" key={check.check_id}><span className="quality-check-icon"><ClipboardCheck size={15}/></span><div><strong>{check.category.replaceAll("_", " ")}</strong><span>{check.summary}{check.review_note ? ` ${check.review_note}` : ""}</span></div><em>{check.status.replaceAll("_", " ")}</em></div>)}
      </div>
      <div className="quality-limitations"><strong>Assessment limits</strong><ul>{report.limitations.map(item => <li key={item}>{item}</li>)}</ul>{report.manifest_sha256 && <p>Manifest SHA-256: <code>{report.manifest_sha256}</code></p>}</div>
    </div>}
  </section>;
}
