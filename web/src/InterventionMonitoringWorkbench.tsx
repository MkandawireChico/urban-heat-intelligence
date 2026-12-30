import { authenticatedFetch } from "./auth/authenticatedFetch";
import { useEffect, useMemo, useRef, useState } from "react";
import type { FormEvent } from "react";
import { Activity, AlertCircle, Plus, ShieldAlert, Trash2 } from "lucide-react";
import MonitoringImportWorkbench from "./MonitoringImportWorkbench";
import ObservationReviewWorkbench from "./ObservationReviewWorkbench";

type Observation = {
  date: string;
  value: number;
  verification_status: "recorded_unverified" | "verified" | "rejected";
  source_reference: string;
  verification_method: string;
  verified_by: string | null;
  notes: string | null;
  reviewed_by?: string | null;
  reviewed_at?: string | null;
  review_notes?: string | null;
};
type Assessment = {
  status: string;
  plan_id: string;
  intervention_id: string;
  site_id: string;
  indicators: Array<{
    indicator_id: string;
    indicator_type: "output" | "outcome";
    name: string;
    unit: string;
    baseline: { date: string | null; value: number | null; status: string };
    target: { date: string; value: number; rationale: string };
    observations: Observation[];
    latest_observation: Observation | null;
    progress_status: string;
    observation_count: number;
    verified_observation_count: number;
    target_attainment: string;
  }>;
  summary: {
    indicator_count: number;
    output_indicator_count: number;
    outcome_indicator_count: number;
    indicators_with_observations: number;
    verified_observation_count: number;
  };
  limitations: string[];
};
type ExtraIndicator = {
  indicator_id: string; indicator_type: "output" | "outcome"; name: string; unit: string;
  measurement_method: string; data_source: string; collection_frequency: string;
  responsible_party: string; target_direction: "higher" | "lower" | "monitor_only";
  baseline_status: "measured" | "unavailable" | "not_applicable";
  baseline_date: string; baseline_value: string; baseline_source: string;
  target_date: string; target_value: string; target_rationale: string;
  observations: Observation[];
  draft_date: string; draft_value: string; draft_source: string;
  draft_method: string; draft_status: "recorded_unverified";
};

function emptyExtraIndicator(index: number): ExtraIndicator {
  return {
    indicator_id: `IND-${Date.now()}-${index}`, indicator_type: "output",
    name: "", unit: "", measurement_method: "", data_source: "",
    collection_frequency: "Monthly", responsible_party: "", target_direction: "higher",
    baseline_status: "unavailable", baseline_date: "", baseline_value: "",
    baseline_source: "", target_date: "", target_value: "", target_rationale: "",
    observations: [], draft_date: today, draft_value: "", draft_source: "",
    draft_method: "", draft_status: "recorded_unverified",
  };
}

type MonitoringRecord = { plan_id: string; version: number; record_hash: string; manifest: Record<string, unknown>; assessment: Assessment };
type DecisionLinkSnapshot = {
  status: "resolved" | "unavailable";
  decision_id: string;
  decision_version?: number;
  decision_record_hash?: string;
  pinned_decision_version?: number;
  pinned_decision_hash?: string;
  current_matches_pinned?: boolean;
  decision_title?: string;
  boundary_version?: string;
  matched_evidence_references?: Array<{
    evidence_id: string;
    source_version: string;
    decision_source_version: string;
    review_status: string;
    relevance_to_blantyre: string;
    linked_to_decision: boolean;
  }>;
  unmatched_evidence_references?: string[];
  version_mismatches?: string[];
  missing_from_evidence_register?: string[];
  missing_decision_backlinks?: string[];
  evidence_reference_snapshot?: Array<{evidence_id: string; source_version: string; decision_source_version: string; review_status: string; relevance_to_blantyre: string; linked_to_decision: boolean}>;
  reason?: string;
};

type HistoryEvent = { version: number; action: string; recorded_at: string; event_hash: string; assessment: Assessment };
type HistoryItem = { id: number; savedAt: string; assessment: Assessment };
type MonitoringAlert = {
  alert_id: string; alert_type: string; severity: "follow_up" | "review";
  plan_id: string; site_id: string; indicator_id: string; indicator_name: string;
  observed_date: string | null; message: string; recommended_action: string;
  is_effectiveness_finding: false;
};
type AlertReview = {
  alert_id: string; disposition: "reviewed" | "action_required" | "not_applicable";
  reviewer: string; notes: string; reviewed_at: string;
};
type AlertDraft = {
  disposition: "reviewed" | "action_required" | "not_applicable";
  reviewer: string; notes: string;
};

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

function validateMonitoringAlerts(value: unknown): MonitoringAlert[] {
  if (typeof value !== "object" || value === null || Array.isArray(value) || !Array.isArray((value as Record<string, unknown>).alerts)) {
    throw new Error("Monitoring alert response did not contain an alert list.");
  }
  const alerts = ((value as {alerts: unknown[]}).alerts).map((entry, index): MonitoringAlert => {
    if (typeof entry !== "object" || entry === null || Array.isArray(entry)) throw new Error("Monitoring alert " + (index + 1) + " is invalid.");
    const item = entry as Record<string, unknown>;
    if (typeof item.alert_id !== "string" || !item.alert_id.trim() || typeof item.alert_type !== "string" || !item.alert_type.trim() ||
      !["follow_up", "review"].includes(String(item.severity)) || typeof item.plan_id !== "string" || !item.plan_id.trim() ||
      typeof item.site_id !== "string" || typeof item.indicator_id !== "string" || !item.indicator_id.trim() ||
      typeof item.indicator_name !== "string" || !item.indicator_name.trim() ||
      (item.observed_date !== null && (typeof item.observed_date !== "string" || Number.isNaN(Date.parse(item.observed_date)))) ||
      typeof item.message !== "string" || !item.message.trim() || typeof item.recommended_action !== "string" || !item.recommended_action.trim() ||
      item.is_effectiveness_finding !== false) throw new Error("Monitoring alert " + (index + 1) + " failed validation.");
    return item as unknown as MonitoringAlert;
  });
  if (new Set(alerts.map(item => item.alert_id)).size !== alerts.length) throw new Error("Monitoring alert register contains duplicate alert IDs.");
  return alerts;
}

function validateAlertReviews(value: unknown): AlertReview[] {
  if (!Array.isArray(value)) throw new Error("Monitoring alert review response is invalid.");
  const reviews = value.map((entry, index): AlertReview => {
    if (typeof entry !== "object" || entry === null || Array.isArray(entry)) throw new Error("Alert review " + (index + 1) + " is invalid.");
    const item = entry as Record<string, unknown>;
    if (typeof item.alert_id !== "string" || !item.alert_id.trim() ||
      !["reviewed", "action_required", "not_applicable"].includes(String(item.disposition)) ||
      typeof item.reviewer !== "string" || !item.reviewer.trim() || typeof item.notes !== "string" || !item.notes.trim() ||
      typeof item.reviewed_at !== "string" || Number.isNaN(Date.parse(item.reviewed_at))) {
      throw new Error("Alert review " + (index + 1) + " failed validation.");
    }
    return item as unknown as AlertReview;
  });
  if (new Set(reviews.map(item => item.alert_id)).size !== reviews.length) throw new Error("Alert review register contains duplicate alert IDs.");
  return reviews;
}


async function apiFailureMessage(response: Response, fallback: string): Promise<string> {
  try {
    const payload = await response.json() as unknown;
    if (typeof payload === "object" && payload !== null && !Array.isArray(payload)) {
      const detail = (payload as Record<string, unknown>).detail;
      if (typeof detail === "string") return detail;
    }
  } catch {
    // Keep the fallback when the server returns a non-JSON error.
  }
  return fallback;
}


const today = new Date().toISOString().slice(0, 10);


