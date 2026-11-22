import { useState } from "react";
import type { FormEvent } from "react";
import { AlertCircle, Calculator, CheckCircle2, ShieldAlert } from "lucide-react";

type MetricId = "EQ-01" | "EQ-02" | "EQ-03" | "EQ-04" | "EQ-05" | "EQ-06" | "EQ-07";
type MetricResponse = {
  metric_id: MetricId;
  status: "blocked_missing_data" | "blocked_quality_gate" | "not_calculable" | "calculated_provisional";
  value: number | null;
  unit: string;
  formula: string;
  explanation: string;
  source_ids: string[];
  source_versions: string[];
  geography: string;
  boundary_version: string;
  reference_period: string;
  limitations: string[];
};

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";
const metrics: { id: MetricId; name: string; description: string; numerator: string; denominator: string }[] = [
  { id: "EQ-01", name: "Population coverage", description: "Share of eligible population meeting a declared access rule.", numerator: "Eligible population reached", denominator: "Total eligible population" },
  { id: "EQ-02", name: "Benefit incidence", description: "Share of modelled benefit allocated to a defined group.", numerator: "Modelled benefit allocated to group", denominator: "Total modelled benefit" },
  { id: "EQ-03", name: "Need-allocation ratio", description: "Resource share divided by validated need share. Values above 1 indicate a larger resource share than need share.", numerator: "Resource share (0 to 1)", denominator: "Validated need share (0 to 1)" },
  { id: "EQ-04", name: "Access gap", description: "Coverage rate for group A minus coverage rate for group B.", numerator: "Group A covered population", denominator: "Group A eligible population" },
  { id: "EQ-05", name: "Cost burden share", description: "Share of recorded burden attributed to a defined group.", numerator: "Burden attributed to group", denominator: "Total recorded burden" },
  { id: "EQ-06", name: "Participation coverage", description: "Share of a defined eligible stakeholder set represented in participation.", numerator: "Participants represented", denominator: "Eligible stakeholder set" },
  { id: "EQ-07", name: "Maintenance burden distribution", description: "Share of recorded maintenance burden assigned to a defined group.", numerator: "Maintenance burden assigned to group", denominator: "Total recorded maintenance burden" },
];

