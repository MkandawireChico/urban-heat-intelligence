import { useEffect, useMemo, useState } from "react";
import { AlertCircle, CheckCircle2, ClipboardCheck, RefreshCw } from "lucide-react";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

type Observation = {
  date: string;
  value: number;
  verification_status: "recorded_unverified" | "verified" | "rejected";
  source_reference: string;
  verification_method: string;
  verified_by: string | null;
  reviewed_by?: string | null;
  reviewed_at?: string | null;
  review_notes?: string | null;
  notes?: string | null;
  correction_history?: Array<{
    previous_value: number;
    corrected_value: number;
    corrected_by: string;
    corrected_at: string;
    reason: string;
  }>;
};
type Indicator = { indicator_id: string; name: string; unit: string; observations: Observation[] };
type RecordItem = {
  plan_id: string;
  version: number;
  record_hash: string;
  manifest: { site_id: string; intervention_id: string; indicators: Indicator[] };
};
type Action = "accept" | "reject" | "correct";

function preferredObservationDate(observations: Observation[]): string {
  return [...observations].sort((left, right) => {
    const pendingOrder = Number(right.verification_status === "recorded_unverified")
      - Number(left.verification_status === "recorded_unverified");
    return pendingOrder || right.date.localeCompare(left.date);
  })[0]?.date ?? "";
}