async function resolveDecisionLink(
  decisionId: string,
  boundaryVersion: string,
  evidenceReferences: string[],
  pinnedVersion?: number,
  pinnedHash?: string,
): Promise<DecisionLinkSnapshot> {
  const response = await authenticatedFetch(`${API_BASE}/api/v1/decisions/${encodeURIComponent(decisionId)}`);
  if (!response.ok) throw new Error(`Decision record ${decisionId} could not be resolved (HTTP ${response.status}).`);
  const value = await response.json() as unknown;
  if (typeof value !== "object" || value === null || Array.isArray(value)) throw new Error("Decision register returned an invalid record.");
  const envelope = value as Record<string, unknown>;
  const record = envelope.record as Record<string, unknown> | null;
  const geography = record?.geography as Record<string, unknown> | null;
  if (envelope.decision_id !== decisionId || !Number.isInteger(envelope.version) || (envelope.version as number) < 1 ||
    typeof envelope.record_hash !== "string" || !/^[a-f0-9]{64}$/i.test(envelope.record_hash) ||
    !record || record.decision_id !== decisionId ||
    typeof record.title !== "string" || !record.title.trim() ||
    !geography || typeof geography.boundary_version !== "string" ||
    !Array.isArray(record.evidence_links)) {
    throw new Error("Decision record is missing a valid identity, version, hash, geography or evidence register.");
  }
  const decisionBoundary = geography.boundary_version.trim();
  if (decisionBoundary && boundaryVersion.trim() && decisionBoundary !== boundaryVersion.trim()) {
    throw new Error(`Boundary version mismatch: monitoring uses "${boundaryVersion.trim()}" but decision ${decisionId} uses "${decisionBoundary}".`);
  }
  const decisionEvidence = record.evidence_links.map((item, index) => {
    if (typeof item !== "object" || item === null || Array.isArray(item)) throw new Error(`Decision evidence link ${index + 1} is invalid.`);
    const link = item as Record<string, unknown>;
    if (typeof link.evidence_id !== "string" || !link.evidence_id.trim() ||
      typeof link.source_version !== "string" || !Array.isArray(link.limitations)) {
      throw new Error(`Decision evidence link ${index + 1} is missing its ID, version or limitations.`);
    }
    return {evidence_id: link.evidence_id, source_version: link.source_version};
  });
  if (new Set(decisionEvidence.map(item => item.evidence_id)).size !== decisionEvidence.length) throw new Error("Decision record contains duplicate evidence IDs.");
  const decisionById = new Map(decisionEvidence.map(item => [item.evidence_id, item]));
  let evidenceById = new Map<string, {source_version: string; review_status: string; relevance_to_blantyre: string; linked_decisions: string[]}>();
  if (evidenceReferences.length) {
    const evidenceResponse = await authenticatedFetch(`${API_BASE}/api/v1/evidence`);
    if (!evidenceResponse.ok) throw new Error(`Evidence register could not be loaded (HTTP ${evidenceResponse.status}).`);
    const evidenceValue = await evidenceResponse.json() as unknown;
    if (typeof evidenceValue !== "object" || evidenceValue === null || Array.isArray(evidenceValue)) throw new Error("Evidence register returned an invalid response.");
    const evidencePayload = evidenceValue as Record<string, unknown>;
    if (evidencePayload.status !== "evidence_register" || !Array.isArray(evidencePayload.records)) throw new Error("Evidence register metadata is incomplete.");
    const evidenceRecords = evidencePayload.records.map((entry, index) => {
      if (typeof entry !== "object" || entry === null || Array.isArray(entry)) throw new Error(`Evidence record ${index + 1} is invalid.`);
      const item = entry as Record<string, unknown>;
      if (typeof item.evidence_id !== "string" || !item.evidence_id.trim() ||
        typeof item.source_version !== "string" || !item.source_version.trim() ||
        !["unreviewed", "screened", "appraised", "excluded"].includes(String(item.review_status)) ||
        !["direct", "contextual", "uncertain", "not_assessed"].includes(String(item.relevance_to_blantyre)) ||
        !Array.isArray(item.linked_decisions) || !item.linked_decisions.every(link => typeof link === "string")) {
        throw new Error(`Evidence record ${index + 1} has invalid linkage metadata.`);
      }
      return {
        evidence_id: item.evidence_id,
        source_version: item.source_version,
        review_status: item.review_status,
        relevance_to_blantyre: item.relevance_to_blantyre,
        linked_decisions: item.linked_decisions as string[],
      };
    });
    if (new Set(evidenceRecords.map(item => item.evidence_id)).size !== evidenceRecords.length) {
      throw new Error("Evidence register contains duplicate IDs.");
    }
      evidenceById = new Map<string, {
        source_version: string;
        review_status: string;
        relevance_to_blantyre: string;
        linked_decisions: string[];
      }>(
        evidenceRecords.map(item => [
          item.evidence_id,
          {
            source_version: String(item.source_version),
            review_status: String(item.review_status),
            relevance_to_blantyre: String(item.relevance_to_blantyre),
            linked_decisions: item.linked_decisions,
          },
        ]),
      );
  }
  const evidenceReferenceSnapshot = evidenceReferences.flatMap(reference => {
    const decisionItem = decisionById.get(reference);
    const evidenceItem = evidenceById.get(reference);
    if (!decisionItem || !evidenceItem) return [];
    return [{
      evidence_id: reference,
      source_version: evidenceItem.source_version,
      decision_source_version: decisionItem.source_version,
      review_status: evidenceItem.review_status,
      relevance_to_blantyre: evidenceItem.relevance_to_blantyre,
      linked_to_decision: evidenceItem.linked_decisions.includes(decisionId),
    }];
  });
  const matched = evidenceReferenceSnapshot.filter(item => item.source_version === item.decision_source_version);
  const versionMismatches = evidenceReferences.filter(reference => {
    const linked = decisionById.get(reference);
    const evidence = evidenceById.get(reference);
    return Boolean(linked && evidence && linked.source_version !== evidence.source_version);
  });
  const missingFromRegister = evidenceReferences.filter(reference => decisionById.has(reference) && !evidenceById.has(reference));
  const missingBacklinks = matched.filter(item => !item.linked_to_decision).map(item => item.evidence_id);
  return {
    status: "resolved",
    decision_id: decisionId,
    decision_version: envelope.version as number,
    decision_record_hash: envelope.record_hash,
    pinned_decision_version: pinnedVersion ?? envelope.version as number,
    pinned_decision_hash: pinnedHash ?? envelope.record_hash,
    current_matches_pinned: pinnedVersion === undefined ||
      (pinnedVersion === envelope.version && pinnedHash === envelope.record_hash),
    decision_title: record.title,
    boundary_version: decisionBoundary,
    matched_evidence_references: matched,
    evidence_reference_snapshot: evidenceReferenceSnapshot,
    unmatched_evidence_references: evidenceReferences.filter(reference => !decisionById.has(reference)),
    version_mismatches: versionMismatches,
    missing_from_evidence_register: missingFromRegister,
    missing_decision_backlinks: missingBacklinks,
  };
}

function validateMonitoringRecord(value: unknown, index = 0): MonitoringRecord {
  if (typeof value !== "object" || value === null || Array.isArray(value)) throw new Error(`Monitoring record ${index + 1} is invalid.`);
  const item = value as Record<string, unknown>;
  const manifest = item.manifest as Record<string, unknown> | null;
  const assessment = item.assessment as Record<string, unknown> | null;
  const summary = assessment?.summary as Record<string, unknown> | null;
  const indicators = assessment?.indicators;
  if (typeof item.plan_id !== "string" || !item.plan_id.trim() ||
    !Number.isInteger(item.version) || (item.version as number) < 1 ||
    typeof item.record_hash !== "string" || !/^[a-f0-9]{64}$/i.test(item.record_hash) ||
    !manifest || manifest.plan_id !== item.plan_id || !assessment ||
    assessment.plan_id !== item.plan_id || !Array.isArray(indicators) || !indicators.length || !summary) {
    throw new Error(`Monitoring record ${index + 1} has invalid identity, hash or assessment data.`);
  }
  const ids = indicators.map((entry, i) => {
    if (typeof entry !== "object" || entry === null || Array.isArray(entry)) throw new Error(`Monitoring indicator ${i + 1} is invalid.`);
    const indicator = entry as Record<string, unknown>;
    if (typeof indicator.indicator_id !== "string" || !indicator.indicator_id.trim() ||
      typeof indicator.name !== "string" || !indicator.name.trim() ||
      typeof indicator.unit !== "string" || !["output", "outcome"].includes(String(indicator.indicator_type)) ||
      !Array.isArray(indicator.observations) || typeof indicator.baseline !== "object" || indicator.baseline === null ||
      typeof indicator.target !== "object" || indicator.target === null) throw new Error(`Monitoring indicator ${i + 1} has invalid fields.`);
    return indicator.indicator_id;
  });
  if (new Set(ids).size !== ids.length) throw new Error("Monitoring record contains duplicate indicator IDs.");

  const evidenceReferences = manifest.evidence_references;
  if (!Array.isArray(evidenceReferences) || !evidenceReferences.every(reference => typeof reference === "string" && reference.trim()) ||
    new Set(evidenceReferences).size !== evidenceReferences.length) throw new Error("Monitoring manifest evidence references are invalid.");
  const decisionVersion = manifest.decision_record_version;
  const decisionHash = manifest.decision_record_hash;
  if ((decisionVersion !== undefined || decisionHash !== undefined) &&
    (!Number.isInteger(decisionVersion) || (decisionVersion as number) < 1 ||
      typeof decisionHash !== "string" || !/^[a-f0-9]{64}$/i.test(decisionHash) ||
      typeof manifest.decision_id !== "string" || !manifest.decision_id.trim())) {
    throw new Error("Monitoring manifest decision snapshot is incomplete.");
  }
  if (manifest.evidence_reference_snapshot !== undefined) {
    if (!Array.isArray(manifest.evidence_reference_snapshot)) throw new Error("Monitoring evidence reference snapshot is invalid.");
    const snapshotIds = manifest.evidence_reference_snapshot.map((entry, index) => {
      if (typeof entry !== "object" || entry === null || Array.isArray(entry)) throw new Error(`Evidence snapshot ${index + 1} is invalid.`);
      const snapshot = entry as Record<string, unknown>;
      if (typeof snapshot.evidence_id !== "string" || !evidenceReferences.includes(snapshot.evidence_id) ||
        typeof snapshot.source_version !== "string" || !snapshot.source_version.trim() ||
        typeof snapshot.decision_source_version !== "string" || !snapshot.decision_source_version.trim() ||
        !["unreviewed", "screened", "appraised", "excluded"].includes(String(snapshot.review_status)) ||
        !["direct", "contextual", "uncertain", "not_assessed"].includes(String(snapshot.relevance_to_blantyre)) ||
        typeof snapshot.linked_to_decision !== "boolean") throw new Error(`Evidence snapshot ${index + 1} has invalid cross-reference metadata.`);
      return snapshot.evidence_id;
    });
    if (new Set(snapshotIds).size !== snapshotIds.length || (snapshotIds.length > 0 && decisionVersion === undefined)) {
      throw new Error("Monitoring evidence snapshots must be unique and tied to a versioned decision.");
    }
  }
  const count = (key: string) => Number.isInteger(summary[key]) && (summary[key] as number) >= 0;
  const observedIndicators = indicators.filter(entry => (entry as Record<string, unknown>).observations instanceof Array && ((entry as Record<string, unknown>).observations as unknown[]).length > 0).length;
  const verifiedObservations = indicators.reduce((total, entry) => total + (((entry as Record<string, unknown>).observations as unknown[]).filter(observation =>
    typeof observation === "object" && observation !== null &&
    (observation as Record<string, unknown>).verification_status === "verified"
  ).length), 0);
  if (!count("indicator_count") || summary.indicator_count !== indicators.length ||
    !count("output_indicator_count") || !count("outcome_indicator_count") ||
    (summary.output_indicator_count as number) !== indicators.filter(entry => (entry as Record<string, unknown>).indicator_type === "output").length ||
    (summary.outcome_indicator_count as number) !== indicators.filter(entry => (entry as Record<string, unknown>).indicator_type === "outcome").length ||
    !count("indicators_with_observations") || summary.indicators_with_observations !== observedIndicators ||
    !count("verified_observation_count") || summary.verified_observation_count !== verifiedObservations ||
    typeof assessment.status !== "string" || !Array.isArray(assessment.limitations) ||
    !assessment.limitations.every(item => typeof item === "string")) {
    throw new Error("Monitoring assessment summary does not reconcile with its indicators and observations.");
  }
  return item as unknown as MonitoringRecord;
}

