import { useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { Activity, AlertCircle, Plus, ShieldAlert, Trash2 } from "lucide-react";

type Observation = {
  date: string;
  value: number;
  verification_status: "recorded_unverified" | "verified";
  source_reference: string;
  verification_method: string;
  verified_by: string | null;
  notes: string | null;
};
type Assessment = {
  status: string;
  plan_id: string;
  indicators: Array<{
    indicator_id: string;
    name: string;
    unit: string;
    baseline: { date: string | null; value: number | null; status: string };
    target: { date: string; value: number; rationale: string };
    observations: Observation[];
    latest_observation: Observation | null;
    progress_status: string;
    target_attainment: string;
  }>;
  summary: {
    indicator_count: number;
    indicators_with_observations: number;
    verified_observation_count: number;
  };
  limitations: string[];
};
type MonitoringRecord = { plan_id: string; version: number; record_hash: string; manifest: Record<string, unknown>; assessment: Assessment };
type HistoryEvent = { version: number; action: string; recorded_at: string; event_hash: string; assessment: Assessment };
type HistoryItem = { id: number; savedAt: string; assessment: Assessment };
const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

const today = new Date().toISOString().slice(0, 10);

export default function InterventionMonitoringWorkbench() {
  const [planId, setPlanId] = useState(() => `monitoring-${Date.now()}`);
  const [interventionId, setInterventionId] = useState("");
  const [siteId, setSiteId] = useState("");
  const [decisionId, setDecisionId] = useState("");
  const [feasibilityId, setFeasibilityId] = useState("");
  const [geography, setGeography] = useState("Blantyre, Malawi");
  const [boundaryVersion, setBoundaryVersion] = useState("");
  const [evidenceRefs, setEvidenceRefs] = useState("");
  const [indicatorId, setIndicatorId] = useState("OUT-01");
  const [indicatorType, setIndicatorType] = useState<"output" | "outcome">("output");
  const [name, setName] = useState("");
  const [unit, setUnit] = useState("");
  const [method, setMethod] = useState("");
  const [source, setSource] = useState("");
  const [frequency, setFrequency] = useState("Monthly");
  const [responsible, setResponsible] = useState("");
  const [direction, setDirection] = useState("higher");
  const [baselineStatus, setBaselineStatus] = useState<"measured" | "unavailable" | "not_applicable">("unavailable");
  const [baselineDate, setBaselineDate] = useState("");
  const [baselineValue, setBaselineValue] = useState("");
  const [baselineSource, setBaselineSource] = useState("");
  const [targetDate, setTargetDate] = useState("");
  const [targetValue, setTargetValue] = useState("");
  const [targetRationale, setTargetRationale] = useState("");
  const [observationDate, setObservationDate] = useState(today);
  const [observationValue, setObservationValue] = useState("");
  const [observationSource, setObservationSource] = useState("");
  const [verificationMethod, setVerificationMethod] = useState("");
  const [verificationStatus, setVerificationStatus] = useState<"recorded_unverified" | "verified">("recorded_unverified");
  const [verifiedBy, setVerifiedBy] = useState("");
  const [observationNotes, setObservationNotes] = useState("");
  const [observations, setObservations] = useState<Observation[]>([]);
  const [assessment, setAssessment] = useState<Assessment | null>(null);
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [records, setRecords] = useState<MonitoringRecord[]>([]);
  const [currentVersion, setCurrentVersion] = useState<number | null>(null);
  const [currentHash, setCurrentHash] = useState("");
  const [auditHistory, setAuditHistory] = useState<HistoryEvent[]>([]);
  const [storageError, setStorageError] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    fetch(`${API_BASE}/api/v1/monitoring-plans`)
      .then(response => {
        if (!response.ok) throw new Error("Persistent monitoring records are unavailable.");
        return response.json() as Promise<MonitoringRecord[]>;
      })
      .then(data => { if (active) setRecords(data); })
      .catch(reason => { if (active) setStorageError(reason instanceof Error ? reason.message : "Monitoring storage unavailable."); });
    return () => { active = false; };
  }, []);

  function startNewPlan() {
    setPlanId(`monitoring-${Date.now()}`);
    setInterventionId(""); setSiteId(""); setDecisionId(""); setFeasibilityId("");
    setGeography("Blantyre, Malawi"); setBoundaryVersion(""); setEvidenceRefs("");
    setIndicatorId("OUT-01"); setIndicatorType("output"); setName(""); setUnit("");
    setMethod(""); setSource(""); setFrequency("Monthly"); setResponsible("");
    setDirection("higher"); setBaselineStatus("unavailable"); setBaselineDate("");
    setBaselineValue(""); setBaselineSource(""); setTargetDate(""); setTargetValue("");
    setTargetRationale(""); setObservations([]); setAssessment(null);
    setCurrentVersion(null); setCurrentHash(""); setAuditHistory([]); setError(""); setStorageError("");
  }

  async function loadSavedPlan(planIdToLoad: string) {
    setError("");
    setStorageError("");
    try {
      const [recordResponse, historyResponse] = await Promise.all([
        fetch(`${API_BASE}/api/v1/monitoring-plans/${encodeURIComponent(planIdToLoad)}`),
        fetch(`${API_BASE}/api/v1/monitoring-plans/${encodeURIComponent(planIdToLoad)}/history`),
      ]);
      if (!recordResponse.ok || !historyResponse.ok) throw new Error("Unable to retrieve the selected monitoring plan.");
      const record = await recordResponse.json() as MonitoringRecord;
      const audit = await historyResponse.json() as { verified: boolean; events: HistoryEvent[] };
      const manifest = record.manifest as {
        intervention_id: string; site_id: string; decision_id: string | null;
        feasibility_assessment_id: string; geography: string; boundary_version: string;
        evidence_references: string[];
        indicators: Array<{
          indicator_id: string; indicator_type: "output" | "outcome"; name: string;
          unit: string; measurement_method: string; data_source: string;
          collection_frequency: string; responsible_party: string;
          target_direction: string;
          baseline: { status: "measured" | "unavailable" | "not_applicable"; date: string | null; value: number | null; source_reference: string | null };
          target: { date: string; value: number; rationale: string };
          observations: Observation[];
        }>;
      };
      const indicator = manifest.indicators[0];
      if (!indicator) throw new Error("The saved plan contains no indicator.");
      setPlanId(record.plan_id); setInterventionId(manifest.intervention_id);
      setSiteId(manifest.site_id); setDecisionId(manifest.decision_id ?? "");
      setFeasibilityId(manifest.feasibility_assessment_id); setGeography(manifest.geography);
      setBoundaryVersion(manifest.boundary_version); setEvidenceRefs(manifest.evidence_references.join("\n"));
      setIndicatorId(indicator.indicator_id); setIndicatorType(indicator.indicator_type);
      setName(indicator.name); setUnit(indicator.unit); setMethod(indicator.measurement_method);
      setSource(indicator.data_source); setFrequency(indicator.collection_frequency);
      setResponsible(indicator.responsible_party); setDirection(indicator.target_direction);
      setBaselineStatus(indicator.baseline.status); setBaselineDate(indicator.baseline.date ?? "");
      setBaselineValue(indicator.baseline.value === null ? "" : String(indicator.baseline.value));
      setBaselineSource(indicator.baseline.source_reference ?? "");
      setTargetDate(indicator.target.date); setTargetValue(String(indicator.target.value));
      setTargetRationale(indicator.target.rationale); setObservations(indicator.observations);
      setAssessment(record.assessment); setCurrentVersion(record.version); setCurrentHash(record.record_hash);
      setAuditHistory(audit.events); setHistory([]);
      if (!audit.verified) setStorageError("Warning: the stored audit hash chain did not verify.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to load monitoring plan.");
    }
  }

  const progressLabel = useMemo(() => {
    if (!observations.length) return "No observations recorded";
    const verified = observations.filter(row => row.verification_status === "verified").length;
    return `${observations.length} observations · ${verified} verified`;
  }, [observations]);


  async function compileAssessment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setStorageError("");
    setAssessment(null);
    setBusy(true);
    const baseline = baselineStatus === "measured"
      ? { status: baselineStatus, date: baselineDate, value: Number(baselineValue), source_reference: baselineSource.trim() }
      : { status: baselineStatus, date: null, value: null, source_reference: null };
    const manifest = {
      schema_version: "1.0",
      plan_id: planId.trim(),
      intervention_id: interventionId.trim(),
      site_id: siteId.trim(),
      decision_id: decisionId.trim() || null,
      feasibility_assessment_id: feasibilityId.trim(),
      geography: geography.trim(),
      boundary_version: boundaryVersion.trim(),
      evidence_references: evidenceRefs.split("\n").map(value => value.trim()).filter(Boolean),
      indicators: [{
        indicator_id: indicatorId.trim(),
        indicator_type: indicatorType,
        name: name.trim(),
        unit: unit.trim(),
        measurement_method: method.trim(),
        data_source: source.trim(),
        collection_frequency: frequency.trim(),
        responsible_party: responsible.trim(),
        target_direction: direction,
        baseline,
        target: { date: targetDate, value: Number(targetValue), rationale: targetRationale.trim() },
        observations,
      }],
    };
    try {
      const response = await fetch(
        currentVersion === null
          ? `${API_BASE}/api/v1/monitoring-plans`
          : `${API_BASE}/api/v1/monitoring-plans/${encodeURIComponent(planId.trim())}`,
        {
          method: currentVersion === null ? "POST" : "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(currentVersion === null
            ? { manifest }
            : { manifest, expected_version: currentVersion }),
        },
      );
      const payload = await response.json() as MonitoringRecord | { detail?: string };
      if (!response.ok) throw new Error("detail" in payload && payload.detail ? payload.detail : "Monitoring record save failed.");
      const saved = payload as MonitoringRecord;
      setAssessment(saved.assessment);
      setCurrentVersion(saved.version); setCurrentHash(saved.record_hash);
      setRecords(items => [saved, ...items.filter(item => item.plan_id !== saved.plan_id)]);
      const historyResponse = await fetch(`${API_BASE}/api/v1/monitoring-plans/${encodeURIComponent(saved.plan_id)}/history`);
      if (historyResponse.ok) {
        const audit = await historyResponse.json() as { events: HistoryEvent[]; verified: boolean };
        setAuditHistory(audit.events);
        if (!audit.verified) setStorageError("Warning: the stored audit hash chain did not verify.");
      }
      setHistory(items => [{ id: Date.now(), savedAt: new Date().toLocaleString(), assessment: saved.assessment }, ...items]);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Monitoring service unavailable.");
    } finally {
      setBusy(false);
    }
  }

  return <section className="panel monitoring-workbench">
    <div className="quality-heading">
      <div><span className="quality-eyebrow">IMPLEMENTATION ACCOUNTABILITY</span><h2>Intervention monitoring</h2><p>Define indicators, record baselines and targets, then track dated observations for a specific site.</p></div>
      <div className="quality-heading-icon"><Activity size={19}/></div>
    </div>
    <div className="quality-caveat"><ShieldAlert size={17}/><span>Plans and observations are operator supplied. A monitoring record does not prove delivery or effectiveness. Verified status records a named reviewer, not an independent audit of source evidence. Records are now stored in the configured server database with version history.</span></div>
    {storageError && <div className="quality-error" role="status"><AlertCircle size={16}/>{storageError}</div>}
    <div className="monitoring-history"><div className="monitoring-section-title"><div><h3>Saved monitoring plans</h3><p>Select a record to retrieve its latest version and audit history.</p></div><div className="monitoring-header-actions"><span className="monitoring-count">{records.length} saved</span><button type="button" className="button button--secondary" onClick={startNewPlan}>New plan</button></div></div>{records.length ? records.map(record => <article key={record.plan_id}><div><strong>{record.plan_id}</strong><span>{record.assessment.site_id} · Version {record.version} · {record.assessment.status.replaceAll("_", " ")}</span></div><button type="button" className="button button--secondary" onClick={() => void loadSavedPlan(record.plan_id)}>Load record</button></article>) : <p className="monitoring-empty">No saved monitoring plans yet.</p>}</div>
    <form className="quality-form" onSubmit={compileAssessment}>
      <div className="quality-form-section"><h3>Intervention and site</h3><div className="quality-fields">
        <label>Monitoring plan ID<input required disabled={currentVersion !== null} value={planId} onChange={event => setPlanId(event.target.value)}/></label>
        <label>Intervention ID<input required value={interventionId} onChange={event => setInterventionId(event.target.value)} placeholder="Link to intervention option"/></label>
        <label>Site ID<input required value={siteId} onChange={event => setSiteId(event.target.value)} placeholder="Unique implementation site"/></label>
        <label>Feasibility assessment ID<input required value={feasibilityId} onChange={event => setFeasibilityId(event.target.value)}/></label>
        <label>Decision ID <span className="field-optional">Optional</span><input value={decisionId} onChange={event => setDecisionId(event.target.value)}/></label>
        <label>Geography<input required value={geography} onChange={event => setGeography(event.target.value)}/></label>
        <label>Boundary version<input required value={boundaryVersion} onChange={event => setBoundaryVersion(event.target.value)} placeholder="Exact boundary release/version"/></label>
        <label className="quality-field-wide">Evidence references <span className="field-optional">One reference per line</span><textarea rows={2} value={evidenceRefs} onChange={event => setEvidenceRefs(event.target.value)} placeholder="Evidence register IDs or source references"/></label>
      </div></div>
      <div className="quality-form-section"><h3>Indicator definition</h3><div className="quality-fields">
        <label>Indicator ID<input required value={indicatorId} onChange={event => setIndicatorId(event.target.value)}/></label>
        <label>Indicator type<select value={indicatorType} onChange={event => setIndicatorType(event.target.value as "output" | "outcome")}><option value="output">Output · delivery</option><option value="outcome">Outcome · subsequent change</option></select></label>
        <label>Indicator name<input required value={name} onChange={event => setName(event.target.value)} placeholder="e.g. Trees surviving after 12 months"/></label>
        <label>Unit<input required value={unit} onChange={event => setUnit(event.target.value)} placeholder="e.g. trees, percentage, °C"/></label>
        <label>Measurement method<input required value={method} onChange={event => setMethod(event.target.value)}/></label>
        <label>Data source<input required value={source} onChange={event => setSource(event.target.value)}/></label>
        <label>Collection frequency<input required value={frequency} onChange={event => setFrequency(event.target.value)}/></label>
        <label>Responsible organisation/person<input required value={responsible} onChange={event => setResponsible(event.target.value)}/></label>
        <label>Target direction<select value={direction} onChange={event => setDirection(event.target.value)}><option value="higher">Higher is preferred</option><option value="lower">Lower is preferred</option><option value="monitor_only">Monitor without direction</option></select></label>
      </div></div>
      <div className="quality-form-section"><h3>Baseline and target</h3><div className="quality-fields">
        <label>Baseline status<select value={baselineStatus} onChange={event => setBaselineStatus(event.target.value as typeof baselineStatus)}><option value="unavailable">Unavailable</option><option value="measured">Measured</option><option value="not_applicable">Not applicable</option></select></label>
        {baselineStatus === "measured" && <>
          <label>Baseline date<input type="date" required value={baselineDate} onChange={event => setBaselineDate(event.target.value)}/></label>
          <label>Baseline value<input type="number" step="any" required value={baselineValue} onChange={event => setBaselineValue(event.target.value)}/></label>
          <label>Baseline source reference<input required value={baselineSource} onChange={event => setBaselineSource(event.target.value)}/></label>
        </>}
        <label>Target date<input type="date" required value={targetDate} onChange={event => setTargetDate(event.target.value)}/></label>
        <label>Target value<input type="number" step="any" required value={targetValue} onChange={event => setTargetValue(event.target.value)}/></label>
        <label className="quality-field-wide">Target rationale<input required value={targetRationale} onChange={event => setTargetRationale(event.target.value)}/></label>
      </div></div>
      <div className="quality-form-section"><div className="monitoring-section-title"><div><h3>Observation log</h3><p>{progressLabel}</p></div><span className="monitoring-count">{observations.length} records</span></div>
        <div className="quality-fields">
          <label>Observation date<input type="date" required value={observationDate} onChange={event => setObservationDate(event.target.value)}/></label>
          <label>Observed value<input type="number" step="any" required value={observationValue} onChange={event => setObservationValue(event.target.value)}/></label>
          <label>Verification state<select value={verificationStatus} onChange={event => setVerificationStatus(event.target.value as typeof verificationStatus)}><option value="recorded_unverified">Recorded, not verified</option><option value="verified">Verified by reviewer</option></select></label>
          {verificationStatus === "verified" && <label>Verified by<input required value={verifiedBy} onChange={event => setVerifiedBy(event.target.value)}/></label>}
          <label>Source reference<input required value={observationSource} onChange={event => setObservationSource(event.target.value)}/></label>
          <label>Verification method<input required value={verificationMethod} onChange={event => setVerificationMethod(event.target.value)}/></label>
          <label className="quality-field-wide">Notes<textarea rows={2} value={observationNotes} onChange={event => setObservationNotes(event.target.value)}/></label>
        </div>
      </div>
      <div className="monitoring-observation-actions"><button type="button" className="button button--secondary" onClick={() => {
        const value = Number(observationValue);
        if (!observationDate || !Number.isFinite(value) || !observationSource.trim() || !verificationMethod.trim()) {
          setError("Enter a valid value, date, source reference and verification method.");
          return;
        }
        if (observations.some(row => row.date === observationDate)) {
          setError("An observation already exists for this date.");
          return;
        }
        if (verificationStatus === "verified" && !verifiedBy.trim()) {
          setError("Name the reviewer before marking an observation verified.");
          return;
        }
        setObservations(rows => [...rows, {
          date: observationDate, value, verification_status: verificationStatus,
          source_reference: observationSource.trim(), verification_method: verificationMethod.trim(),
          verified_by: verificationStatus === "verified" ? verifiedBy.trim() : null,
          notes: observationNotes.trim() || null,
        }].sort((a, b) => a.date.localeCompare(b.date)));
        setObservationValue(""); setObservationSource(""); setVerificationMethod(""); setVerifiedBy(""); setObservationNotes("");
      }}><Plus size={15}/> Add observation</button><span>Observations stay in this unsaved plan until you submit the assessment.</span></div>
      {observations.length > 0 && <div className="monitoring-observation-list">{observations.map(row => <div className="monitoring-observation" key={row.date}><div><strong>{row.date}</strong><span>{row.source_reference} · {row.verification_method}</span></div><b>{row.value.toLocaleString()} {unit}</b><em className={row.verification_status === "verified" ? "monitoring-verified" : ""}>{row.verification_status.replace("_", " ")}</em><button type="button" aria-label={`Remove observation from ${row.date}`} onClick={() => setObservations(items => items.filter(item => item.date !== row.date))}><Trash2 size={14}/></button></div>)}</div>}
      <div className="quality-submit-row"><span>{currentVersion === null ? "Save a new plan as version 1." : `Saving appends version ${currentVersion + 1}. Current hash: ${currentHash.slice(0, 12)}…`}</span><button type="submit" disabled={busy}>{busy ? "Saving…" : currentVersion === null ? "Save monitoring plan" : "Save new version"}</button></div>
    </form>
    {error && <div className="quality-error" role="alert"><AlertCircle size={16}/>{error}</div>}
    {assessment && <div className="quality-report" aria-live="polite">
      <div className="quality-report-title"><div><span className="quality-eyebrow">MONITORING ASSESSMENT</span><h3>{assessment.plan_id}</h3><p>{assessment.summary.indicator_count} indicator · {assessment.summary.indicators_with_observations} with observations</p></div><span className="quality-gate">{assessment.status.replaceAll("_", " ")}</span></div>
      {assessment.indicators.map(item => <div className="monitoring-result" key={item.indicator_id}><div><strong>{item.name}</strong><span>{item.indicator_id} · {item.unit} · {item.progress_status.replaceAll("_", " ")}</span></div><div><small>Baseline</small><b>{item.baseline.value === null ? "Unavailable" : item.baseline.value.toLocaleString()}</b></div><div><small>Target</small><b>{item.target.value.toLocaleString()} by {item.target.date}</b></div><div><small>Latest observation</small><b>{item.latest_observation ? item.latest_observation.value.toLocaleString() : "None"}</b></div><span className="monitoring-not-assessed">Target attainment not assessed</span></div>)}
      <div className="quality-limitations"><strong>Interpretation limits</strong><ul>{assessment.limitations.map(item => <li key={item}>{item}</li>)}</ul></div>
    </div>}
    {auditHistory.length > 0 && <div className="monitoring-history"><div className="monitoring-section-title"><div><h3>Immutable version history</h3><p>Append-only records with a verifiable hash chain.</p></div><span className="monitoring-count">{auditHistory.length} versions</span></div>{auditHistory.map(item => <article key={item.version}><div><strong>Version {item.version} · {item.action}</strong><span>{item.recorded_at} · {item.assessment.status.replaceAll("_", " ")}</span></div><span>{item.event_hash.slice(0, 12)}…</span></article>)}</div>}
    {history.length > 0 && <div className="monitoring-history"><div className="monitoring-section-title"><div><h3>Session activity</h3><p>Recent successful saves in this browser session.</p></div><span className="monitoring-count">{history.length}</span></div>{history.map(item => <article key={item.id}><div><strong>{item.assessment.plan_id}</strong><span>{item.savedAt}</span></div><span>{item.assessment.summary.verified_observation_count} verified observations</span></article>)}</div>}
  </section>;
}