export default function EquityAssessmentWorkbench() {
  const [metricId, setMetricId] = useState<MetricId>("EQ-01");
  const [numerator, setNumerator] = useState("45");
  const [denominator, setDenominator] = useState("100");
  const [comparisonNumerator, setComparisonNumerator] = useState("");
  const [comparisonDenominator, setComparisonDenominator] = useState("");
  const [unit, setUnit] = useState("proportion");
  const [sourceId, setSourceId] = useState("");
  const [sourceVersion, setSourceVersion] = useState("");
  const [geography, setGeography] = useState("Blantyre");
  const [boundaryVersion, setBoundaryVersion] = useState("");
  const [referencePeriod, setReferencePeriod] = useState("");
  const [qualityGatePassed, setQualityGatePassed] = useState(false);
  const [privacyReviewed, setPrivacyReviewed] = useState(false);
  const [compatibilityConfirmed, setCompatibilityConfirmed] = useState(false);
  const [result, setResult] = useState<MetricResponse | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const selected = metrics.find(metric => metric.id === metricId)!;

  function changeMetric(value: MetricId) {
    setMetricId(value);
    setResult(null);
    setError("");
  }

  async function calculate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError("");
    setResult(null);
    const payload = {
      metric_id: metricId,
      numerator: numerator.trim() === "" ? null : Number(numerator),
      denominator: denominator.trim() === "" ? null : Number(denominator),
      comparison_numerator: comparisonNumerator.trim() === "" ? null : Number(comparisonNumerator),
      comparison_denominator: comparisonDenominator.trim() === "" ? null : Number(comparisonDenominator),
      unit,
      source_ids: sourceId.split(",").map(value => value.trim()).filter(Boolean),
      source_versions: sourceVersion.split(",").map(value => value.trim()).filter(Boolean),
      geography,
      boundary_version: boundaryVersion,
      reference_period: referencePeriod,
      quality_gate_passed: qualityGatePassed,
      privacy_reviewed: privacyReviewed,
      spatial_temporal_compatibility_confirmed: compatibilityConfirmed,
    };
    try {
      const response = await fetch(`${API_BASE}/api/v1/equity/metrics/calculate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await response.json() as MetricResponse | { detail?: string };
      if (!response.ok) throw new Error("detail" in data && data.detail ? data.detail : "The metric request failed validation.");
      setResult(data as MetricResponse);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The equity service is unavailable.");
    } finally {
      setLoading(false);
    }
  }

  return <div className="equity-workbench">
    <div className="equity-intro"><div><h2>Equity metric calculator</h2><p>Calculate one declared indicator from sourced inputs. Results remain provisional until independently reviewed.</p></div><span className="equity-mode"><Calculator size={14}/> Calculation workspace</span></div>
    <div className="equity-notice"><ShieldAlert size={16}/><span>No Blantyre equity values are preloaded. The figures below are user-entered examples until replaced with verified, compatible local data. Do not use illustrative inputs for planning decisions.</span></div>
    <form className="equity-form" onSubmit={calculate}>
      <section className="equity-form-section">
        <h3>01 · Indicator</h3>
        <label className="equity-field"><span>Equity metric</span><select value={metricId} onChange={event => changeMetric(event.target.value as MetricId)}>{metrics.map(metric => <option key={metric.id} value={metric.id}>{metric.id} · {metric.name}</option>)}</select></label>
        <p className="equity-metric-description">{selected.description}</p>
        <div className="equity-fields">
          <label className="equity-field"><span>{selected.numerator}</span><input type="number" step="any" value={numerator} onChange={event => setNumerator(event.target.value)} placeholder="Enter numerator"/></label>
          <label className="equity-field"><span>{selected.denominator}</span><input type="number" step="any" value={denominator} onChange={event => setDenominator(event.target.value)} placeholder="Enter denominator"/></label>
          {metricId === "EQ-04" && <>
            <label className="equity-field"><span>Group B covered population</span><input type="number" step="any" value={comparisonNumerator} onChange={event => setComparisonNumerator(event.target.value)} placeholder="Group B numerator"/></label>
            <label className="equity-field"><span>Group B eligible population</span><input type="number" step="any" value={comparisonDenominator} onChange={event => setComparisonDenominator(event.target.value)} placeholder="Group B denominator"/></label>
          </>}
          <label className="equity-field"><span>Unit</span><input value={unit} onChange={event => setUnit(event.target.value)} required maxLength={40}/></label>
        </div>
      </section>
      <section className="equity-form-section">
        <h3>02 · Provenance and scope</h3>
        <div className="equity-fields">
          <label className="equity-field"><span>Source dataset IDs</span><input value={sourceId} onChange={event => setSourceId(event.target.value)} placeholder="e.g. population-grid" required/></label>
          <label className="equity-field"><span>Matching source versions</span><input value={sourceVersion} onChange={event => setSourceVersion(event.target.value)} placeholder="e.g. 2025-v1" required/></label>
          <label className="equity-field"><span>Analysis geography</span><input value={geography} onChange={event => setGeography(event.target.value)} required/></label>
          <label className="equity-field"><span>Boundary version</span><input value={boundaryVersion} onChange={event => setBoundaryVersion(event.target.value)} placeholder="Record exact boundary version" required/></label>
          <label className="equity-field"><span>Reference period</span><input value={referencePeriod} onChange={event => setReferencePeriod(event.target.value)} placeholder="e.g. 2025" required/></label>
        </div>
      </section>
      <section className="equity-form-section">
        <h3>03 · Review gates</h3>
        <p>Tick each item only after the corresponding review has taken place. These are declarations, not automatic verification.</p>
        <div className="equity-gates">
          <label><input type="checkbox" checked={qualityGatePassed} onChange={event => setQualityGatePassed(event.target.checked)}/> Source quality checks passed</label>
          <label><input type="checkbox" checked={privacyReviewed} onChange={event => setPrivacyReviewed(event.target.checked)}/> Privacy and disclosure review completed</label>
          <label><input type="checkbox" checked={compatibilityConfirmed} onChange={event => setCompatibilityConfirmed(event.target.checked)}/> Spatial and temporal compatibility confirmed</label>
        </div>
      </section>
      <div className="equity-submit"><button type="submit" disabled={loading}>{loading ? "Calculating…" : "Calculate provisional metric"}</button><span>Calculation does not certify the underlying data.</span></div>
    </form>
    {error && <div className="equity-error" role="alert"><AlertCircle size={15}/>{error}</div>}
    {result && <section className="equity-result" aria-live="polite">
      <div className="equity-result-heading"><div><span>RESULT · {result.metric_id}</span><h3>{selected.name}</h3></div><span className={`equity-result-status equity-result-status--${result.status}`}>{result.status.replace(/_/g, " ")}</span></div>
      <div className="equity-result-value">{result.value === null ? "Not calculated" : result.value.toLocaleString(undefined, { maximumFractionDigits: 4 })}<small>{result.value === null ? "No numeric result" : result.unit}</small></div>
      <p>{result.explanation}</p>
      <div className="equity-result-formula"><strong>Formula</strong><span>{result.formula}</span></div>
      <div className="equity-result-meta"><span>Geography<strong>{result.geography}</strong></span><span>Boundary<strong>{result.boundary_version}</strong></span><span>Period<strong>{result.reference_period}</strong></span></div>
      <ul>{result.limitations.map(item => <li key={item}>{item}</li>)}</ul>
      {result.status === "calculated_provisional" && <div className="equity-provisional-note"><CheckCircle2 size={15}/> Arithmetic completed. Independent review is still required.</div>}
    </section>}
    <div className="equity-metric-catalogue"><h3>Metric catalogue</h3><div>{metrics.map(metric => <article key={metric.id}><span>{metric.id}</span><strong>{metric.name}</strong><p>{metric.description}</p></article>)}</div></div>
  </div>;
}