export default function ObservationVerificationWorkbench() {
  const [records, setRecords] = useState<RecordItem[]>([]);
  const [planId, setPlanId] = useState("");
  const [indicatorId, setIndicatorId] = useState("");
  const [observationDate, setObservationDate] = useState("");
  const [action, setAction] = useState<Action>("accept");
  const [reviewer, setReviewer] = useState("");
  const [notes, setNotes] = useState("");
  const [correctedValue, setCorrectedValue] = useState("");
  const [correctedSource, setCorrectedSource] = useState("");
  const [correctedMethod, setCorrectedMethod] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  async function refresh(preferredPlan = planId) {
    const response = await fetch(`${API_BASE}/api/v1/monitoring-plans`);
    if (!response.ok) throw new Error("Could not load saved monitoring plans.");
    const data = await response.json() as RecordItem[];
    setRecords(data);
    const nextPlan = data.some(item => item.plan_id === preferredPlan)
      ? preferredPlan : data[0]?.plan_id ?? "";
    setPlanId(nextPlan);
    const plan = data.find(item => item.plan_id === nextPlan);
    const nextIndicator = plan?.manifest.indicators.some(item => item.indicator_id === indicatorId)
      ? indicatorId : plan?.manifest.indicators[0]?.indicator_id ?? "";
    setIndicatorId(nextIndicator);
    const indicator = plan?.manifest.indicators.find(item => item.indicator_id === nextIndicator);
    const nextObservation = indicator?.observations.some(item => item.date === observationDate)
      ? observationDate : preferredObservationDate(indicator?.observations ?? []);
    setObservationDate(nextObservation);
  }

  useEffect(() => {
    void refresh().catch(reason => setError(reason instanceof Error ? reason.message : "Could not load monitoring plans."));
  }, []);

  const selectedPlan = records.find(item => item.plan_id === planId);
  const selectedIndicator = selectedPlan?.manifest.indicators.find(item => item.indicator_id === indicatorId);
  const observations = [...(selectedIndicator?.observations ?? [])].sort((left, right) => {
    const pendingOrder = Number(right.verification_status === "recorded_unverified")
      - Number(left.verification_status === "recorded_unverified");
    return pendingOrder || right.date.localeCompare(left.date);
  });
  const selectedObservation = observations.find(item => item.date === observationDate);
  useEffect(() => {
    if (!selectedObservation) return;
    setAction(selectedObservation.verification_status === "recorded_unverified" ? "accept" : "correct");
  }, [planId, indicatorId, selectedObservation?.date, selectedObservation?.verification_status]);

  const pendingCount = useMemo(
    () => records.reduce((sum, record) => sum + record.manifest.indicators.reduce(
      (subtotal, indicator) => subtotal + indicator.observations.filter(
        row => row.verification_status === "recorded_unverified",
      ).length, 0,
    ), 0),
    [records],
  );

  async function submitReview() {
    if (!selectedPlan || !selectedIndicator || !selectedObservation) return;
    if (!reviewer.trim() || !notes.trim()) {
      setError("Enter the reviewer name and review notes.");
      return;
    }
    if (action === "correct" && (
      correctedValue.trim() === "" || !Number.isFinite(Number(correctedValue))
      || !correctedSource.trim() || !correctedMethod.trim()
    )) {
      setError("Enter a finite corrected value, a new source reference and a revised method.");
      return;
    }
    setBusy(true); setError(""); setMessage("");
    try {
      const response = await fetch(
        `${API_BASE}/api/v1/monitoring-plans/${encodeURIComponent(planId)}/observations/${encodeURIComponent(indicatorId)}/${encodeURIComponent(observationDate)}/review`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            action, reviewer: reviewer.trim(), notes: notes.trim(),
            expected_version: selectedPlan.version,
            ...(action === "correct" ? {
              corrected_value: Number(correctedValue),
              corrected_source_reference: correctedSource.trim(),
              corrected_method: correctedMethod.trim(),
            } : {}),
          }),
        },
      );
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail ?? "Observation review failed.");
      setMessage(
        `Observation ${action === "accept" ? "accepted" : action === "reject" ? "rejected" : "corrected"} in plan version ${result.version}. ` +
        (action === "correct" ? "The corrected measurement is unverified and needs a fresh review." : "The reviewer decision is recorded in the audit history."),
      );
      setNotes(""); setCorrectedValue(""); setCorrectedSource(""); setCorrectedMethod("");
      await refresh(planId);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Observation review failed.");
    } finally {
      setBusy(false);
    }
  }

  return <section className="monitoring-verification-workbench">
    <div className="monitoring-section-title">
      <div><span className="quality-eyebrow">FIELD DATA QUALITY</span><h3>Observation verification</h3>
        <p>Review each measurement against its source. Decisions append a new monitoring version.</p></div>
      <span className="monitoring-count">{pendingCount} awaiting review</span>
    </div>
    <div className="monitoring-verification-toolbar">
      <label>Monitoring plan<select value={planId} onChange={event => {
        setPlanId(event.target.value);
        const plan = records.find(item => item.plan_id === event.target.value);
        setIndicatorId(plan?.manifest.indicators[0]?.indicator_id ?? "");
        setObservationDate(preferredObservationDate(plan?.manifest.indicators[0]?.observations ?? []));
      }}><option value="">Select a saved plan</option>{records.map(item => <option key={item.plan_id} value={item.plan_id}>{item.plan_id} · {item.manifest.site_id}</option>)}</select></label>
      <label>Indicator<select value={indicatorId} onChange={event => {
        setIndicatorId(event.target.value);
        const indicator = selectedPlan?.manifest.indicators.find(item => item.indicator_id === event.target.value);
        setObservationDate(preferredObservationDate(indicator?.observations ?? []));
      }}><option value="">Select indicator</option>{selectedPlan?.manifest.indicators.map(item => <option key={item.indicator_id} value={item.indicator_id}>{item.name} · {item.indicator_id}</option>)}</select></label>
      <label>Observation<select value={observationDate} onChange={event => setObservationDate(event.target.value)}><option value="">Select observation</option>{observations.map(item => <option key={item.date} value={item.date}>{item.date} · {item.value} {selectedIndicator?.unit}</option>)}</select></label>
      <button type="button" className="button button--secondary" disabled={busy} onClick={() => {
        setError(""); void refresh(planId).catch(reason => setError(reason instanceof Error ? reason.message : "Refresh failed."));
      }}><RefreshCw size={14}/> Refresh</button>
    </div>
    {selectedObservation ? <>
      <div className="monitoring-verification-evidence">
        <div><small>Recorded value</small><strong>{selectedObservation.value.toLocaleString()} {selectedIndicator?.unit}</strong></div>
        <div><small>Measurement date</small><strong>{selectedObservation.date}</strong></div>
        <div><small>Verification state</small><strong>{selectedObservation.verification_status.replaceAll("_", " ")}</strong></div>
        <div><small>Source reference</small><strong>{selectedObservation.source_reference}</strong></div>
        <div><small>Recorded method</small><strong>{selectedObservation.verification_method}</strong></div>
        <div><small>Prior reviewer</small><strong>{selectedObservation.reviewed_by ?? selectedObservation.verified_by ?? "Not reviewed"}</strong></div>
      </div>
      {selectedObservation.review_notes && <p className="monitoring-verification-prior">Previous review: {selectedObservation.review_notes}</p>}
      {(selectedObservation.correction_history?.length ?? 0) > 0 && <details className="monitoring-correction-history">
        <summary>{selectedObservation.correction_history?.length} prior correction(s)</summary>
        {selectedObservation.correction_history?.map((item, index) => <p key={index}>
          {item.previous_value} → {item.corrected_value} · {item.corrected_by} · {item.corrected_at} · {item.reason}
        </p>)}
      </details>}
      <div className="monitoring-verification-form">
        <label>Review action<select value={action} onChange={event => setAction(event.target.value as Action)}>
          <option value="accept" disabled={selectedObservation.verification_status !== "recorded_unverified"}>Accept as verified</option>
          <option value="reject" disabled={selectedObservation.verification_status !== "recorded_unverified"}>Reject observation</option>
          <option value="correct">Correct recorded measurement</option>
        </select></label>
        <label>Reviewer name<input value={reviewer} maxLength={200} onChange={event => setReviewer(event.target.value)} placeholder="Name of reviewer"/></label>
        {action === "correct" && <>
          <label>Corrected value<input type="number" step="any" value={correctedValue} onChange={event => setCorrectedValue(event.target.value)}/></label>
          <label>Corrected source reference<input value={correctedSource} maxLength={1000} onChange={event => setCorrectedSource(event.target.value)}/></label>
          <label className="monitoring-verification-wide">Corrected measurement method<input value={correctedMethod} maxLength={2000} onChange={event => setCorrectedMethod(event.target.value)}/></label>
        </>}
        <label className="monitoring-verification-wide">{action === "correct" ? "Correction reason" : "Review notes"}<textarea rows={3} maxLength={4000} value={notes} onChange={event => setNotes(event.target.value)} placeholder="Record the evidence examined and reason for the decision."/></label>
        <div className="monitoring-verification-actions">
          <span>{action === "accept" ? "Acceptance records a named reviewer and review note." : action === "reject" ? "Rejection preserves the measurement and records why the value was not accepted." : "Correction preserves the previous value and resets verification to unverified."}</span>
          <button type="button" disabled={busy || !selectedPlan || !selectedObservation} onClick={() => void submitReview()}>
            <ClipboardCheck size={15}/>{busy ? "Saving review…" : "Save review decision"}
          </button>
        </div>
      </div>
    </> : <div className="monitoring-verification-empty"><ClipboardCheck size={20}/><p>Select a saved plan and observation. Plans without observations have nothing to verify.</p></div>}
    {error && <div className="quality-error" role="alert"><AlertCircle size={15}/>{error}</div>}
    {message && <div className="monitoring-verification-success" role="status"><CheckCircle2 size={15}/>{message}</div>}
    <p className="monitoring-verification-caveat">Reviewer names are entered manually and are not authenticated. Verification records a documented review, not an independent source audit. Corrected observations return to unverified status.</p>
  </section>;
}
