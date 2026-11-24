import { useCallback, useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, History, RefreshCw, ShieldCheck, XCircle } from "lucide-react";

type Observation = {
  date: string;
  value: number;
  verification_status: "recorded_unverified" | "verified" | "rejected";
  source_reference: string;
  verification_method: string;
  verified_by?: string | null;
  reviewed_by?: string | null;
  reviewed_at?: string | null;
  review_notes?: string | null;
  review_checklist?: EvidenceChecklist | null;
  correction_history?: Array<{
    previous_value: number; corrected_value: number; corrected_by: string;
    corrected_at: string; reason: string; previous_source_reference: string;
    corrected_source_reference: string; previous_verification_method: string;
    corrected_method: string;
  }>;
};
type Indicator = { indicator_id: string; name: string; unit: string; observations: Observation[] };
type MonitoringRecord = {
  plan_id: string; version: number; manifest: { site_id: string; geography: string; indicators: Indicator[] };
};
type EvidenceChecklist = {
  source_material_examined: boolean;
  site_and_date_match: boolean;
  indicator_and_unit_match: boolean;
  method_matches_indicator: boolean;
  transcription_reconciled: boolean;
};
const EVIDENCE_CHECKS = [
  { key: "source_material_examined", label: "I inspected the cited source material." },
  { key: "site_and_date_match", label: "The source matches the recorded site and observation date." },
  { key: "indicator_and_unit_match", label: "The source measures the declared indicator in the stated unit." },
  { key: "method_matches_indicator", label: "The recorded measurement method is appropriate and reproducible." },
  { key: "transcription_reconciled", label: "The entered value matches the source or the documented correction." },
] as const;
type EvidenceCheckKey = keyof EvidenceChecklist;
type Draft = {
  reviewer: string; notes: string; corrected_value: string;
  corrected_source_reference: string; corrected_method: string;
} & EvidenceChecklist;
const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";
const emptyDraft = (): Draft => ({
  reviewer: "", notes: "", corrected_value: "", corrected_source_reference: "", corrected_method: "",
  source_material_examined: false, site_and_date_match: false,
  indicator_and_unit_match: false, method_matches_indicator: false,
  transcription_reconciled: false,
});

