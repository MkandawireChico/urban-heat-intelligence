import { authenticatedFetch } from "./auth/authenticatedFetch";
import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { AlertCircle, Calculator, CheckCircle2 } from "lucide-react";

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
type DecisionRecord = {
  decision_id: string;
  title: string;
  status: string;
  method: { description: string; version: string; parameters: Record<string, unknown>; software_version?: string; analysis_run_id?: string };
  assumptions: { assumption_id: string; description: string; origin: string; validation_status: string; owner: string; [key: string]: unknown }[];
  uncertainty: string[];
  [key: string]: unknown;
};
type DecisionEnvelope = { decision_id: string; version: number; record_hash: string; record: DecisionRecord };

function validateSavedDecisionEnvelope(value: unknown, decisionId: string, expectedVersion: number): DecisionEnvelope {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error("Decision register returned an invalid attachment response.");
  }
  const envelope = value as Record<string, unknown>;
  const record = envelope.record as Record<string, unknown> | null;
  if (
    envelope.decision_id !== decisionId ||
    envelope.version !== expectedVersion ||
    typeof envelope.record_hash !== "string" ||
    !/^[a-f0-9]{64}$/i.test(envelope.record_hash) ||
    !record || record.decision_id !== decisionId ||
    typeof record.method !== "object" || record.method === null ||
    !Array.isArray(record.assumptions) || !Array.isArray(record.uncertainty)
  ) throw new Error("Saved equity attachment failed decision identity, version or record validation.");
  return envelope as unknown as DecisionEnvelope;
}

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
  const [numerator, setNumerator] = useState("");
  const [denominator, setDenominator] = useState("");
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
  const [requestSnapshot, setRequestSnapshot] = useState<Record<string, unknown> | null>(null);
  const [decisionRecords, setDecisionRecords] = useState<DecisionEnvelope[]>([]);
  const [decisionRecordsLoading, setDecisionRecordsLoading] = useState(false);
  const [decisionRecordsError, setDecisionRecordsError] = useState("");
  const [selectedDecisionId, setSelectedDecisionId] = useState("");
  const [attaching, setAttaching] = useState(false);
  const [attachMessage, setAttachMessage] = useState("");
  const decisionRecordsRequestId = useRef(0);
  const decisionRecordsController = useRef<AbortController | null>(null);
  const attachInFlight = useRef(false);
  const calculationRequestId = useRef(0);
  const calculationController = useRef<AbortController | null>(null);
  const selected = metrics.find(metric => metric.id === metricId)!;

  async function loadDecisionRecords() {
    decisionRecordsController.current?.abort();
    const controller = new AbortController();
    decisionRecordsController.current = controller;
    const requestId = ++decisionRecordsRequestId.current;
    setDecisionRecordsLoading(true);
    setDecisionRecordsError("");
    try {
      const response = await authenticatedFetch(`${API_BASE}/api/v1/decisions`, { signal: controller.signal });
      if (!response.ok) throw new Error("Decision register unavailable. Retry after the API recovers.");
      const body = await response.json() as unknown;
      if (!Array.isArray(body)) throw new Error("Decision register returned an invalid response.");
      if (requestId === decisionRecordsRequestId.current) setDecisionRecords(body as DecisionEnvelope[]);
    } catch (caught) {
      if (requestId === decisionRecordsRequestId.current && !controller.signal.aborted) {
        setDecisionRecords([]);
        setDecisionRecordsError(caught instanceof Error ? caught.message : "Unable to load decision records.");
      }
    } finally {
      if (requestId === decisionRecordsRequestId.current) {
        decisionRecordsController.current = null;
        setDecisionRecordsLoading(false);
      }
    }
  }

  useEffect(() => () => {
    decisionRecordsRequestId.current += 1;
    decisionRecordsController.current?.abort();
    calculationRequestId.current += 1;
    calculationController.current?.abort();
  }, []);

  const attachableDecisions = decisionRecords.filter(item =>
    ["proposed", "evidence_review", "on_hold", "reviewed"].includes(item.record.status)
  );

  function invalidateCalculation() {
    calculationRequestId.current += 1;
    calculationController.current?.abort();
    calculationController.current = null;
    setResult(null);
    setRequestSnapshot(null);
    setAttachMessage("");
    setError("");
    setLoading(false);
  }

  function changeMetric(value: MetricId) {
    invalidateCalculation();
    setMetricId(value);
  }

  async function calculate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    calculationController.current?.abort();
    const controller = new AbortController();
    calculationController.current = controller;
    const requestId = ++calculationRequestId.current;
    setLoading(true);
    setError("");
    setResult(null);
    setRequestSnapshot(null);
    setAttachMessage("");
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
      const response = await authenticatedFetch(`${API_BASE}/api/v1/equity/metrics/calculate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        signal: controller.signal,
      });
      const data = await response.json() as MetricResponse | { detail?: string };
      if (!response.ok) throw new Error("detail" in data && data.detail ? data.detail : "The metric request failed validation.");
      if (requestId === calculationRequestId.current) {
        setResult(data as MetricResponse);
        setRequestSnapshot(payload);
      }
    } catch (caught) {
      if (requestId === calculationRequestId.current && !controller.signal.aborted) {
        setError(caught instanceof Error ? caught.message : "The equity service is unavailable.");
      }
    } finally {
      if (requestId === calculationRequestId.current) {
        calculationController.current = null;
        setLoading(false);
      }
    }
  }


  async function attachEquityAssessment() {
    if (attachInFlight.current || !result || !requestSnapshot || !selectedDecisionId) return;
    const selectedDecision = decisionRecords.find(item => item.decision_id === selectedDecisionId);
    if (!selectedDecision) {
      setAttachMessage("Select an available decision record.");
      return;
    }
    attachInFlight.current = true;
    setAttaching(true);
    setAttachMessage("");
    const analysisRunId = crypto.randomUUID();
    const record = selectedDecision.record;
    const existingAssessments = Array.isArray(record.method.parameters.equity_assessments)
      ? record.method.parameters.equity_assessments
      : [];
    const assessment = {
      analysis_run_id: analysisRunId,
      recorded_at: new Date().toISOString(),
      request: requestSnapshot,
      result,
      interpretation: "Arithmetic output only. Review declarations are user-supplied and are not independently verified by the API.",
    };
    const updatedRecord: DecisionRecord = {
      ...record,
      method: {
        ...record.method,
        description: "Equity assessment calculations and their declared provenance are retained in the decision audit record.",
        parameters: {
          ...record.method.parameters,
          equity_assessments: [...existingAssessments, assessment],
        },
        analysis_run_id: analysisRunId,
      },
      assumptions: [
        ...record.assumptions,
        {
          assumption_id: `EQUITY-${analysisRunId}`,
          description: `Attached equity assessment ${result.metric_id} with status ${result.status}.`,
          origin: "user_supplied",
          validation_status: "unvalidated",
          owner: "User-supplied",
          source_or_rationale: "Metric inputs and review declarations were entered in the equity assessment workbench.",
          consequence_if_wrong: "An invalid or incompatible input may produce a misleading equity indicator.",
        },
      ],
      uncertainty: [
        ...record.uncertainty,
        "Attached equity assessment remains provisional or blocked as reported. Source quality, privacy and spatial-temporal declarations were not independently verified by the API.",
      ],
    };
    try {
      const response = await authenticatedFetch(`${API_BASE}/api/v1/decisions/${encodeURIComponent(selectedDecisionId)}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ expected_version: selectedDecision.version, record: updatedRecord }),
      });
      if (response.status === 409) {
        await loadDecisionRecords();
        throw new Error("This decision record changed after you loaded it. The register has been refreshed. Review the latest version, then attach the assessment again.");
      }
      const body = await response.json() as unknown;
      if (!response.ok) {
        const detail = typeof body === "object" && body !== null
          ? (body as { detail?: string }).detail
          : undefined;
        throw new Error(typeof detail === "string" ? detail : "Unable to append the assessment to the decision record.");
      }
      const saved = validateSavedDecisionEnvelope(body, selectedDecisionId, selectedDecision.version + 1);
      setDecisionRecords(current => current.map(item => item.decision_id === saved.decision_id ? saved : item));
      setAttachMessage(`Equity assessment saved as version ${saved.version} of ${saved.decision_id}. Earlier versions remain in the audit history.`);
    } catch (caught) {
      setAttachMessage(caught instanceof Error ? caught.message : "Unable to save equity assessment.");
    } finally {
      attachInFlight.current = false;
      setAttaching(false);
    }
  }

  return <div className="equity-workbench" aria-busy={loading || attaching}>
    <div className="equity-intro"><div><h2>Equity metric calculator</h2><p>Calculate distributional indicators using documented sources and compatible geographies.</p></div><span className="equity-mode"><Calculator size={14}/> Equity calculation</span></div>
    <form className="equity-form" onSubmit={calculate} aria-busy={loading}>
      <fieldset className="equity-calculation-fieldset" disabled={loading}>
      <section className="equity-form-section">
        <h3>01 · Indicator</h3>
        <label className="equity-field"><span>Equity metric</span><select value={metricId} onChange={event => changeMetric(event.target.value as MetricId)}>{metrics.map(metric => <option key={metric.id} value={metric.id}>{metric.id} · {metric.name}</option>)}</select></label>
        <p className="equity-metric-description">{selected.description}</p>
        <div className="equity-fields">
          <label className="equity-field"><span>{selected.numerator}</span><input type="number" step="any" value={numerator} onChange={event => { invalidateCalculation(); setNumerator(event.target.value); }} placeholder="Enter numerator"/></label>
          <label className="equity-field"><span>{selected.denominator}</span><input type="number" step="any" value={denominator} onChange={event => { invalidateCalculation(); setDenominator(event.target.value); }} placeholder="Enter denominator"/></label>
          {metricId === "EQ-04" && <>
            <label className="equity-field"><span>Group B covered population</span><input type="number" step="any" value={comparisonNumerator} onChange={event => { invalidateCalculation(); setComparisonNumerator(event.target.value); }} placeholder="Group B numerator"/></label>
            <label className="equity-field"><span>Group B eligible population</span><input type="number" step="any" value={comparisonDenominator} onChange={event => { invalidateCalculation(); setComparisonDenominator(event.target.value); }} placeholder="Group B denominator"/></label>
          </>}
          <label className="equity-field"><span>Unit</span><input value={unit} onChange={event => { invalidateCalculation(); setUnit(event.target.value); }} required maxLength={40}/></label>
        </div>
      </section>
      <section className="equity-form-section">
        <h3>02 · Provenance and scope</h3>
        <div className="equity-fields">
          <label className="equity-field"><span>Source dataset IDs</span><input value={sourceId} onChange={event => { invalidateCalculation(); setSourceId(event.target.value); }} placeholder="e.g. population-grid" required/></label>
          <label className="equity-field"><span>Matching source versions</span><input value={sourceVersion} onChange={event => { invalidateCalculation(); setSourceVersion(event.target.value); }} placeholder="e.g. 2025-v1" required/></label>
          <label className="equity-field"><span>Analysis geography</span><input value={geography} onChange={event => { invalidateCalculation(); setGeography(event.target.value); }} required/></label>
          <label className="equity-field"><span>Boundary version</span><input value={boundaryVersion} onChange={event => { invalidateCalculation(); setBoundaryVersion(event.target.value); }} placeholder="Record exact boundary version" required/></label>
          <label className="equity-field"><span>Reference period</span><input value={referencePeriod} onChange={event => { invalidateCalculation(); setReferencePeriod(event.target.value); }} placeholder="e.g. 2025" required/></label>
        </div>
      </section>
      <section className="equity-form-section">
        <h3>03 · Review gates</h3>
        <p>Record the completed source, privacy and spatial-compatibility checks.</p>
        <div className="equity-gates">
          <label><input type="checkbox" checked={qualityGatePassed} onChange={event => { invalidateCalculation(); setQualityGatePassed(event.target.checked); }}/> Source quality checks passed</label>
          <label><input type="checkbox" checked={privacyReviewed} onChange={event => { invalidateCalculation(); setPrivacyReviewed(event.target.checked); }}/> Privacy and disclosure review completed</label>
          <label><input type="checkbox" checked={compatibilityConfirmed} onChange={event => { invalidateCalculation(); setCompatibilityConfirmed(event.target.checked); }}/> Spatial and temporal compatibility confirmed</label>
        </div>
      </section>
      <div className="equity-submit"><button type="submit" disabled={loading}>{loading ? "Calculating…" : "Calculate provisional metric"}</button></div>
      </fieldset>
    </form>
    {error && <div className="equity-error" role="alert"><AlertCircle size={15}/>{error}</div>}
    {result && <section className="equity-result" role="region" aria-label="Equity metric calculation result" aria-live="polite">
      <div className="equity-result-heading"><div><span>RESULT · {result.metric_id}</span><h3>{selected.name}</h3></div><span className={`equity-result-status equity-result-status--${result.status}`}>{result.status.replace(/_/g, " ")}</span></div>
      <div className="equity-result-value">{result.value === null ? "Not calculated" : result.value.toLocaleString(undefined, { maximumFractionDigits: 4 })}<small>{result.value === null ? "No numeric result" : result.unit}</small></div>
      <p>{result.explanation}</p>
      <div className="equity-result-formula"><strong>Formula</strong><span>{result.formula}</span></div>
      <div className="equity-result-meta"><span>Geography<strong>{result.geography}</strong></span><span>Boundary<strong>{result.boundary_version}</strong></span><span>Period<strong>{result.reference_period}</strong></span></div>
      {result.status === "calculated_provisional" && <div className="equity-provisional-note"><CheckCircle2 size={15}/> Calculation complete · review status pending</div>}
      <div className="equity-attach-panel">
        <div><h4>Preserve this assessment in a decision record</h4><p>Stores the exact metric inputs, calculation status, result and declared review gates as a new audit version.</p></div>
        {decisionRecordsError ? <div className="equity-attach-empty" role="alert"><span>{decisionRecordsError}</span><button type="button" onClick={() => void loadDecisionRecords()} disabled={decisionRecordsLoading}>{decisionRecordsLoading ? "Refreshing…" : "Retry decision register"}</button></div> : decisionRecordsLoading ? <p className="equity-attach-empty" role="status" aria-live="polite">Loading decision records…</p> : attachableDecisions.length > 0 ? <div className="equity-attach-controls">
          <label className="equity-field"><span>Decision record</span><select value={selectedDecisionId} onChange={event => setSelectedDecisionId(event.target.value)}><option value="">Select a proposed or active decision</option>{attachableDecisions.map(item => <option key={item.decision_id} value={item.decision_id}>{item.decision_id} · {item.record.title} · v{item.version}</option>)}</select></label>
          <button type="button" onClick={() => void attachEquityAssessment()} disabled={attaching || !selectedDecisionId}>{attaching ? "Saving audit version…" : "Attach assessment"}</button>
        </div> : <p className="equity-attach-empty">No eligible decision records are available. Create a proposed record in the Decision register first.</p>}
        {attachMessage && <p className="equity-attach-message" role="status">{attachMessage}</p>}
      </div>
    </section>}
    <div className="equity-metric-catalogue"><h3>Metric catalogue</h3><div>{metrics.map(metric => <article key={metric.id}><span>{metric.id}</span><strong>{metric.name}</strong><p>{metric.description}</p></article>)}</div></div>
  </div>;
}
