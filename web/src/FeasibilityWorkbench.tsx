import { authenticatedFetch } from "./auth/authenticatedFetch";
import { useRef, useState } from "react";
import { AlertCircle, ClipboardCheck, FileText, ShieldCheck } from "lucide-react";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";
const criteria = [
  ["land_access", "Land access and permission"],
  ["water_supply", "Water supply"],
  ["maintenance_capacity", "Maintenance capacity"],
  ["delivery_responsibility", "Delivery responsibility"],
  ["infrastructure_safety", "Infrastructure and safety"],
  ["community_acceptance", "Community acceptance"],
  ["environmental_suitability", "Environmental suitability"],
  ["equity_safeguards", "Equity safeguards"],
] as const;

const template = {
  schema_version: "1.0",
  assessment_id: "FA-001",
  intervention_id: "urban-tree-canopy",
  site_id: "SITE-001",
  geography: "Blantyre, Malawi",
  boundary_version: "boundary-version-under-review",
  lifecycle_years: 10,
  cost_unit: "MWK",
  criteria: criteria.map(([criterion_id]) => ({
    criterion_id,
    verdict: "unverified",
    rationale: "Assessment pending",
  })),
  lifecycle_costs: {
    installation: null,
    annual_maintenance: null,
    water_and_operations: null,
    staffing: null,
    replacement: null,
    land_and_access: null,
    monitoring: null,
  },
};

type Assessment = {
  status: string;
  assessment_id: string;
  known_cost_subtotal: number;
  cost_unit: string;
  lifecycle_years: number;
  cost_total_status: string;
  missing_criteria: string[];
  failed_criteria: string[];
  missing_cost_categories: string[];
  criteria: { criterion_id: string; verdict: string; rationale: string; evidence_reference?: string | null }[];
  limitations: string[];
};

export default function FeasibilityWorkbench() {
  const [manifest, setManifest] = useState(JSON.stringify(template, null, 2));
  const [assessment, setAssessment] = useState<Assessment | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const assessmentRequestId = useRef(0);

  function invalidateAssessment() {
    assessmentRequestId.current += 1;
    setAssessment(null);
    setError("");
    setLoading(false);
  }

  async function assess() {
    setError("");
    setAssessment(null);
    let parsed: unknown;
    try {
      parsed = JSON.parse(manifest);
    } catch {
      setError("The manifest is not valid JSON. Correct the syntax and submit again.");
      return;
    }
    const requestId = ++assessmentRequestId.current;
    setLoading(true);
    try {
      const response = await authenticatedFetch(`${API_BASE}/api/v1/interventions/feasibility-assess`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ manifest: parsed }),
      });
      const payload = await response.json() as Assessment | { detail?: string };
      if (!response.ok) throw new Error("detail" in payload ? payload.detail ?? "Assessment rejected" : "Assessment rejected");
      if (requestId === assessmentRequestId.current) setAssessment(payload as Assessment);
    } catch (reason) {
      if (requestId === assessmentRequestId.current) {
        setError(reason instanceof Error ? reason.message : "The feasibility service is unavailable.");
      }
    } finally {
      if (requestId === assessmentRequestId.current) setLoading(false);
    }
  }

  return <section className="panel feasibility-workbench" aria-busy={loading}>
    <div className="feasibility-heading">
      <div><span className="feasibility-eyebrow"><ClipboardCheck size={14}/> SITE-LEVEL SCREENING</span>
        <h2>Intervention feasibility assessment</h2>
        <p>Assess site conditions, supporting evidence, delivery requirements and lifecycle costs before considering an adaptation measure.</p>
      </div>
      <span className="feasibility-count"><ShieldCheck size={15}/> 8 assessment criteria</span>
    </div>
    <label className="feasibility-editor-label" htmlFor="feasibility-manifest"><FileText size={15}/> Assessment manifest (JSON)</label>
    <textarea id="feasibility-manifest" className="feasibility-editor" value={manifest} onChange={event => { invalidateAssessment(); setManifest(event.target.value); }} spellCheck={false}/>
    <div className="feasibility-actions"><button type="button" className="button button--primary" onClick={assess} disabled={loading}>{loading ? "Assessing…" : "Assess feasibility"}</button><button type="button" className="button button--secondary" onClick={() => {invalidateAssessment();setManifest(JSON.stringify(template, null, 2));}}>Reset template</button></div>
    {error && <div className="feasibility-error" role="alert"><AlertCircle size={16}/>{error}</div>}
    {assessment && <div className="feasibility-result" role="region" aria-label="Feasibility assessment result" aria-live="polite">
      <div className="feasibility-result-top"><div><span className="feasibility-eyebrow">ASSESSMENT RESULT</span><h3>{assessment.assessment_id}</h3></div><span className={`feasibility-status feasibility-status--${assessment.status}`}>{assessment.status.replaceAll("_", " ")}</span></div>
      <div className="feasibility-summary-grid">
        <div><span>Known cost subtotal</span><strong>{assessment.known_cost_subtotal.toLocaleString()} {assessment.cost_unit}</strong><small>{assessment.cost_total_status.replaceAll("_", " ")}</small></div>
        <div><span>Lifecycle horizon</span><strong>{assessment.lifecycle_years} years</strong><small>Undiscounted estimate</small></div>
        <div><span>Unresolved criteria</span><strong>{assessment.missing_criteria.length + assessment.failed_criteria.length}</strong><small>Missing or failed checks</small></div>
        <div><span>Unknown cost categories</span><strong>{assessment.missing_cost_categories.length}</strong><small>Null means unknown</small></div>
      </div>
      <div className="feasibility-criteria" aria-label="Assessment criteria results">{assessment.criteria.map(item => <div key={item.criterion_id}><span>{item.criterion_id.replaceAll("_", " ")}</span><strong>{item.verdict.replaceAll("_", " ")}</strong><small>{item.rationale}</small></div>)}</div>
    </div>}
  </section>;
}