export default function ObservationReviewWorkbench() {
  const [records, setRecords] = useState<MonitoringRecord[]>([]);
  const [drafts, setDrafts] = useState<Record<string, Draft>>({});
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const refresh = useCallback(async () => {
    const response = await fetch(`${API_BASE}/api/v1/monitoring-plans`);
    if (!response.ok) throw new Error("Saved monitoring plans are unavailable.");
    setRecords(await response.json() as MonitoringRecord[]);
  }, []);

  useEffect(() => {
    let active = true;
    fetch(`${API_BASE}/api/v1/monitoring-plans`)
      .then(async response => {
        if (!response.ok) throw new Error("Saved monitoring plans are unavailable.");
        return await response.json() as MonitoringRecord[];
      })
      .then(data => { if (active) setRecords(data); })
      .catch(reason => { if (active) setError(reason instanceof Error ? reason.message : "Unable to load observations."); });
    return () => { active = false; };
  }, []);

  function keyFor(plan: string, indicator: string, date: string) {
    return [plan, indicator, date].join("::");
  }

  function updateDraft<K extends keyof Draft>(key: string, field: K, value: Draft[K]) {
    setDrafts(current => ({
      ...current, [key]: { ...(current[key] ?? emptyDraft()), [field]: value },
    }));
  }

  async function submit(
    record: MonitoringRecord, indicator: Indicator, observation: Observation,
    action: "accept" | "reject" | "correct",
  ) {
    const key = keyFor(record.plan_id, indicator.indicator_id, observation.date);
    const draft = drafts[key] ?? emptyDraft();
    if (!draft.reviewer.trim() || !draft.notes.trim()) {
      setError("Enter the reviewer name and a decision note before submitting.");
      return;
    }
    const correctedValue = Number(draft.corrected_value);
    const reviewChecklist: EvidenceChecklist = {
      source_material_examined: draft.source_material_examined,
      site_and_date_match: draft.site_and_date_match,
      indicator_and_unit_match: draft.indicator_and_unit_match,
      method_matches_indicator: draft.method_matches_indicator,
      transcription_reconciled: draft.transcription_reconciled,
    };
    if (action !== "reject" && !EVIDENCE_CHECKS.every(check => reviewChecklist[check.key])) {
      setError("Confirm all five evidence checks before accepting or correcting an observation.");
      return;
    }
    if (action === "correct" && (
      !draft.corrected_value.trim() || !Number.isFinite(correctedValue) ||
      !draft.corrected_source_reference.trim() || !draft.corrected_method.trim()
    )) {
      setError("A correction requires a finite value, source reference and measurement method.");
      return;
    }
    setBusy(key); setError(""); setNotice("");
    try {
      const response = await fetch(
        `${API_BASE}/api/v1/monitoring-plans/${encodeURIComponent(record.plan_id)}/observations/${encodeURIComponent(indicator.indicator_id)}/${observation.date}/review`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            action, reviewer: draft.reviewer.trim(), notes: draft.notes.trim(),
            expected_version: record.version,
            ...(action === "reject" ? {} : { review_checklist: reviewChecklist }),
            ...(action === "correct" ? {
              corrected_value: correctedValue,
              corrected_source_reference: draft.corrected_source_reference.trim(),
              corrected_method: draft.corrected_method.trim(),
            } : {}),
          }),
        },
      );
      const payload = await response.json() as { detail?: string; version?: number };
      if (!response.ok) throw new Error(payload.detail ?? "Observation review failed.");
      setNotice(`${indicator.name} · ${observation.date}: ${action} recorded in plan version ${payload.version}.`);
      setDrafts(current => ({ ...current, [key]: emptyDraft() }));
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to save observation review.");
    } finally {
      setBusy("");
    }
  }

  const observations = records.flatMap(record => record.manifest.indicators.flatMap(indicator =>
    indicator.observations.map(observation => ({ record, indicator, observation })),
  ));
  const pending = observations.filter(item => item.observation.verification_status === "recorded_unverified").length;
  const rejected = observations.filter(item => item.observation.verification_status === "rejected").length;
  const verified = observations.filter(item => item.observation.verification_status === "verified").length;

  return <section className="observation-review-workbench">
    <div className="monitoring-section-title">
      <div><span className="quality-eyebrow">FIELD DATA GOVERNANCE</span><h3>Observation verification</h3>
        <p>Review each saved measurement against its cited source. Every decision appends a new, traceable plan version.</p></div>
      <button type="button" className="monitoring-review-refresh" onClick={() => { setError(""); void refresh().catch(reason => setError(reason instanceof Error ? reason.message : "Refresh failed.")); }}><RefreshCw size={14}/> Refresh</button>
    </div>
    <div className="observation-review-summary">
      <div><strong>{pending}</strong><span>Awaiting review</span></div>
      <div><strong>{verified}</strong><span>Verified</span></div>
      <div><strong>{rejected}</strong><span>Rejected</span></div>
    </div>
    {error && <div className="quality-error" role="alert"><AlertCircle size={15}/>{error}</div>}
    {notice && <div className="monitoring-review-notice" role="status"><CheckCircle2 size={15}/>{notice}</div>}
    {observations.length === 0 && <p className="monitoring-review-empty">No saved field observations are awaiting review.</p>}
    {records.map(record => record.manifest.indicators.flatMap(indicator => indicator.observations.map(observation => {
      const key = keyFor(record.plan_id, indicator.indicator_id, observation.date);
      const draft = drafts[key] ?? emptyDraft();
      const isExpanded = Boolean(expanded[key]);
      const isPending = observation.verification_status === "recorded_unverified";
      return <article className="observation-review-card" key={key}>
        <div className="observation-review-heading">
          <div><strong>{indicator.name}</strong><span>{record.manifest.site_id} · {record.manifest.geography} · {indicator.indicator_id} · plan v{record.version}</span></div>
          <span className={`observation-status observation-status-${observation.verification_status}`}>{observation.verification_status.replaceAll("_", " ")}</span>
        </div>
        <div className="observation-review-value">
          <strong>{observation.value.toLocaleString()} <small>{indicator.unit}</small></strong>
          <span>{observation.date}</span>
        </div>
        <dl className="observation-review-source">
          <div><dt>Source reference</dt><dd>{observation.source_reference}</dd></div>
          <div><dt>Measurement method</dt><dd>{observation.verification_method}</dd></div>
          {observation.verified_by && <div><dt>Verified by</dt><dd>{observation.verified_by}</dd></div>}
          {observation.reviewed_by && <div><dt>Last reviewed by</dt><dd>{observation.reviewed_by} · {observation.reviewed_at}</dd></div>}
          {observation.review_notes && <div><dt>Review note</dt><dd>{observation.review_notes}</dd></div>}
          {observation.review_checklist && <div><dt>Evidence checklist</dt><dd>{EVIDENCE_CHECKS.filter(check => observation.review_checklist?.[check.key]).length}/5 confirmed</dd></div>}
        </dl>
        {(observation.correction_history?.length ?? 0) > 0 && <div className="observation-correction-history">
          <strong><History size={13}/> Correction history</strong>
          {observation.correction_history?.map((change, index) => <p key={index}>
            {change.previous_value.toLocaleString()} → {change.corrected_value.toLocaleString()} {indicator.unit}
            <span>Corrected by {change.corrected_by} · {change.corrected_at} · {change.reason}</span>
            <span>Source: {change.previous_source_reference} → {change.corrected_source_reference}</span>
            <span>Method: {change.previous_verification_method} → {change.corrected_method}</span>
          </p>)}
        </div>}
        <button type="button" className="observation-review-toggle" onClick={() => setExpanded(current => ({...current,[key]:!current[key]}))}>
          {isExpanded ? "Close review" : "Review or correct observation"}
        </button>
        {isExpanded && <div className="observation-review-form">
          <label>Reviewer name<input value={draft.reviewer} onChange={event => updateDraft(key,"reviewer",event.target.value)} maxLength={200}/></label>
          <label>Review note / correction reason<textarea value={draft.notes} onChange={event => updateDraft(key,"notes",event.target.value)} maxLength={4000} rows={2} placeholder="Record what source material was checked and the basis for this decision."/></label>
          <fieldset className="observation-evidence-checklist">
            <legend>Evidence review checklist · required to accept or correct</legend>
            {EVIDENCE_CHECKS.map(check => <label key={check.key}>
              <input type="checkbox" checked={draft[check.key]} onChange={event => updateDraft(key,check.key,event.target.checked)}/>
              <span>{check.label}</span>
            </label>)}
            <p>These are reviewer attestations. The platform does not inspect or authenticate the cited source.</p>
          </fieldset>
          <div className="observation-correction-fields">
            <label>Corrected value<input inputMode="decimal" value={draft.corrected_value} onChange={event => updateDraft(key,"corrected_value",event.target.value)} placeholder={String(observation.value)}/></label>
            <label>Corrected source reference<input value={draft.corrected_source_reference} onChange={event => updateDraft(key,"corrected_source_reference",event.target.value)} placeholder={observation.source_reference}/></label>
            <label>Corrected measurement method<input value={draft.corrected_method} onChange={event => updateDraft(key,"corrected_method",event.target.value)} placeholder={observation.verification_method}/></label>
          </div>
          <p className="observation-correction-help">A correction preserves the previous value and source in the record. The corrected observation returns to unverified status and needs a fresh review.</p>
          <div className="observation-review-actions">
            {isPending && <button type="button" disabled={busy===key || !EVIDENCE_CHECKS.every(check => draft[check.key])} onClick={() => void submit(record,indicator,observation,"accept")}><ShieldCheck size={14}/> Accept and verify</button>}
            {isPending && <button type="button" className="observation-reject" disabled={busy===key} onClick={() => void submit(record,indicator,observation,"reject")}><XCircle size={14}/> Reject</button>}
            <button type="button" className="observation-correct" disabled={busy===key || !EVIDENCE_CHECKS.every(check => draft[check.key])} onClick={() => void submit(record,indicator,observation,"correct")}>Save correction</button>
          </div>
        </div>}
      </article>;
    })))}
    <p className="observation-review-footnote">Verification records reviewer declarations and source references. The platform does not independently authenticate documents or prove measurement accuracy. Rejected observations remain in the history and are excluded from verified counts.</p>
  </section>;
}