function validateMonitoringRecords(value: unknown): MonitoringRecord[] {
  if (!Array.isArray(value)) throw new Error("Monitoring register must be a list.");
  const records = value.map((item, index) => validateMonitoringRecord(item, index));
  if (new Set(records.map(item => item.plan_id)).size !== records.length) throw new Error("Monitoring register contains duplicate plan IDs.");
  return records;
}

function validateMonitoringHistory(value: unknown, planId: string, version: number, recordHash: string): {verified: boolean; events: HistoryEvent[]} {
  if (typeof value !== "object" || value === null || Array.isArray(value)) throw new Error("Monitoring audit history is invalid.");
  const payload = value as Record<string, unknown>;
  if (payload.plan_id !== planId || typeof payload.verified !== "boolean" || !Array.isArray(payload.events) || !payload.events.length) {
    throw new Error("Monitoring audit history is missing required identity or integrity fields.");
  }
  let previousHash = "";
  let previousTimestamp = Number.NEGATIVE_INFINITY;
  const seenHashes = new Set<string>();
  const events = payload.events.map((entry, index) => {
    if (typeof entry !== "object" || entry === null || Array.isArray(entry)) throw new Error(`Monitoring audit event ${index + 1} is invalid.`);
    const event = entry as Record<string, unknown>;
    const timestamp = typeof event.recorded_at === "string" ? Date.parse(event.recorded_at) : Number.NaN;
    if (event.version !== index + 1 || !["created", "updated"].includes(String(event.action)) ||
      event.previous_hash !== previousHash || typeof event.event_hash !== "string" ||
      !/^[a-f0-9]{64}$/i.test(event.event_hash) || seenHashes.has(event.event_hash) || !Number.isFinite(timestamp) || timestamp < previousTimestamp ||
      typeof event.assessment !== "object" || event.assessment === null ||
      (event.assessment as Record<string, unknown>).plan_id !== planId) {
      throw new Error(`Monitoring audit event ${index + 1} failed sequence or hash-link checks.`);
    }
    previousHash = event.event_hash;
    previousTimestamp = timestamp;
    seenHashes.add(event.event_hash);
    return event as unknown as HistoryEvent;
  });
  if (events.length !== version || previousHash !== recordHash) throw new Error("Monitoring audit history does not match the current record version and hash.");
  return {verified: payload.verified, events};
}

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
  const [observationNotes, setObservationNotes] = useState("");
  const [observations, setObservations] = useState<Observation[]>([]);
  const [extraIndicators, setExtraIndicators] = useState<ExtraIndicator[]>([]);
  const [assessment, setAssessment] = useState<Assessment | null>(null);
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [records, setRecords] = useState<MonitoringRecord[]>([]);
  const [selectedTrend, setSelectedTrend] = useState("");
  const [monitoringAlerts, setMonitoringAlerts] = useState<MonitoringAlert[]>([]);
  const [alertReviews, setAlertReviews] = useState<AlertReview[]>([]);
  const [alertDrafts, setAlertDrafts] = useState<Record<string, AlertDraft>>({});
  const [alertRegisterError, setAlertRegisterError] = useState("");
  const [alertRegisterLoading, setAlertRegisterLoading] = useState(false);
  const alertRegisterRequestId = useRef(0);
  const alertRegisterController = useRef<AbortController | null>(null);
  const recordsController = useRef<AbortController | null>(null);
  const [reviewBusy, setReviewBusy] = useState("");

  const [currentVersion, setCurrentVersion] = useState<number | null>(null);
  const [currentHash, setCurrentHash] = useState("");
  const [auditHistory, setAuditHistory] = useState<HistoryEvent[]>([]);
  const [decisionLinkSnapshot, setDecisionLinkSnapshot] = useState<DecisionLinkSnapshot | null>(null);
  const [auditVerified, setAuditVerified] = useState<boolean | null>(null);
  const [storageError, setStorageError] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const loadPlanRequestId = useRef(0);
  const loadPlanController = useRef<AbortController | null>(null);
  const compileInFlight = useRef(false);

  useEffect(() => () => {
    loadPlanRequestId.current += 1;
    loadPlanController.current?.abort();
    loadPlanController.current = null;
    alertRegisterRequestId.current += 1;
    alertRegisterController.current?.abort();
    recordsController.current?.abort();
  }, []);

  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    recordsController.current = controller;
    authenticatedFetch(`${API_BASE}/api/v1/monitoring-plans`, { signal: controller.signal })
      .then(async response => {
        if (!response.ok) {
          throw new Error(await apiFailureMessage(response, "Persistent monitoring records are unavailable."));
        }
        return response.json() as Promise<MonitoringRecord[]>;
      })
      .then(data => { if (active) setRecords(validateMonitoringRecords(data)); })
      .catch(reason => { if (active && !controller.signal.aborted) setStorageError(reason instanceof Error ? reason.message : "Monitoring storage unavailable."); });
    return () => {
      active = false;
      controller.abort();
      if (recordsController.current === controller) recordsController.current = null;
    };
  }, []);


  async function loadAlertRegister() {
    alertRegisterController.current?.abort();
    const controller = new AbortController();
    alertRegisterController.current = controller;
    const requestId = ++alertRegisterRequestId.current;
    setAlertRegisterLoading(true);
    setAlertRegisterError("");
    try {
      const [alertsResponse, reviewsResponse] = await Promise.all([
        authenticatedFetch(`${API_BASE}/api/v1/monitoring-alerts`, { signal: controller.signal }),
        authenticatedFetch(`${API_BASE}/api/v1/monitoring-alert-reviews`, { signal: controller.signal }),
      ]);
      if (!alertsResponse.ok || !reviewsResponse.ok) {
        const failedResponse = !alertsResponse.ok ? alertsResponse : reviewsResponse;
        throw new Error(await apiFailureMessage(failedResponse, "Monitoring alert register is unavailable."));
      }
      const alertPayload = await alertsResponse.json() as unknown;
      const reviewPayload = await reviewsResponse.json() as unknown;
      const loadedAlerts = validateMonitoringAlerts(alertPayload);
      const loadedReviews = validateAlertReviews(reviewPayload);
      if (requestId !== alertRegisterRequestId.current) return false;
      setMonitoringAlerts(loadedAlerts);
      setAlertReviews(loadedReviews);
      return true;
    } catch (reason) {
      if (!controller.signal.aborted && requestId === alertRegisterRequestId.current) {
        setMonitoringAlerts([]);
        setAlertReviews([]);
        setAlertRegisterError(reason instanceof Error ? reason.message : "Monitoring alerts unavailable.");
      }
      return false;
    } finally {
      if (alertRegisterController.current === controller) alertRegisterController.current = null;
      if (requestId === alertRegisterRequestId.current) setAlertRegisterLoading(false);
    }
  }

  useEffect(() => {
    void loadAlertRegister();
    return () => { alertRegisterRequestId.current += 1; };
  }, []);


  async function submitAlertReview(alert: MonitoringAlert) {
    const draft = alertDrafts[alert.alert_id] ?? {disposition:"reviewed" as const, reviewer:"", notes:""};
    if (!draft.reviewer.trim() || !draft.notes.trim()) {
      setError("Enter the reviewer and a review note before saving an alert disposition.");
      return;
    }
    setReviewBusy(alert.alert_id); setError("");
    try {
      const response = await authenticatedFetch(`${API_BASE}/api/v1/monitoring-alert-reviews`, {
        method: "POST", headers: {"Content-Type":"application/json"},
        body: JSON.stringify({
          alert_id: alert.alert_id, plan_id: alert.plan_id,
          indicator_id: alert.indicator_id, disposition: draft.disposition,
          reviewer: draft.reviewer.trim(), notes: draft.notes.trim(),
        }),
      });
      const payload = await response.json() as AlertReview | {detail?: string};
      if (!response.ok) throw new Error("detail" in payload && payload.detail ? payload.detail : "Unable to save alert review.");
      const refreshed = await loadAlertRegister();
      if (!refreshed) setError("The alert disposition was saved, but the alert register could not be refreshed. Use Retry alert register.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to save alert review.");
    } finally {
      setReviewBusy("");
    }
  }

  function startNewPlan() {
    loadPlanRequestId.current += 1;
    setPlanId(`monitoring-${Date.now()}`);
    setInterventionId(""); setSiteId(""); setDecisionId(""); setFeasibilityId("");
    setGeography("Blantyre, Malawi"); setBoundaryVersion(""); setEvidenceRefs("");
    setIndicatorId("OUT-01"); setIndicatorType("output"); setName(""); setUnit("");
    setMethod(""); setSource(""); setFrequency("Monthly"); setResponsible("");
    setDirection("higher"); setBaselineStatus("unavailable"); setBaselineDate("");
    setBaselineValue(""); setBaselineSource(""); setTargetDate(""); setTargetValue("");
    setTargetRationale(""); setObservations([]); setExtraIndicators([]); setAssessment(null);
    setCurrentVersion(null); setCurrentHash(""); setAuditHistory([]); setAuditVerified(null); setDecisionLinkSnapshot(null); setError(""); setStorageError("");
  }

  async function loadSavedPlan(planIdToLoad: string) {
    loadPlanController.current?.abort();
    const controller = new AbortController();
    loadPlanController.current = controller;
    const requestId = ++loadPlanRequestId.current;
    setError("");
    setStorageError("");
    try {
      const [recordResponse, historyResponse] = await Promise.all([
        authenticatedFetch(`${API_BASE}/api/v1/monitoring-plans/${encodeURIComponent(planIdToLoad)}`, { signal: controller.signal }),
        authenticatedFetch(`${API_BASE}/api/v1/monitoring-plans/${encodeURIComponent(planIdToLoad)}/history`, { signal: controller.signal }),
      ]);
      if (!recordResponse.ok || !historyResponse.ok) {
        const failedResponse = !recordResponse.ok ? recordResponse : historyResponse;
        throw new Error(await apiFailureMessage(failedResponse, "Unable to retrieve the selected monitoring plan."));
      }
      const record = validateMonitoringRecord(await recordResponse.json() as unknown);
      const audit = validateMonitoringHistory(await historyResponse.json() as unknown, record.plan_id, record.version, record.record_hash);
      if (requestId !== loadPlanRequestId.current) return;
      const manifest = record.manifest as {
        intervention_id: string; site_id: string; decision_id: string | null;
        feasibility_assessment_id: string; geography: string; boundary_version: string;
        evidence_references: string[];
        decision_record_version?: number;
        decision_record_hash?: string;
        evidence_reference_snapshot?: Array<{
          evidence_id: string; source_version: string; decision_source_version: string; review_status: string;
          relevance_to_blantyre: string; linked_to_decision: boolean;
        }>;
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
      if (manifest.decision_id) {
        try {
          const snapshot = await resolveDecisionLink(manifest.decision_id, manifest.boundary_version, manifest.evidence_references, manifest.decision_record_version, manifest.decision_record_hash);
          if (requestId !== loadPlanRequestId.current) return;
          setDecisionLinkSnapshot(snapshot);
        } catch (reason) {
          if (requestId !== loadPlanRequestId.current) return;
          setDecisionLinkSnapshot({status: "unavailable", decision_id: manifest.decision_id, reason: reason instanceof Error ? reason.message : "Decision link unavailable."});
        }
      } else {
        setDecisionLinkSnapshot(null);
      }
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
      setExtraIndicators(manifest.indicators.slice(1).map((item, index) => ({
        ...emptyExtraIndicator(index + 2),
        indicator_id: item.indicator_id, indicator_type: item.indicator_type,
        name: item.name, unit: item.unit, measurement_method: item.measurement_method,
        data_source: item.data_source, collection_frequency: item.collection_frequency,
        responsible_party: item.responsible_party,
        target_direction: item.target_direction as ExtraIndicator["target_direction"],
        baseline_status: item.baseline.status, baseline_date: item.baseline.date ?? "",
        baseline_value: item.baseline.value === null ? "" : String(item.baseline.value),
        baseline_source: item.baseline.source_reference ?? "",
        target_date: item.target.date, target_value: String(item.target.value),
        target_rationale: item.target.rationale, observations: item.observations,
      })));
      setAssessment(record.assessment); setCurrentVersion(record.version); setCurrentHash(record.record_hash);
      setAuditHistory(audit.events); setAuditVerified(audit.verified); setHistory([]);
      if (!audit.verified) setStorageError("Warning: the stored audit hash chain did not verify.");
    } catch (reason) {
      if (requestId === loadPlanRequestId.current && !controller.signal.aborted) {
        setError(reason instanceof Error ? reason.message : "Unable to load monitoring plan.");
      }
    }
  }

  const analytics = useMemo(() => {
    const indicators = records.flatMap(record => record.assessment.indicators.map(indicator => ({
      ...indicator, plan_id: record.plan_id, site_id: record.assessment.site_id,
      intervention_id: record.assessment.intervention_id, version: record.version,
    })));
    const observations = indicators.flatMap(indicator => indicator.observations.map(row => ({
      ...row, plan_id: indicator.plan_id, indicator_id: indicator.indicator_id,
      indicator_name: indicator.name, unit: indicator.unit,
    })));
    const verified = observations.filter(row => row.verification_status === "verified").length;
    const sites = new Set(indicators.map(row => `${row.intervention_id}::${row.site_id}`)).size;
    const missingBaselines = indicators.filter(row => row.baseline.value === null).length;
    const withoutObservations = indicators.filter(row => row.observations.length === 0).length;
    const keys = indicators.map(row => `${row.plan_id}::${row.indicator_id}`);
    const selectedKey = keys.includes(selectedTrend) ? selectedTrend : keys[0] ?? "";
    const selected = indicators.find(row => `${row.plan_id}::${row.indicator_id}` === selectedKey) ?? null;
    const series = selected ? [
      ...(selected.baseline.value === null ? [] : [{date: selected.baseline.date ?? "Baseline", value: selected.baseline.value, label: "Baseline"}]),
      ...selected.observations.map(row => ({date: row.date, value: row.value, label: row.verification_status})),
    ].sort((left, right) => left.date === "Baseline" ? -1 : right.date === "Baseline" ? 1 : left.date.localeCompare(right.date)) : [];
    const values = [...series.map(row => row.value), ...(selected ? [selected.target.value] : [])];
    const min = values.length ? Math.min(...values) : 0;
    const max = values.length ? Math.max(...values) : 1;
    const pad = max === min ? Math.max(Math.abs(max) * 0.1, 1) : (max - min) * 0.12;
    const low = min - pad, high = max + pad;
    const points = series.map((row, index) => ({
      ...row, x: series.length < 2 ? 50 : 50 + index * 500 / (series.length - 1),
      y: 180 - ((row.value - low) / (high - low)) * 145,
    }));
    const targetY = selected ? 180 - ((selected.target.value - low) / (high - low)) * 145 : 0;
    return {
      indicators, observations, verified, sites, missingBaselines, withoutObservations,
      selectedKey, selected, points, targetY,
      verificationRate: observations.length ? verified / observations.length * 100 : null,
    };
  }, [records, selectedTrend]);
  function exportMonitoringCsv() {
    const columns = [
      "plan_id", "record_version", "record_hash", "decision_id", "decision_record_version", "decision_record_hash", "intervention_id", "site_id",
      "geography", "feasibility_assessment_id", "feasibility_reference_status", "boundary_version",
      "evidence_references", "evidence_reference_snapshot", "indicator_id", "indicator_name", "indicator_type",
      "unit", "baseline_status", "baseline_date", "baseline_value", "baseline_source",
      "target_date", "target_value", "target_rationale", "observation_date",
      "observation_value", "verification_status", "source_reference",
      "verification_method", "verified_by", "reviewed_by", "reviewed_at",
      "review_notes",
    ];
    const rows: Array<Array<string | number>> = [columns];
    for (const record of records) {
      const manifest = record.manifest;
      for (const indicator of record.assessment.indicators) {
        const sourceIndicator = Array.isArray(manifest.indicators)
          ? (manifest.indicators as Array<Record<string, unknown>>).find(item => item.indicator_id === indicator.indicator_id)
          : undefined;
        const sourceBaseline = sourceIndicator?.baseline && typeof sourceIndicator.baseline === "object"
          ? sourceIndicator.baseline as Record<string, unknown>
          : {};
        const observations = indicator.observations.length ? indicator.observations : [null];
        for (const observation of observations) {
          rows.push([
            record.plan_id, record.version, record.record_hash,
            String(manifest.decision_id ?? ""), String(manifest.decision_record_version ?? ""), String(manifest.decision_record_hash ?? ""),
            record.assessment.intervention_id, record.assessment.site_id,
            typeof manifest.geography === "object"
              ? JSON.stringify(manifest.geography)
              : String(manifest.geography ?? ""),
            String(manifest.feasibility_assessment_id ?? ""), "operator_supplied_unverified", String(manifest.boundary_version ?? ""),
            Array.isArray(manifest.evidence_references) ? manifest.evidence_references.join(" | ") : "",
            JSON.stringify(manifest.evidence_reference_snapshot ?? []),
            indicator.indicator_id, indicator.name, indicator.indicator_type, indicator.unit,
            indicator.baseline.status, indicator.baseline.date ?? "",
            indicator.baseline.value ?? "", String(sourceBaseline.source_reference ?? ""),
            indicator.target.date, indicator.target.value, indicator.target.rationale,
            observation?.date ?? "", observation?.value ?? "",
            observation?.verification_status ?? "", observation?.source_reference ?? "",
            observation?.verification_method ?? "", observation?.verified_by ?? "",
            observation?.reviewed_by ?? "", observation?.reviewed_at ?? "",
            observation?.review_notes ?? "",
          ]);
        }
      }
    }
    const csv = rows.map(row => row.map(value => {
      const raw = typeof value === "string" && /^[\s]*[=+\-@]/.test(value) ? `'${value}` : String(value ?? "");
      return `"${raw.replaceAll('"', '""')}"`;
    }).join(",")).join("\r\n");
    const url = URL.createObjectURL(new Blob(["\uFEFF", csv], {type: "text/csv;charset=utf-8"}));
    const anchor = document.createElement("a");
    anchor.href = url; anchor.download = "urban-heat-monitoring-report.csv";
    document.body.appendChild(anchor); anchor.click(); anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function exportMonitoringJson() {
    const report = {
      export_type: "urban_heat_monitoring_snapshot",
      exported_at: new Date().toISOString(),
      scope: "All currently loaded saved monitoring plans, all loaded alert records and reviews, plus the selected plan audit history when available.",
      plan_count: records.length,
      plans: records,
      linked_decision_snapshot: decisionLinkSnapshot,
      feasibility_assessment_reference: {
        assessment_id: feasibilityId.trim(),
        resolution_status: "operator_supplied_unverified",
        limitation: "The feasibility assessment endpoint calculates a result but does not provide a persistent assessment lookup or versioned audit record.",
      },
      selected_plan_audit: {
        plan_id: planId,
        current_version: currentVersion,
        current_record_hash: currentHash || null,
        events: auditHistory,
        api_hash_chain_verified: auditVerified,
      },
      alerts: monitoringAlerts,
      alert_reviews: alertReviews,
      interpretation_limits: [
        "Saved plans and observations are operator-supplied records, not proof of implementation or intervention effectiveness.",
        "Verified observations record reviewer declarations and do not independently authenticate source material.",
        "Hash-chain verification establishes record integrity, not author identity or factual accuracy.",
        "The selected plan audit events are included only when loaded in the current workspace.",
        "No causal impact, target attainment or health benefit is inferred by this export.",
      ],
    };
    const blob = new Blob([JSON.stringify(report, null, 2)], {type: "application/json;charset=utf-8"});
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url; anchor.download = "urban-heat-monitoring-snapshot.json";
    document.body.appendChild(anchor); anchor.click(); anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  async function refreshAfterObservationReview() {
    const recordsResponse = await authenticatedFetch(`${API_BASE}/api/v1/monitoring-plans`);
    if (recordsResponse.ok) {
      setRecords(validateMonitoringRecords(await recordsResponse.json() as unknown));
    }
    if (currentVersion === null) return;
    const [recordResponse, historyResponse] = await Promise.all([
      authenticatedFetch(`${API_BASE}/api/v1/monitoring-plans/${encodeURIComponent(planId)}`),
      authenticatedFetch(`${API_BASE}/api/v1/monitoring-plans/${encodeURIComponent(planId)}/history`),
    ]);
    if (!recordResponse.ok || !historyResponse.ok) return;
    const record = validateMonitoringRecord(await recordResponse.json() as unknown);
    const audit = validateMonitoringHistory(await historyResponse.json() as unknown, record.plan_id, record.version, record.record_hash);
    setAssessment(record.assessment);
    setCurrentVersion(record.version);
    setCurrentHash(record.record_hash);
    setAuditHistory(audit.events);
    setAuditVerified(audit.verified);
    if (!audit.verified) setStorageError("Warning: the stored audit hash chain did not verify.");
  }

  const progressLabel = useMemo(() => {
    if (!observations.length) return "No observations recorded";
    const verified = observations.filter(row => row.verification_status === "verified").length;
    return `${observations.length} observations · ${verified} verified`;
  }, [observations]);


  async function compileAssessment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (compileInFlight.current) return;
    compileInFlight.current = true;
    setError("");
    setStorageError("");
    setAssessment(null);
    setBusy(true);
    const baseline = baselineStatus === "measured"
      ? { status: baselineStatus, date: baselineDate, value: Number(baselineValue), source_reference: baselineSource.trim() }
      : { status: baselineStatus, date: null, value: null, source_reference: null };
    const indicators = [{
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
    }, ...extraIndicators.map(item => ({
      indicator_id: item.indicator_id.trim(),
      indicator_type: item.indicator_type,
      name: item.name.trim(),
      unit: item.unit.trim(),
      measurement_method: item.measurement_method.trim(),
      data_source: item.data_source.trim(),
      collection_frequency: item.collection_frequency.trim(),
      responsible_party: item.responsible_party.trim(),
      target_direction: item.target_direction,
      baseline: item.baseline_status === "measured"
        ? { status: item.baseline_status, date: item.baseline_date, value: Number(item.baseline_value), source_reference: item.baseline_source.trim() }
        : { status: item.baseline_status, date: null, value: null, source_reference: null },
      target: { date: item.target_date, value: Number(item.target_value), rationale: item.target_rationale.trim() },
      observations: item.observations,
    }))];
    const evidenceReferences = evidenceRefs.split("\n").map(value => value.trim()).filter(Boolean);
    const manifest: Record<string, unknown> = {
      schema_version: "1.0",
      plan_id: planId.trim(),
      intervention_id: interventionId.trim(),
      site_id: siteId.trim(),
      decision_id: decisionId.trim() || null,
      feasibility_assessment_id: feasibilityId.trim(),
      geography: geography.trim(),
      boundary_version: boundaryVersion.trim(),
      evidence_references: evidenceReferences,
      indicators,
    };
    try {
      setDecisionLinkSnapshot(null);
      if (new Set(evidenceReferences).size !== evidenceReferences.length) throw new Error("Evidence references must be unique. Remove duplicate IDs or source references.");
      const decisionLink = decisionId.trim()
        ? await resolveDecisionLink(decisionId.trim(), boundaryVersion.trim(), evidenceReferences)
        : null;
      setDecisionLinkSnapshot(decisionLink);
      if (decisionLink) {
        manifest.decision_record_version = decisionLink.decision_version;
        manifest.decision_record_hash = decisionLink.decision_record_hash;
        manifest.evidence_reference_snapshot = decisionLink.evidence_reference_snapshot ?? [];
      }
      const response = await authenticatedFetch(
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
      const saved = validateMonitoringRecord(payload);
      setAssessment(saved.assessment);
      setCurrentVersion(saved.version); setCurrentHash(saved.record_hash);
      setRecords(items => [saved, ...items.filter(item => item.plan_id !== saved.plan_id)]);
      const [alertsResponse, reviewsResponse] = await Promise.all([
        authenticatedFetch(`${API_BASE}/api/v1/monitoring-alerts`),
        authenticatedFetch(`${API_BASE}/api/v1/monitoring-alert-reviews`),
      ]);
      if (alertsResponse.ok) setMonitoringAlerts((await alertsResponse.json() as {alerts: MonitoringAlert[]}).alerts);
      if (reviewsResponse.ok) setAlertReviews(await reviewsResponse.json() as AlertReview[]);

      const historyResponse = await authenticatedFetch(`${API_BASE}/api/v1/monitoring-plans/${encodeURIComponent(saved.plan_id)}/history`);
      if (historyResponse.ok) {
        const audit = validateMonitoringHistory(await historyResponse.json() as unknown, saved.plan_id, saved.version, saved.record_hash);
        setAuditHistory(audit.events);
        if (!audit.verified) setStorageError("Warning: the stored audit hash chain did not verify.");
      }
      setHistory(items => [{ id: Date.now(), savedAt: new Date().toLocaleString(), assessment: saved.assessment }, ...items]);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Monitoring service unavailable.");
    } finally {
      compileInFlight.current = false;
      setBusy(false);
    }
  }

  return <section className="panel monitoring-workbench" aria-busy={busy || alertRegisterLoading || Boolean(reviewBusy)}>
    <div className="quality-heading">
      <div><span className="quality-eyebrow">IMPLEMENTATION ACCOUNTABILITY</span><h2>Intervention monitoring</h2><p>Define indicators, record baselines and targets, then track dated observations for a specific site.</p></div>
      <div className="quality-heading-icon"><Activity size={19}/></div>
    </div>
    {storageError && <div className="quality-error" role="status"><AlertCircle size={16}/>{storageError}</div>}
    <section className="monitoring-alerts" aria-label="Monitoring alerts and review workflow">
      <div className="monitoring-section-title"><div><h3>Monitoring alerts</h3><p>Alerts raised from saved monitoring records.</p></div><span className="monitoring-count">{alertRegisterError ? "Unavailable" : `${monitoringAlerts.length} active`}</span></div>
      {alertRegisterError && <div className="quality-error" role="alert"><span>{alertRegisterError}</span><button type="button" onClick={() => void loadAlertRegister()} disabled={alertRegisterLoading}>{alertRegisterLoading ? "Refreshing…" : "Retry alert register"}</button></div>}
      {alertRegisterLoading && monitoringAlerts.length === 0 ? <p className="monitoring-empty" role="status" aria-live="polite">Loading monitoring alerts…</p> : alertRegisterError ? null : monitoringAlerts.length ? <div className="monitoring-alert-list">{monitoringAlerts.map(alert => {
        const review = alertReviews.find(item => item.alert_id === alert.alert_id);
        const draft = alertDrafts[alert.alert_id] ?? {disposition:"reviewed" as const, reviewer:"", notes:""};
        return <article className="monitoring-alert-card" key={alert.alert_id}>
          <div className="monitoring-alert-heading"><span className={alert.severity === "follow_up" ? "monitoring-alert-severity follow-up" : "monitoring-alert-severity"}>{alert.severity.replace("_"," ")}</span><strong>{alert.alert_type.replaceAll("_"," ")}</strong><small>{alert.plan_id} · {alert.site_id} · {alert.indicator_id}</small></div>
          <p>{alert.message}</p><p className="monitoring-alert-action"><strong>Suggested follow-up:</strong> {alert.recommended_action}</p>
          {review && <div className="monitoring-alert-review-status">Latest disposition: <strong>{review.disposition.replaceAll("_"," ")}</strong> by {review.reviewer} · {review.reviewed_at}<p>{review.notes}</p></div>}
          <div className="monitoring-alert-review-form">
            <label>Disposition<select disabled={Boolean(reviewBusy)} value={draft.disposition} onChange={event => setAlertDrafts(items => ({...items,[alert.alert_id]:{...draft,disposition:event.target.value as AlertDraft["disposition"]}}))}><option value="reviewed">Reviewed</option><option value="action_required">Action required</option><option value="not_applicable">Not applicable</option></select></label>
            <label>Reviewer<input disabled={Boolean(reviewBusy)} value={draft.reviewer} onChange={event => setAlertDrafts(items => ({...items,[alert.alert_id]:{...draft,reviewer:event.target.value}}))} placeholder="Reviewer name"/></label>
            <label className="alert-review-notes">Review note<input disabled={Boolean(reviewBusy)} value={draft.notes} onChange={event => setAlertDrafts(items => ({...items,[alert.alert_id]:{...draft,notes:event.target.value}}))} placeholder="Record evidence checked and next step"/></label>
            <button type="button" className="button button--secondary" disabled={Boolean(reviewBusy)} onClick={() => void submitAlertReview(alert)}>{reviewBusy === alert.alert_id ? "Saving…" : "Save review"}</button>
          </div>
        </article>;
      })}</div> : <p className="monitoring-empty">No active monitoring alerts. Unsupported collection schedules are not assigned inferred due dates.</p>}
    </section>
    <MonitoringImportWorkbench onImported={async planIdToRefresh => {
      await loadSavedPlan(planIdToRefresh);
      const [recordsResponse, alertsResponse, reviewsResponse] = await Promise.all([
        authenticatedFetch(`${API_BASE}/api/v1/monitoring-plans`),
        authenticatedFetch(`${API_BASE}/api/v1/monitoring-alerts`),
        authenticatedFetch(`${API_BASE}/api/v1/monitoring-alert-reviews`),
      ]);
      if (recordsResponse.ok) setRecords(await recordsResponse.json() as MonitoringRecord[]);
      if (alertsResponse.ok) setMonitoringAlerts((await alertsResponse.json() as {alerts: MonitoringAlert[]}).alerts);
      if (reviewsResponse.ok) setAlertReviews(await reviewsResponse.json() as AlertReview[]);
    }} />
    <section className="monitoring-analytics" aria-label="Monitoring analytics">
      <div className="monitoring-section-title"><div><h3>Monitoring analytics</h3><p>Summaries of saved plans, baselines and observations.</p></div><button type="button" className="button button--secondary" disabled={!records.length} onClick={exportMonitoringCsv}>Export CSV report</button><button type="button" className="button button--secondary" disabled={!records.length} onClick={exportMonitoringJson}>Export JSON snapshot</button></div>
      <div className="monitoring-kpi-grid">
        <article><span>Saved plans</span><strong>{records.length}</strong></article>
        <article><span>Implementation sites</span><strong>{analytics.sites}</strong></article>
        <article><span>Indicators</span><strong>{analytics.indicators.length}</strong></article>
        <article><span>Observations</span><strong>{analytics.observations.length}</strong></article>
        <article><span>Verified observations</span><strong>{analytics.verified}</strong></article>
      </div>
      <div className="monitoring-analytics-grid">
        <article className="monitoring-analytics-card">
          <div className="monitoring-section-title"><div><h4>Observation timeline</h4><p>Select an indicator to view recorded values in the original unit.</p></div></div>
          <label className="monitoring-trend-select">Indicator<select value={analytics.selectedKey} onChange={event => setSelectedTrend(event.target.value)} disabled={!analytics.indicators.length}>{analytics.indicators.map(item => <option key={`${item.plan_id}::${item.indicator_id}`} value={`${item.plan_id}::${item.indicator_id}`}>{item.name} · {item.plan_id}</option>)}</select></label>
          {analytics.selected ? <>
            <div className="monitoring-chart-meta"><strong>{analytics.selected.name}</strong><span>{analytics.selected.unit} · {analytics.selected.observations.length} observations</span></div>
            {analytics.points.length ? <svg className="monitoring-trend-chart" viewBox="0 0 600 220" role="img" aria-label={`Recorded values for ${analytics.selected.name}; target shown as a reference line`}>
              {[35,80,125,180].map(y => <line key={y} x1="42" y1={y} x2="565" y2={y} className="monitoring-chart-grid"/> )}
              <line x1="42" y1={analytics.targetY} x2="565" y2={analytics.targetY} className="monitoring-chart-target"/>
              <text x="565" y={Math.max(12,analytics.targetY-6)} textAnchor="end" className="monitoring-chart-label">Target {analytics.selected.target.value}</text>
              {analytics.points.length > 1 && <polyline points={analytics.points.map(point => `${point.x+20},${point.y}`).join(" ")} className="monitoring-chart-line"/>}
              {analytics.points.map((point,index) => <g key={`${point.date}-${index}`}><circle cx={point.x+20} cy={point.y} r="4.5" className={point.label === "verified" ? "monitoring-chart-dot-verified" : "monitoring-chart-dot"}/><text x={point.x+20} y="202" textAnchor="middle" className="monitoring-chart-label">{point.date.length > 10 ? point.date.slice(0,10) : point.date}</text></g>)}
            </svg> : <p className="monitoring-empty">No baseline or observations recorded for this indicator.</p>}
            <div className="monitoring-chart-legend"><span><i/> Recorded values</span><span><i className="target"/> Declared target, not achieved result</span></div>
          </> : <p className="monitoring-empty">Save a plan to populate the timeline.</p>}
        </article>
        <article className="monitoring-analytics-card">
          <h4>Data completeness and verification</h4>
          <div className="monitoring-quality-stat"><span>Observations verified</span><strong>{analytics.verificationRate === null ? "Not available" : `${analytics.verificationRate.toFixed(1)}%`}</strong></div>
          <div className="monitoring-quality-track"><span style={{width:`${analytics.verificationRate ?? 0}%`}}/></div>
          <div className="monitoring-quality-stat"><span>Indicators without measured baselines</span><strong>{analytics.missingBaselines}</strong></div>
          <div className="monitoring-quality-stat"><span>Indicators without observations</span><strong>{analytics.withoutObservations}</strong></div>
          <p className="monitoring-analytics-note">Unavailable baselines and absent observations are reported as missing, not zero. Verification percentages describe recorded status labels, not independent evidence audits.</p>
        </article>
      </div>
      <div className="monitoring-table-wrap"><h4>Indicator register</h4><table className="monitoring-analytics-table"><thead><tr><th>Plan / site</th><th>Indicator</th><th>Type</th><th>Baseline</th><th>Target</th><th>Observations</th><th>Verified</th></tr></thead><tbody>
        {analytics.indicators.map(item => <tr key={`${item.plan_id}::${item.indicator_id}`}><td>{item.plan_id}<small>{item.site_id}</small></td><td>{item.name}<small>{item.indicator_id} · {item.unit}</small></td><td>{item.indicator_type}</td><td>{item.baseline.value === null ? "Unavailable" : item.baseline.value.toLocaleString()}</td><td>{item.target.value.toLocaleString()}<small>{item.target.date}</small></td><td>{item.observation_count}</td><td>{item.verified_observation_count}</td></tr>)}
      </tbody></table>{!analytics.indicators.length && <p className="monitoring-empty">No monitoring records have been saved.</p>}</div>
    </section>
    <div className="monitoring-history"><div className="monitoring-section-title"><div><h3>Saved monitoring plans</h3><p>Select a record to retrieve its latest version and audit history.</p></div><div className="monitoring-header-actions"><span className="monitoring-count">{records.length} saved</span><button type="button" className="button button--secondary" disabled={busy} onClick={startNewPlan}>New plan</button></div></div>{records.length ? records.map(record => <article key={record.plan_id}><div><strong>{record.plan_id}</strong><span>{record.assessment.site_id} · Version {record.version} · {record.assessment.status.replaceAll("_", " ")}</span></div><div className="monitoring-record-actions"><button type="button" className="button button--secondary" onClick={async () => { try { const response = await authenticatedFetch(`${API_BASE}/api/v1/monitoring-plans/${encodeURIComponent(record.plan_id)}/report.pdf`); if (!response.ok) throw new Error(`PDF report download failed (HTTP ${response.status}).`); const objectUrl = URL.createObjectURL(await response.blob()); const link = document.createElement("a"); link.href = objectUrl; link.download = `monitoring-${record.plan_id}-report.pdf`; document.body.append(link); link.click(); link.remove(); window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000); } catch (downloadError) { setError(downloadError instanceof Error ? downloadError.message : "PDF report download failed."); } }}>Download PDF report</button><button type="button" className="button button--secondary" disabled={busy} onClick={() => void loadSavedPlan(record.plan_id)}>Load record</button></div></article>) : <p className="monitoring-empty">No saved monitoring plans yet.</p>}</div>
    <form className="quality-form" onSubmit={compileAssessment}>
      <fieldset className="monitoring-form-fieldset" disabled={busy}>
      <div className="quality-form-section"><h3>Intervention and site</h3><div className="quality-fields">
        <label>Monitoring plan ID<input required disabled={currentVersion !== null} value={planId} onChange={event => setPlanId(event.target.value)}/></label>
        <label>Intervention ID<input required value={interventionId} onChange={event => setInterventionId(event.target.value)} placeholder="Link to intervention option"/></label>
        <label>Site ID<input required value={siteId} onChange={event => setSiteId(event.target.value)} placeholder="Unique implementation site"/></label>
        <label>Feasibility assessment ID <input required value={feasibilityId} onChange={event => setFeasibilityId(event.target.value)}/></label>
        <label>Decision ID <span className="field-optional">Optional</span><input value={decisionId} onChange={event => { setDecisionId(event.target.value); setDecisionLinkSnapshot(null); }}/></label>
        <label>Geography<input required value={geography} onChange={event => setGeography(event.target.value)}/></label>
        <label>Boundary version<input required value={boundaryVersion} onChange={event => { setBoundaryVersion(event.target.value); setDecisionLinkSnapshot(null); }} placeholder="Exact boundary release/version"/></label>
        <label className="quality-field-wide">Evidence references <span className="field-optional">One reference per line</span><textarea rows={2} value={evidenceRefs} onChange={event => { setEvidenceRefs(event.target.value); setDecisionLinkSnapshot(null); }} placeholder="Evidence register IDs or source references"/></label>
      </div></div>
      {decisionLinkSnapshot && <div className="quality-caveat" role="status"><ShieldAlert size={16}/><span>{decisionLinkSnapshot.status === "resolved"
        ? <><strong>Decision cross-reference resolved</strong> · {decisionLinkSnapshot.decision_id} current v{decisionLinkSnapshot.decision_version}; monitoring pin v{decisionLinkSnapshot.pinned_decision_version}{decisionLinkSnapshot.current_matches_pinned === false ? " (decision changed since save)" : " (matches current version)"} · {decisionLinkSnapshot.decision_title}. {decisionLinkSnapshot.matched_evidence_references?.length ?? 0} evidence refs match both registers; {decisionLinkSnapshot.unmatched_evidence_references?.length ?? 0} are absent from the decision record; {decisionLinkSnapshot.version_mismatches?.length ?? 0} have version conflicts; {decisionLinkSnapshot.missing_from_evidence_register?.length ?? 0} are absent from the evidence register; {decisionLinkSnapshot.missing_decision_backlinks?.length ?? 0} lack a reciprocal decision link. {decisionLinkSnapshot.matched_evidence_references?.filter(item => item.review_status !== "appraised").length ?? 0} matched sources are not appraised.</>
        : `Decision link unavailable: ${decisionLinkSnapshot.reason ?? "No verification details."}`}</span></div>}
      <div className="quality-form-section"><h3>Primary indicator</h3><div className="quality-fields">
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
      <div className="quality-form-section">
        <div className="monitoring-section-title"><div><h3>Additional indicators</h3><p>Each indicator has its own definition, baseline, target and observation log.</p></div><button type="button" className="button button--secondary" disabled={extraIndicators.length >= 49} onClick={() => setExtraIndicators(items => [...items, emptyExtraIndicator(items.length + 2)])}><Plus size={15}/> Add indicator</button></div>
        {extraIndicators.map((item, index) => <div className="monitoring-extra-indicator" key={item.indicator_id + "-" + index}>
          <div className="monitoring-section-title"><div><strong>Indicator {index + 2}</strong><span>{item.indicator_id || "New indicator"}</span></div><button type="button" className="button button--secondary" onClick={() => setExtraIndicators(items => items.filter((_, row) => row !== index))}>Remove</button></div>
          <div className="quality-fields">
            <label>Indicator ID<input required value={item.indicator_id} onChange={event => setExtraIndicators(rows => rows.map((row, i) => i === index ? {...row, indicator_id: event.target.value} : row))}/></label>
            <label>Type<select value={item.indicator_type} onChange={event => setExtraIndicators(rows => rows.map((row, i) => i === index ? {...row, indicator_type: event.target.value as "output" | "outcome"} : row))}><option value="output">Output</option><option value="outcome">Outcome</option></select></label>
            <label>Name<input required value={item.name} onChange={event => setExtraIndicators(rows => rows.map((row, i) => i === index ? {...row, name: event.target.value} : row))}/></label>
            <label>Unit<input required value={item.unit} onChange={event => setExtraIndicators(rows => rows.map((row, i) => i === index ? {...row, unit: event.target.value} : row))}/></label>
            <label>Measurement method<input required value={item.measurement_method} onChange={event => setExtraIndicators(rows => rows.map((row, i) => i === index ? {...row, measurement_method: event.target.value} : row))}/></label>
            <label>Data source<input required value={item.data_source} onChange={event => setExtraIndicators(rows => rows.map((row, i) => i === index ? {...row, data_source: event.target.value} : row))}/></label>
            <label>Frequency<input required value={item.collection_frequency} onChange={event => setExtraIndicators(rows => rows.map((row, i) => i === index ? {...row, collection_frequency: event.target.value} : row))}/></label>
            <label>Responsible party<input required value={item.responsible_party} onChange={event => setExtraIndicators(rows => rows.map((row, i) => i === index ? {...row, responsible_party: event.target.value} : row))}/></label>
            <label>Target direction<select value={item.target_direction} onChange={event => setExtraIndicators(rows => rows.map((row, i) => i === index ? {...row, target_direction: event.target.value as ExtraIndicator["target_direction"]} : row))}><option value="higher">Higher preferred</option><option value="lower">Lower preferred</option><option value="monitor_only">Monitor only</option></select></label>
            <label>Baseline status<select value={item.baseline_status} onChange={event => setExtraIndicators(rows => rows.map((row, i) => i === index ? {...row, baseline_status: event.target.value as ExtraIndicator["baseline_status"]} : row))}><option value="unavailable">Unavailable</option><option value="measured">Measured</option><option value="not_applicable">Not applicable</option></select></label>
            {item.baseline_status === "measured" && <>
              <label>Baseline date<input type="date" required value={item.baseline_date} onChange={event => setExtraIndicators(rows => rows.map((row, i) => i === index ? {...row, baseline_date: event.target.value} : row))}/></label>
              <label>Baseline value<input type="number" step="any" required value={item.baseline_value} onChange={event => setExtraIndicators(rows => rows.map((row, i) => i === index ? {...row, baseline_value: event.target.value} : row))}/></label>
              <label>Baseline source<input required value={item.baseline_source} onChange={event => setExtraIndicators(rows => rows.map((row, i) => i === index ? {...row, baseline_source: event.target.value} : row))}/></label>
            </>}
            <label>Target date<input type="date" required value={item.target_date} onChange={event => setExtraIndicators(rows => rows.map((row, i) => i === index ? {...row, target_date: event.target.value} : row))}/></label>
            <label>Target value<input type="number" step="any" required value={item.target_value} onChange={event => setExtraIndicators(rows => rows.map((row, i) => i === index ? {...row, target_value: event.target.value} : row))}/></label>
            <label className="quality-field-wide">Target rationale<input required value={item.target_rationale} onChange={event => setExtraIndicators(rows => rows.map((row, i) => i === index ? {...row, target_rationale: event.target.value} : row))}/></label>
          </div>
          <div className="quality-fields monitoring-extra-observation">
            <label>Observation date<input type="date" value={item.draft_date} onChange={event => setExtraIndicators(rows => rows.map((row, i) => i === index ? {...row, draft_date: event.target.value} : row))}/></label>
            <label>Value<input type="number" step="any" value={item.draft_value} onChange={event => setExtraIndicators(rows => rows.map((row, i) => i === index ? {...row, draft_value: event.target.value} : row))}/></label>
            <label>Source reference<input value={item.draft_source} onChange={event => setExtraIndicators(rows => rows.map((row, i) => i === index ? {...row, draft_source: event.target.value} : row))}/></label>
            <label>Verification method<input value={item.draft_method} onChange={event => setExtraIndicators(rows => rows.map((row, i) => i === index ? {...row, draft_method: event.target.value} : row))}/></label>
            <div className="quality-field-wide monitoring-observation-actions"><button type="button" className="button button--secondary" onClick={() => {
              const value = Number(item.draft_value);
              if (!item.draft_date || !item.draft_value.trim() || !Number.isFinite(value) || !item.draft_source.trim() || !item.draft_method.trim()) {
                setError(`Complete the observation fields for ${item.indicator_id} before adding it.`); return;
              }
              if (item.observations.some(row => row.date === item.draft_date)) {
                setError(`Indicator ${item.indicator_id} already has an observation on this date.`); return;
              }
              const observation: Observation = {date: item.draft_date, value, source_reference: item.draft_source.trim(), verification_method: item.draft_method.trim(), verification_status: "recorded_unverified", verified_by: null, notes: null};
              setExtraIndicators(rows => rows.map((row, i) => i === index ? {...row, observations: [...row.observations, observation].sort((a,b) => a.date.localeCompare(b.date)), draft_value: "", draft_source: "", draft_method: ""} : row));
              setError("");
            }}><Plus size={14}/> Add observation for {item.indicator_id}</button><span>{item.observations.length} observations</span></div>
          </div>
          {item.observations.map(row => <div className="monitoring-observation" key={row.date}><div><strong>{row.date}</strong><span>{row.source_reference}</span></div><b>{row.value.toLocaleString()} {item.unit}</b><em>{row.verification_status.replace("_", " ")}</em><button type="button" disabled={currentVersion !== null} title={currentVersion !== null ? "Saved observations are immutable; use the review workspace to correct a record." : "Remove unsaved observation"} onClick={() => setExtraIndicators(rows => rows.map((entry, i) => i === index ? {...entry, observations: entry.observations.filter(observation => observation.date !== row.date)} : entry))} aria-label={`Remove ${item.indicator_id} observation from ${row.date}`}><Trash2 size={14}/></button></div>)}
        </div>)}
      </div>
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
        const newObservation: Observation = {
          date: observationDate, value, verification_status: "recorded_unverified",
          source_reference: observationSource.trim(), verification_method: verificationMethod.trim(),
          verified_by: null,
          notes: observationNotes.trim() || null,
        };
        setObservations(rows => [...rows, newObservation].sort((a, b) => a.date.localeCompare(b.date)));
        setObservationValue(""); setObservationSource(""); setVerificationMethod(""); setObservationNotes("");
      }}><Plus size={15}/> Add observation</button><span>Observations stay in this unsaved plan until you submit the assessment.</span></div>
      {observations.length > 0 && <div className="monitoring-observation-list">{observations.map(row => <div className="monitoring-observation" key={row.date}><div><strong>{row.date}</strong><span>{row.source_reference} · {row.verification_method}</span></div><b>{row.value.toLocaleString()} {unit}</b><em className={row.verification_status === "verified" ? "monitoring-verified" : ""}>{row.verification_status.replace("_", " ")}</em><button type="button" disabled={currentVersion !== null} title={currentVersion !== null ? "Saved observations are immutable; use the review workspace to correct a record." : "Remove unsaved observation"} aria-label={`Remove observation from ${row.date}`} onClick={() => setObservations(items => items.filter(item => item.date !== row.date))}><Trash2 size={14}/></button></div>)}</div>}
      <div className="quality-submit-row"><span>{currentVersion === null ? "Save a new plan as version 1." : `Saving appends version ${currentVersion + 1}. Current hash: ${currentHash.slice(0, 12)}…`}</span><button type="submit" disabled={busy}>{busy ? "Saving…" : currentVersion === null ? "Save monitoring plan" : "Save new version"}</button></div>
      </fieldset>
    </form>
    {error && <div className="quality-error" role="alert"><AlertCircle size={16}/>{error}</div>}
    {assessment && <div className="quality-report" role="region" aria-label="Monitoring assessment results" aria-live="polite">
      <div className="quality-report-title"><div><span className="quality-eyebrow">MONITORING ASSESSMENT</span><h3>{assessment.plan_id}</h3><p>{assessment.summary.indicator_count} indicators · {assessment.summary.output_indicator_count} outputs · {assessment.summary.outcome_indicator_count} outcomes · {assessment.summary.indicators_with_observations} with observations</p></div><span className="quality-gate">{assessment.status.replaceAll("_", " ")}</span></div>
      {assessment.indicators.map(item => <div className="monitoring-result" key={item.indicator_id}><div><strong>{item.name}</strong><span>{item.indicator_id} · {item.unit} · {item.progress_status.replaceAll("_", " ")}</span></div><div><small>Baseline</small><b>{item.baseline.value === null ? "Unavailable" : item.baseline.value.toLocaleString()}</b></div><div><small>Target</small><b>{item.target.value.toLocaleString()} by {item.target.date}</b></div><div><small>Latest observation</small><b>{item.latest_observation ? item.latest_observation.value.toLocaleString() : "None"}</b></div><span className="monitoring-not-assessed">Target attainment not assessed</span></div>)}
      <details className="quality-limitations"><summary>Assessment details</summary><ul>{assessment.limitations.map(item => <li key={item}>{item}</li>)}</ul></details>
    </div>}
    {auditHistory.length > 0 && <div className="monitoring-history"><div className="monitoring-section-title"><div><h3>Immutable version history</h3><p>Records are retained in sequence and linked by a verifiable hash chain.</p></div><span className="monitoring-count">{auditHistory.length} versions · {auditVerified === true ? "verified" : auditVerified === false ? "verification failed" : "not verified"}</span></div>{auditHistory.map(item => <article key={item.version}><div><strong>Version {item.version} · {item.action}</strong><span>{item.recorded_at} · {item.assessment.status.replaceAll("_", " ")}</span></div><span>{item.event_hash.slice(0, 12)}…</span></article>)}</div>}
    <ObservationReviewWorkbench onUpdated={refreshAfterObservationReview} />
    {history.length > 0 && <div className="monitoring-history"><div className="monitoring-section-title"><div><h3>Session activity</h3><p>Recent successful saves in this browser session.</p></div><span className="monitoring-count">{history.length}</span></div>{history.map(item => <article key={item.id}><div><strong>{item.assessment.plan_id}</strong><span>{item.savedAt}</span></div><span>{item.assessment.summary.verified_observation_count} verified observations</span></article>)}</div>}
  </section>;
}
