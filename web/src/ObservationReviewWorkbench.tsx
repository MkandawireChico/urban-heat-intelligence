import { authenticatedFetch } from "./auth/authenticatedFetch";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { AlertCircle, CheckCircle2, History, RefreshCw, ShieldCheck, XCircle } from "lucide-react";

type ReviewedAttachmentReference = {
  attachment_id: string; filename: string; media_type: string;
  sha256: string; checksum_verified_at: string;
};
type CorrectionHistoryEntry = {
  previous_value: number; corrected_value: number; corrected_by: string;
  corrected_at: string; reason: string; previous_source_reference: string;
  corrected_source_reference: string; previous_verification_method: string;
  corrected_method: string;
  previous_verification_status: "recorded_unverified" | "verified" | "rejected";
  review_checklist: EvidenceChecklist;
  previous_reviewed_attachments?: ReviewedAttachmentReference[];
};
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
  reviewed_attachments?: ReviewedAttachmentReference[];
  correction_history?: CorrectionHistoryEntry[];
};
type Indicator = { indicator_id: string; name: string; unit: string; observations: Observation[] };
type MonitoringRecord = {
  plan_id: string; version: number;
  manifest: { plan_id: string; site_id: string; geography: string; indicators: Indicator[] };
};
const OBSERVATION_STATUSES = ["recorded_unverified", "verified", "rejected"] as const;
const CHECKLIST_KEYS = [
  "source_material_examined", "site_and_date_match", "indicator_and_unit_match",
  "method_matches_indicator", "transcription_reconciled",
] as const;
function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
function isNonEmptyText(value: unknown): value is string {
  return typeof value === "string" && value.trim().length > 0;
}
function isIsoDate(value: unknown): value is string {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const parsed = new Date(`${value}T00:00:00Z`);
  return Number.isFinite(parsed.getTime()) && parsed.toISOString().slice(0, 10) === value;
}
function isTimezoneDateTime(value: unknown): value is string {
  if (typeof value !== "string" ||
    !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/i.test(value) ||
    !isIsoDate(value.slice(0, 10))) return false;
  return Number.isFinite(Date.parse(value));
}
function validateReviewChecklist(value: unknown, requireAll = false): EvidenceChecklist {
  if (!isRecord(value) || Object.keys(value).length !== CHECKLIST_KEYS.length ||
    CHECKLIST_KEYS.some(key => typeof value[key] !== "boolean") ||
    (requireAll && CHECKLIST_KEYS.some(key => value[key] !== true))) {
    throw new Error("Observation review checklist is incomplete or invalid.");
  }
  return value as unknown as EvidenceChecklist;
}
function validateReviewedAttachments(value: unknown, field: string): ReviewedAttachmentReference[] {
  if (value === undefined || value === null) return [];
  if (!Array.isArray(value) || value.length > 10) {
    throw new Error(`${field} must contain no more than 10 attachment references.`);
  }
  const ids = new Set<string>();
  return value.map((entry, index) => {
    if (!isRecord(entry) || !isNonEmptyText(entry.attachment_id) ||
      !isNonEmptyText(entry.filename) || !isNonEmptyText(entry.media_type) ||
      typeof entry.sha256 !== "string" || !/^[a-f0-9]{64}$/i.test(entry.sha256) ||
      !isTimezoneDateTime(entry.checksum_verified_at) || ids.has(entry.attachment_id)) {
      throw new Error(`${field} entry ${index + 1} has invalid or duplicate metadata.`);
    }
    ids.add(entry.attachment_id);
    return entry as unknown as ReviewedAttachmentReference;
  });
}
function validateCorrectionHistory(value: unknown, field: string): CorrectionHistoryEntry[] {
  if (value === undefined || value === null) return [];
  if (!Array.isArray(value) || value.length > 50) {
    throw new Error(`${field} must be an array of no more than 50 entries.`);
  }
  return value.map((entry, index) => {
    const path = `${field}[${index + 1}]`;
    if (!isRecord(entry) ||
      typeof entry.previous_value !== "number" || !Number.isFinite(entry.previous_value) ||
      typeof entry.corrected_value !== "number" || !Number.isFinite(entry.corrected_value) ||
      !isNonEmptyText(entry.corrected_by) || !isTimezoneDateTime(entry.corrected_at) ||
      !isNonEmptyText(entry.reason) || !isNonEmptyText(entry.previous_source_reference) ||
      !isNonEmptyText(entry.corrected_source_reference) ||
      !isNonEmptyText(entry.previous_verification_method) ||
      !isNonEmptyText(entry.corrected_method) ||
      !OBSERVATION_STATUSES.includes(String(entry.previous_verification_status) as typeof OBSERVATION_STATUSES[number])) {
      throw new Error(`${path} contains invalid correction metadata.`);
    }
    validateReviewChecklist(entry.review_checklist, true);
    validateReviewedAttachments(entry.previous_reviewed_attachments, `${path}.previous_reviewed_attachments`);
    return entry as unknown as CorrectionHistoryEntry;
  });
}
function validateCorrectionChain(
  history: CorrectionHistoryEntry[],
  observation: Record<string, unknown>,
  field: string,
): void {
  if (history.length === 0) return;
  for (let index = 1; index < history.length; index += 1) {
    const previous = history[index - 1];
    const current = history[index];
    if (current.previous_value !== previous.corrected_value ||
      current.previous_source_reference !== previous.corrected_source_reference ||
      current.previous_verification_method !== previous.corrected_method ||
      current.previous_verification_status !== "recorded_unverified" ||
      Date.parse(current.corrected_at) <= Date.parse(previous.corrected_at)) {
      throw new Error(`${field} has a broken or out-of-order correction chain at entry ${index + 1}.`);
    }
  }
  const last = history[history.length - 1];
  if (observation.value !== last.corrected_value ||
    observation.source_reference !== last.corrected_source_reference ||
    observation.verification_method !== last.corrected_method ||
    observation.verification_status !== "recorded_unverified" ||
    !isTimezoneDateTime(observation.reviewed_at) ||
    Date.parse(observation.reviewed_at) < Date.parse(last.corrected_at)) {
    throw new Error(`${field} does not reconcile with the current observation snapshot.`);
  }
}
function validateObservationRecords(value: unknown): MonitoringRecord[] {
  if (!Array.isArray(value)) throw new Error("Monitoring plans response must be a list.");
  const planIds = new Set<string>();
  return value.map((entry, planIndex) => {
    const label = `Monitoring plan ${planIndex + 1}`;
    if (!isRecord(entry) || !isNonEmptyText(entry.plan_id) ||
      !Number.isInteger(entry.version) || (entry.version as number) < 1 ||
      !isRecord(entry.manifest)) {
      throw new Error(`${label} has invalid identity, version or manifest.`);
    }
    const manifest = entry.manifest;
    if (manifest.plan_id !== entry.plan_id || !isNonEmptyText(manifest.site_id) ||
      !isNonEmptyText(manifest.geography) || !Array.isArray(manifest.indicators) ||
      manifest.indicators.length === 0 || planIds.has(entry.plan_id)) {
      throw new Error(`${label} has invalid or duplicate plan metadata.`);
    }
    planIds.add(entry.plan_id);
    const indicatorIds = new Set<string>();
    for (const [indicatorIndex, rawIndicator] of manifest.indicators.entries()) {
      const indicatorLabel = `${label} indicator ${indicatorIndex + 1}`;
      if (!isRecord(rawIndicator) || !isNonEmptyText(rawIndicator.indicator_id) ||
        !isNonEmptyText(rawIndicator.name) || !isNonEmptyText(rawIndicator.unit) ||
        !Array.isArray(rawIndicator.observations) ||
        indicatorIds.has(rawIndicator.indicator_id)) {
        throw new Error(`${indicatorLabel} has invalid or duplicate metadata.`);
      }
      indicatorIds.add(rawIndicator.indicator_id);
      const dates = new Set<string>();
      for (const [observationIndex, rawObservation] of rawIndicator.observations.entries()) {
        const observationLabel = `${indicatorLabel} observation ${observationIndex + 1}`;
        if (!isRecord(rawObservation) || !isIsoDate(rawObservation.date) ||
          typeof rawObservation.value !== "number" || !Number.isFinite(rawObservation.value) ||
          !isNonEmptyText(rawObservation.source_reference) ||
          !isNonEmptyText(rawObservation.verification_method) ||
          !OBSERVATION_STATUSES.includes(String(rawObservation.verification_status) as typeof OBSERVATION_STATUSES[number]) ||
          dates.has(rawObservation.date)) {
          throw new Error(`${observationLabel} has invalid or duplicate core data.`);
        }
        dates.add(rawObservation.date);
        const status = rawObservation.verification_status;
        const verifiedBy = rawObservation.verified_by;
        const reviewedBy = rawObservation.reviewed_by;
        const reviewedAt = rawObservation.reviewed_at;
        const reviewNotes = rawObservation.review_notes;
        const checklist = rawObservation.review_checklist;
        if (verifiedBy !== undefined && verifiedBy !== null && !isNonEmptyText(verifiedBy)) {
          throw new Error(`${observationLabel} has an invalid verifier name.`);
        }
        if (reviewedBy !== undefined && reviewedBy !== null && !isNonEmptyText(reviewedBy)) {
          throw new Error(`${observationLabel} has an invalid reviewer name.`);
        }
        if (reviewedAt !== undefined && reviewedAt !== null && !isTimezoneDateTime(reviewedAt)) {
          throw new Error(`${observationLabel} has an invalid review timestamp.`);
        }
        if (reviewNotes !== undefined && reviewNotes !== null && typeof reviewNotes !== "string") {
          throw new Error(`${observationLabel} has invalid review notes.`);
        }
        if (status === "verified" &&
          (!isNonEmptyText(verifiedBy) || !isNonEmptyText(reviewedBy) ||
            !isTimezoneDateTime(reviewedAt) || !isNonEmptyText(reviewNotes))) {
          throw new Error(`${observationLabel} is verified but lacks reviewer metadata.`);
        }
        if (status === "verified" || (status === "recorded_unverified" && reviewedAt != null)) {
          validateReviewChecklist(checklist, true);
        } else if (checklist !== undefined && checklist !== null) {
          validateReviewChecklist(checklist);
        }
        if (status === "rejected" &&
          (!isNonEmptyText(reviewedBy) || !isTimezoneDateTime(reviewedAt) || !isNonEmptyText(reviewNotes))) {
          throw new Error(`${observationLabel} is rejected but lacks reviewer metadata.`);
        }
        validateReviewedAttachments(rawObservation.reviewed_attachments, `${observationLabel}.reviewed_attachments`);
        const correctionHistory = validateCorrectionHistory(
          rawObservation.correction_history, `${observationLabel}.correction_history`,
        );
        validateCorrectionChain(correctionHistory, rawObservation, observationLabel);
      }
    }
    return entry as unknown as MonitoringRecord;
  });
}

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
type Draft = {
  reviewer: string; notes: string; corrected_value: string;
  corrected_source_reference: string; corrected_method: string;
} & EvidenceChecklist;
const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

type ApiFailure = {message: string; code?: string};

async function readApiFailure(response: Response, fallback: string): Promise<ApiFailure> {
  try {
    const payload = await response.json() as unknown;
    if (typeof payload === "object" && payload !== null && !Array.isArray(payload)) {
      const value = payload as Record<string, unknown>;
      const message = typeof value.detail === "string" ? value.detail : fallback;
      return typeof value.code === "string" ? {message, code: value.code} : {message};
    }
  } catch {
    // Keep the authored fallback when the server returns a non-JSON error.
  }
  return {message: fallback};
}
const emptyDraft = (): Draft => ({
  reviewer: "", notes: "", corrected_value: "", corrected_source_reference: "", corrected_method: "",
  source_material_examined: false, site_and_date_match: false,
  indicator_and_unit_match: false, method_matches_indicator: false,
  transcription_reconciled: false,
});



type EvidenceIntegrityAttachment = {
  attachment_id: string; plan_id: string; indicator_id: string; observation_date: string;
  filename: string; media_type: string; byte_size: number; sha256: string;
  integrity_status: "intact" | "missing_object" | "checksum_mismatch" | "unsupported_type";
  metadata_integrity_status: "intact" | "missing_event" | "invalid_event" | "metadata_mismatch";
  duplicate_checksum: boolean; observation_reference_exists: boolean;
};
type MissingAttachmentReference = {
  plan_id: string; indicator_id: string; observation_date: string;
};
type EvidenceIntegrityReport = {
  status: string;
  generated_at: string;
  scope: {monitoring_plans: number; observations: number; attachments: number};
  attachment_integrity: {
    intact: number; missing_objects: number; checksum_failures: number;
    unsupported_types: number; duplicate_files: number; orphan_attachments: number;
    missing_metadata_events: number; metadata_chain_failures: number;
    metadata_mismatches: number; orphan_events: number;
  };
  observation_coverage: {
    observations_without_attachments: number; observations_with_attachments: number;
    observations_awaiting_measurement_review: number; verified_observations: number;
    rejected_observations: number;
    observations_without_attachments_refs: MissingAttachmentReference[];
  };
  attachments: EvidenceIntegrityAttachment[];
  interpretation_limits: string[];
};


type Attachment = {
  attachment_id: string; filename: string; media_type: string; byte_size: number;
  sha256: string; source_description: string; uploaded_by: string;
  recorded_at: string; evidence_status: string; metadata_integrity_status: string;
};

function validateAttachment(value: unknown, index = 0): Attachment {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error(`Evidence attachment ${index + 1} is invalid.`);
  }
  const item = value as Record<string, unknown>;
  if (
    typeof item.attachment_id !== "string" || !item.attachment_id.trim() ||
    typeof item.filename !== "string" || !item.filename.trim() ||
    typeof item.media_type !== "string" ||
    !Number.isInteger(item.byte_size) || (item.byte_size as number) < 0 ||
    typeof item.sha256 !== "string" || !/^[a-f0-9]{64}$/i.test(item.sha256) ||
    typeof item.source_description !== "string" ||
    typeof item.uploaded_by !== "string" ||
    typeof item.recorded_at !== "string" || !Number.isFinite(Date.parse(item.recorded_at)) ||
    typeof item.evidence_status !== "string" ||
    typeof item.metadata_integrity_status !== "string"
  ) throw new Error(`Evidence attachment ${index + 1} has invalid metadata or checksum.`);
  return item as unknown as Attachment;
}

function validateAttachmentReceipt(value: unknown): void {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error("Attachment upload returned an invalid receipt.");
  }
  const receipt = value as Record<string, unknown>;
  if (
    typeof receipt.attachment_id !== "string" || !receipt.attachment_id.trim() ||
    typeof receipt.plan_id !== "string" ||
    typeof receipt.indicator_id !== "string" ||
    typeof receipt.observation_date !== "string" ||
    typeof receipt.filename !== "string" ||
    typeof receipt.media_type !== "string" ||
    !Number.isInteger(receipt.byte_size) || (receipt.byte_size as number) < 1 ||
    typeof receipt.sha256 !== "string" || !/^[a-f0-9]{64}$/i.test(receipt.sha256) ||
    typeof receipt.source_description !== "string" ||
    typeof receipt.uploaded_by !== "string" ||
    receipt.evidence_status !== "attached_not_independently_verified"
  ) throw new Error("Attachment upload receipt failed metadata or checksum validation.");
}

function validateAttachmentList(value: unknown): Attachment[] {
  if (!Array.isArray(value)) throw new Error("Attachment register must be an array.");
  const items = value.map((item, index) => validateAttachment(item, index));
  if (new Set(items.map(item => item.attachment_id)).size !== items.length) {
    throw new Error("Attachment register contains duplicate attachment IDs.");
  }
  return items;
}

function validateIntegrityReport(value: unknown): EvidenceIntegrityReport {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error("Evidence integrity service returned an invalid report.");
  }
  const report = value as Record<string, unknown>;
  const isCount = (value: unknown) => Number.isInteger(value) && (value as number) >= 0;
  const scope = report.scope as Record<string, unknown> | null;
  const attachment = report.attachment_integrity as Record<string, unknown> | null;
  const coverage = report.observation_coverage as Record<string, unknown> | null;
  if (
    report.report_type !== "monitoring_evidence_integrity" ||
    report.status !== "review_required" ||
    !isTimezoneDateTime(report.generated_at) ||
    !scope || !attachment || !coverage ||
    !isCount(scope.monitoring_plans) || !isCount(scope.observations) || !isCount(scope.attachments) ||
    !Array.isArray(report.attachments) || report.attachments.length !== scope.attachments ||
    !Array.isArray(coverage.observations_without_attachments_refs)
  ) throw new Error("Evidence integrity report metadata or scope totals are invalid.");
  const attachmentCounts = [
    "intact", "missing_objects", "checksum_failures", "unsupported_types",
    "duplicate_files", "orphan_attachments", "missing_metadata_events",
    "metadata_chain_failures", "metadata_mismatches", "orphan_events",
  ] as const;
  if (attachmentCounts.some(key => !isCount(attachment[key]))) {
    throw new Error("Evidence integrity report contains invalid attachment counts.");
  }
  const observationCounts = [
    "observations_without_attachments", "observations_with_attachments",
    "observations_awaiting_measurement_review", "verified_observations",
    "rejected_observations",
  ] as const;
  if (observationCounts.some(key => !isCount(coverage[key]))) {
    throw new Error("Evidence integrity report contains invalid observation counts.");
  }
  const classifiedAttachments = (attachment.intact as number) +
    (attachment.missing_objects as number) +
    (attachment.checksum_failures as number) +
    (attachment.unsupported_types as number);
  if (classifiedAttachments !== scope.attachments) {
    throw new Error("Attachment integrity categories do not reconcile with the attachment scope.");
  }
  if (
    (coverage.observations_without_attachments as number) +
    (coverage.observations_with_attachments as number) !== scope.observations ||
    (coverage.observations_awaiting_measurement_review as number) +
    (coverage.verified_observations as number) +
    (coverage.rejected_observations as number) !== scope.observations ||
    coverage.observations_without_attachments_refs.length !== coverage.observations_without_attachments
  ) throw new Error("Observation coverage totals do not reconcile with the report scope.");
  const attachments = validateAttachmentIntegrityRows(report.attachments);
  const integrityCounts = {
    intact: attachments.filter(item => item.integrity_status === "intact").length,
    missing_objects: attachments.filter(item => item.integrity_status === "missing_object").length,
    checksum_failures: attachments.filter(item => item.integrity_status === "checksum_mismatch").length,
    unsupported_types: attachments.filter(item => item.integrity_status === "unsupported_type").length,
  };
  const checksumFrequencies = new Map<string, number>();
  for (const item of attachments) {
    checksumFrequencies.set(item.sha256.toLowerCase(), (checksumFrequencies.get(item.sha256.toLowerCase()) ?? 0) + 1);
  }
  const duplicateFiles = Array.from(checksumFrequencies.values())
    .reduce((total, count) => total + Math.max(0, count - 1), 0);
  const duplicateFlagsMatch = attachments.every(
    item => item.duplicate_checksum === ((checksumFrequencies.get(item.sha256.toLowerCase()) ?? 0) > 1),
  );
  const metadataCounts = {
    missing_event: attachments.filter(item => item.metadata_integrity_status === "missing_event").length,
    invalid_event: attachments.filter(item => item.metadata_integrity_status === "invalid_event").length,
    metadata_mismatch: attachments.filter(item => item.metadata_integrity_status === "metadata_mismatch").length,
  };
  const orphanCount = attachments.filter(item => !item.observation_reference_exists).length;
  if (
    integrityCounts.intact !== attachment.intact ||
    integrityCounts.missing_objects !== attachment.missing_objects ||
    integrityCounts.checksum_failures !== attachment.checksum_failures ||
    integrityCounts.unsupported_types !== attachment.unsupported_types ||
    duplicateFiles !== attachment.duplicate_files ||
    !duplicateFlagsMatch ||
    metadataCounts.missing_event !== attachment.missing_metadata_events ||
    metadataCounts.invalid_event !== attachment.metadata_chain_failures ||
    metadataCounts.metadata_mismatch !== attachment.metadata_mismatches ||
    orphanCount !== attachment.orphan_attachments
  ) throw new Error("Attachment summary counts do not reconcile with detail rows.");
  const missingRefs = validateMissingAttachmentReferences(coverage.observations_without_attachments_refs);
  if (missingRefs.length !== coverage.observations_without_attachments) {
    throw new Error("Missing-attachment references do not match the coverage count.");
  }
  if (attachments.length !== scope.attachments) throw new Error("Attachment detail count does not match report scope.");
  if (!Array.isArray(report.interpretation_limits) || !report.interpretation_limits.every(item => typeof item === "string")) {
    throw new Error("Evidence integrity interpretation limits are missing.");
  }
  return report as unknown as EvidenceIntegrityReport;
}

function validateAttachmentIntegrityRows(value: unknown): EvidenceIntegrityAttachment[] {
  if (!Array.isArray(value)) throw new Error("Attachment integrity details must be an array.");
  const items = value.map((entry, index) => {
    if (typeof entry !== "object" || entry === null || Array.isArray(entry)) {
      throw new Error(`Attachment integrity row ${index + 1} is invalid.`);
    }
    const row = entry as Record<string, unknown>;
    if (
      typeof row.attachment_id !== "string" || !row.attachment_id.trim() ||
      typeof row.plan_id !== "string" || !row.plan_id.trim() ||
      typeof row.indicator_id !== "string" || !row.indicator_id.trim() ||
      typeof row.observation_date !== "string" || !isIsoDate(row.observation_date) ||
      typeof row.filename !== "string" || !row.filename.trim() ||
      typeof row.media_type !== "string" || !row.media_type.trim() ||
      !Number.isInteger(row.byte_size) || (row.byte_size as number) < 0 ||
      typeof row.sha256 !== "string" || !/^[a-f0-9]{64}$/i.test(row.sha256) ||
      !["intact", "missing_object", "checksum_mismatch", "unsupported_type"].includes(String(row.integrity_status)) ||
      !["intact", "missing_event", "invalid_event", "metadata_mismatch"].includes(String(row.metadata_integrity_status)) ||
      typeof row.observation_reference_exists !== "boolean" ||
      typeof row.duplicate_checksum !== "boolean"
    ) throw new Error(`Attachment integrity row ${index + 1} has invalid fields.`);
    return row as unknown as EvidenceIntegrityAttachment;
  });
  if (new Set(items.map(item => item.attachment_id)).size !== items.length) {
    throw new Error("Attachment integrity report contains duplicate IDs.");
  }
  return items;
}

function validateMissingAttachmentReferences(value: unknown): MissingAttachmentReference[] {
  if (!Array.isArray(value)) throw new Error("Missing-attachment references must be an array.");
  const refs = value.map((entry, index) => {
    if (typeof entry !== "object" || entry === null || Array.isArray(entry)) {
      throw new Error(`Missing-attachment reference ${index + 1} is invalid.`);
    }
    const ref = entry as Record<string, unknown>;
    if (
      typeof ref.plan_id !== "string" || !ref.plan_id.trim() ||
      typeof ref.indicator_id !== "string" || !ref.indicator_id.trim() ||
      typeof ref.observation_date !== "string" || !isIsoDate(ref.observation_date)
    ) throw new Error(`Missing-attachment reference ${index + 1} has invalid identifiers.`);
    return ref as unknown as MissingAttachmentReference;
  });
  const keys = refs.map(ref => [ref.plan_id, ref.indicator_id, ref.observation_date].join("::"));
  if (new Set(keys).size !== keys.length) {
    throw new Error("Missing-attachment references contain duplicate observations.");
  }
  return refs;
}

async function verifyDownloadedAttachment(blob: Blob, expectedSha256: string, responseSha256: string | null) {
  if (!responseSha256 || responseSha256.toLowerCase() !== expectedSha256.toLowerCase()) {
    throw new Error("Downloaded attachment checksum header does not match the registered digest.");
  }
  const digest = await crypto.subtle.digest("SHA-256", await blob.arrayBuffer());
  const actual = Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, "0")).join("");
  if (actual !== expectedSha256.toLowerCase()) {
    throw new Error("Downloaded attachment bytes failed SHA-256 verification.");
  }
}

function ObservationEvidencePanel({
  planId, planVersion, indicatorId, observationDate, onAttachmentAdded,
  selectedAttachmentIds, onSelectionChange,
}: {
  planId: string; planVersion: number; indicatorId: string; observationDate: string;
  onAttachmentAdded?: () => Promise<void> | void;
  selectedAttachmentIds: string[];
  onSelectionChange: (ids: string[]) => void;
}) {
  const [attachments, setAttachments] = useState<Attachment[]>([]);
  const [file, setFile] = useState<File | null>(null);
  const [description, setDescription] = useState("");
  const [uploader, setUploader] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [storageUnavailable, setStorageUnavailable] = useState(false);
  const attachmentRequestId = useRef(0);
  const attachmentMutationInFlight = useRef(false);
  const endpoint = `${API_BASE}/api/v1/monitoring-plans/${encodeURIComponent(planId)}/observations/${encodeURIComponent(indicatorId)}/${observationDate}/evidence`;

  const refresh = useCallback(async () => {
    const requestId = ++attachmentRequestId.current;
    try {
      const response = await authenticatedFetch(endpoint);
      if (!response.ok) {
        const failure = await readApiFailure(response, "Unable to load observation attachments.");
        if (failure.code === "durable_evidence_storage_unavailable") setStorageUnavailable(true);
        throw new Error(failure.message);
      }
      const items = validateAttachmentList(await response.json() as unknown);
      if (requestId === attachmentRequestId.current) {
        setAttachments(items);
        setStorageUnavailable(false);
        setError("");
      }
    } catch (reason) {
      if (requestId === attachmentRequestId.current) {
        setError(reason instanceof Error ? reason.message : "Attachment register unavailable.");
      }
      throw reason;
    }
  }, [endpoint]);

  useEffect(() => {
    void refresh().catch(() => undefined);
    return () => { attachmentRequestId.current += 1; };
  }, [refresh]);

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (attachmentMutationInFlight.current || busy || !file || !description.trim() || !uploader.trim()) {
      setError("Select a file and enter its source description and uploader name.");
      return;
    }
    attachmentMutationInFlight.current = true;
    const body = new FormData();
    body.append("file", file);
    body.append("source_description", description.trim());
    body.append("uploaded_by", uploader.trim());
    body.append("expected_version", String(planVersion));
    setBusy(true); setError(""); setNotice("");
    try {
      const response = await authenticatedFetch(endpoint, {method: "POST", body});
      if (!response.ok) {
        const failure = await readApiFailure(response, "Attachment upload failed.");
        if (failure.code === "durable_evidence_storage_unavailable") setStorageUnavailable(true);
        throw new Error(failure.message);
      }
      const payload = await response.json() as unknown;
      validateAttachmentReceipt(payload);
      setNotice("Source attachment registered. Independent verification is still required.");
      setFile(null); setDescription("");
      const input = document.getElementById(`evidence-file-${planId}-${indicatorId}-${observationDate}`) as HTMLInputElement | null;
      if (input) input.value = "";
      await refresh();
      await onAttachmentAdded?.();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Attachment upload failed.");
    } finally {
      attachmentMutationInFlight.current = false;
      setBusy(false);
    }
  }

  async function download(attachment: Attachment) {
    if (attachmentMutationInFlight.current || busy) return;
    attachmentMutationInFlight.current = true;
    setBusy(true); setError("");
    try {
      const response = await authenticatedFetch(`${API_BASE}/api/v1/monitoring-evidence/${encodeURIComponent(attachment.attachment_id)}/content`);
      if (!response.ok) throw new Error("Attachment download or checksum verification failed.");
      const blob = await response.blob();
      await verifyDownloadedAttachment(blob, attachment.sha256, response.headers.get("X-Content-SHA256"));
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url; anchor.download = attachment.filename;
      document.body.appendChild(anchor); anchor.click(); anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Attachment download failed.");
    } finally {
      attachmentMutationInFlight.current = false;
      setBusy(false);
    }
  }

  return <section className="observation-evidence-panel" aria-label="Observation source attachments">
    <div className="observation-evidence-heading">
      <div><strong>Source attachments</strong><span>{attachments.length} file{attachments.length === 1 ? "" : "s"} linked to this observation</span></div>
      <button type="button" disabled={busy} onClick={() => void refresh().catch(() => undefined)}><RefreshCw size={13}/> Refresh list</button>
      <span className="observation-evidence-unverified">Not independently verified</span>
    </div>
    {error && <div className="quality-error" role="alert"><AlertCircle size={14}/>{error}</div>}
    {notice && <p className="monitoring-review-notice" role="status">{notice}</p>}
    {attachments.length > 0 ? <ul className="observation-evidence-list">
      {attachments.map(item => <li key={item.attachment_id}>
        <div><strong>{item.filename}</strong><span>{item.media_type} · {(item.byte_size / 1024).toFixed(1)} KB · {new Date(item.recorded_at).toLocaleString()}</span>
          <span>{item.source_description} · Uploaded by {item.uploaded_by}</span>
          <code>SHA-256: {item.sha256}</code>
          <small>{item.evidence_status.replaceAll("_", " ")} · metadata {item.metadata_integrity_status.replaceAll("_", " ")}</small>
          <label className="observation-evidence-select">
            <input
              type="checkbox"
              checked={selectedAttachmentIds.includes(item.attachment_id)}
              disabled={item.metadata_integrity_status !== "intact"}
              onChange={event => onSelectionChange(
                event.target.checked
                  ? [...selectedAttachmentIds, item.attachment_id]
                  : selectedAttachmentIds.filter(id => id !== item.attachment_id),
              )}
            />
            Include this file in the next review decision
          </label>
        </div>
        <button type="button" disabled={busy} onClick={() => void download(item)}>Download</button>
      </li>)}
    </ul> : <p className="monitoring-review-empty">No source files are attached to this observation.</p>}
    {storageUnavailable ? (
      <p className="monitoring-review-empty" role="status">
        File attachments are disabled on this deployment until durable object storage is configured. No file was saved. Keep the source URL or identifier in the monitoring plan instead.
      </p>
    ) : (
      <form className="observation-evidence-upload" onSubmit={event => void upload(event)} aria-busy={busy}>
        <fieldset className="observation-upload-fieldset" disabled={busy}>
          <label>Attach source file
            <input id={`evidence-file-${planId}-${indicatorId}-${observationDate}`} type="file" accept=".pdf,.jpg,.jpeg,.png,.csv,.txt,application/pdf,image/jpeg,image/png,text/csv,text/plain" onChange={event => setFile(event.target.files?.[0] ?? null)}/>
          </label>
          <label>Source description<input value={description} onChange={event => setDescription(event.target.value)} maxLength={1000} placeholder="Signed site register, photograph, field sheet..."/></label>
          <label>Uploader name<input value={uploader} onChange={event => setUploader(event.target.value)} maxLength={200}/></label>
          <button type="submit" disabled={!file || !description.trim() || !uploader.trim()}>{busy ? "Working..." : "Attach source"}</button>
        </fieldset>
      </form>
    )}
  </section>;
}

export default function ObservationReviewWorkbench({ onUpdated }: { onUpdated?: () => Promise<void> | void }) {
  const [records, setRecords] = useState<MonitoringRecord[]>([]);
  const [recordsRetry, setRecordsRetry] = useState(0);
  const [drafts, setDrafts] = useState<Record<string, Draft>>({});
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [integrity, setIntegrity] = useState<EvidenceIntegrityReport | null>(null);
  const [integrityError, setIntegrityError] = useState("");
  const [integrityRetry, setIntegrityRetry] = useState(0);
  const recordsRequestId = useRef(0);
  const integrityRequestId = useRef(0);
  const reviewMutationInFlight = useRef(false);
  const [selectedAttachments, setSelectedAttachments] = useState<Record<string, string[]>>({});
  const [exportBusy, setExportBusy] = useState("");
  const [exportError, setExportError] = useState("");
  const [exportNotice, setExportNotice] = useState("");

  const refresh = useCallback(async () => {
    const requestId = ++recordsRequestId.current;
    try {
      const response = await authenticatedFetch(`${API_BASE}/api/v1/monitoring-plans`);
      if (!response.ok) {
        const failure = await readApiFailure(response, "Saved monitoring plans are unavailable.");
        throw new Error(failure.message);
      }
      const loadedRecords = validateObservationRecords(await response.json() as unknown);
      if (requestId === recordsRequestId.current) {
        setRecords(loadedRecords);
        setError("");
      }
    } catch (reason) {
      if (requestId === recordsRequestId.current) {
        setError(reason instanceof Error ? reason.message : "Unable to load observations.");
      }
      throw reason;
    }
  }, []);

  const refreshIntegrity = useCallback(async () => {
    const requestId = ++integrityRequestId.current;
    try {
      const response = await authenticatedFetch(`${API_BASE}/api/v1/monitoring-evidence/integrity`);
      if (!response.ok) {
        const failure = await readApiFailure(response, "Evidence integrity report is unavailable.");
        throw new Error(failure.message);
      }
      const loadedReport = validateIntegrityReport(await response.json() as unknown);
      if (requestId === integrityRequestId.current) {
        setIntegrity(loadedReport);
        setIntegrityError("");
      }
    } catch (reason) {
      if (requestId === integrityRequestId.current) {
        setIntegrityError(reason instanceof Error ? reason.message : "Evidence integrity report unavailable.");
      }
      throw reason;
    }
  }, []);

  useEffect(() => {
    void refreshIntegrity().catch(() => undefined);
    return () => { integrityRequestId.current += 1; };
  }, [refreshIntegrity, integrityRetry]);

  useEffect(() => {
    void refresh().catch(() => undefined);
    return () => { recordsRequestId.current += 1; };
  }, [refresh, recordsRetry]);

  async function downloadAuditPackage(planId: string) {
    setExportBusy(planId); setExportError(""); setExportNotice("");
    try {
      const response = await authenticatedFetch(
        `${API_BASE}/api/v1/monitoring-plans/${encodeURIComponent(planId)}/audit-export`,
      );
      if (!response.ok) {
        const payload = await response.json() as {detail?: string};
        throw new Error(payload.detail ?? "Audit package export failed.");
      }
      const selectedRecord = records.find(record => record.plan_id === planId);
      if (!selectedRecord) throw new Error("Monitoring plan is no longer present in the loaded register. Refresh the register and try again.");
      const exportedVersion = Number(response.headers.get("X-Monitoring-Record-Version"));
      const recordHash = response.headers.get("X-Monitoring-Record-Hash") ?? "";
      const snapshotHeaders = [
        response.headers.get("X-Monitoring-Snapshot-ID"),
        response.headers.get("X-Monitoring-Evidence-Snapshot-ID"),
        response.headers.get("X-Monitoring-Report-Snapshot-ID"),
      ];
      if (
        response.headers.get("Content-Type")?.split(";")[0].trim() !== "application/zip" ||
        !Number.isInteger(exportedVersion) || exportedVersion !== selectedRecord.version ||
        !/^[a-f0-9]{64}$/i.test(recordHash) ||
        snapshotHeaders.some(value => !value || !/^[a-f0-9]{64}$/i.test(value))
      ) {
        throw new Error("Audit package provenance does not match the loaded monitoring record. Refresh the register before exporting.");
      }
      const blob = await response.blob();
      if (blob.size < 4) throw new Error("Audit package is empty or truncated.");
      const signature = new Uint8Array(await blob.slice(0, 4).arrayBuffer());
      const isZip = signature[0] === 0x50 && signature[1] === 0x4b &&
        ((signature[2] === 0x03 && signature[3] === 0x04) ||
          (signature[2] === 0x05 && signature[3] === 0x06) ||
          (signature[2] === 0x07 && signature[3] === 0x08));
      if (!isZip) throw new Error("Audit export response is not a valid ZIP archive.");
      const objectUrl = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = objectUrl;
      anchor.download = `monitoring-audit-${planId}.zip`;
      document.body.appendChild(anchor); anchor.click(); anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
      setExportNotice(`Audit package prepared for ${planId}. Check the package integrity report and export manifest.`);
    } catch (reason) {
      setExportError(reason instanceof Error ? reason.message : "Audit package export failed.");
    } finally {
      setExportBusy("");
    }
  }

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
    if (reviewMutationInFlight.current) return;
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
    reviewMutationInFlight.current = true;
    setBusy(key); setError(""); setNotice("");
    try {
      const response = await authenticatedFetch(
        `${API_BASE}/api/v1/monitoring-plans/${encodeURIComponent(record.plan_id)}/observations/${encodeURIComponent(indicator.indicator_id)}/${observation.date}/review`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            action, reviewer: draft.reviewer.trim(), notes: draft.notes.trim(),
            expected_version: record.version,
            reviewed_attachment_ids: selectedAttachments[key] ?? [],
            ...(action === "reject" ? {} : { review_checklist: reviewChecklist }),
            ...(action === "correct" ? {
              corrected_value: correctedValue,
              corrected_source_reference: draft.corrected_source_reference.trim(),
              corrected_method: draft.corrected_method.trim(),
            } : {}),
          }),
        },
      );
      const payload: unknown = await response.json();
      if (!response.ok) {
        const detail = isRecord(payload) && typeof payload.detail === "string"
          ? payload.detail
          : "Observation review failed.";
        throw new Error(detail);
      }
      if (
        !isRecord(payload) ||
        payload.plan_id !== record.plan_id ||
        payload.version !== record.version + 1 ||
        typeof payload.record_hash !== "string" ||
        !/^[a-f0-9]{64}$/i.test(payload.record_hash) ||
        payload.review_action !== action ||
        payload.reviewer !== draft.reviewer.trim() ||
        payload.review_note !== draft.notes.trim() ||
        payload.reviewed_attachment_count !== (selectedAttachments[key] ?? []).length
      ) {
        throw new Error(
          "The review response does not match the submitted observation, reviewer, attachments and expected next version. Reload the plan before retrying.",
        );
      }
      setNotice(`${indicator.name} · ${observation.date}: ${action} recorded in plan version ${payload.version}.`);
      setDrafts(current => ({ ...current, [key]: emptyDraft() }));
      setSelectedAttachments(current => ({ ...current, [key]: [] }));
      await Promise.allSettled([
        refresh(),
        Promise.resolve(onUpdated?.()),
        refreshIntegrity(),
      ]);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to save observation review.");
    } finally {
      reviewMutationInFlight.current = false;
      setBusy("");
    }
  }

  const observations = records.flatMap(record => record.manifest.indicators.flatMap(indicator =>
    indicator.observations.map(observation => ({ record, indicator, observation })),
  ));
  const pending = observations.filter(item => item.observation.verification_status === "recorded_unverified").length;
  const rejected = observations.filter(item => item.observation.verification_status === "rejected").length;
  const verified = observations.filter(item => item.observation.verification_status === "verified").length;
  const integrityExceptions = integrity?.attachments.filter(item =>
    item.integrity_status !== "intact" ||
    item.metadata_integrity_status !== "intact" ||
    !item.observation_reference_exists ||
    item.duplicate_checksum
  ) ?? [];

  return <section className="observation-review-workbench">
    <div className="monitoring-section-title">
      <div><span className="quality-eyebrow">FIELD OBSERVATION REVIEW</span><h3>Observation verification</h3>
        <p>Review each saved measurement against its cited source. Every decision appends a new, traceable plan version.</p></div>
      <button type="button" className="monitoring-review-refresh" onClick={() => { setError(""); void refresh().catch(reason => setError(reason instanceof Error ? reason.message : "Refresh failed.")); }}><RefreshCw size={14}/> Refresh</button>
    </div>
    <section className="monitoring-audit-export" aria-label="Monitoring audit exports">
      <div><strong>Monitoring audit packages</strong><span>Export a plan snapshot with version history, reviewer decisions, correction records, attachment metadata, integrity results and checksum-verified source files.</span></div>
      {exportError && <p role="alert" className="quality-error">{exportError}</p>}
      {exportNotice && <p role="status" className="monitoring-review-notice">{exportNotice}</p>}
      {records.length === 0 ? <p>No saved plans are available for export.</p> : records.map(record => {
        const count = record.manifest.indicators.reduce((total, indicator) => total + indicator.observations.length, 0);
        return <div className="monitoring-audit-export-row" key={record.plan_id}>
          <div><strong>{record.plan_id}</strong><span>Version {record.version} · {count} observations · {record.manifest.site_id}</span></div>
          <button type="button" disabled={Boolean(exportBusy)} onClick={() => void downloadAuditPackage(record.plan_id)}>
            {exportBusy === record.plan_id ? "Preparing..." : "Download audit ZIP"}
          </button>
        </div>;
      })}
    </section>
    <div className="observation-review-summary">
      <div><strong>{pending}</strong><span>Awaiting review</span></div>
      <div><strong>{verified}</strong><span>Verified</span></div>
      <div><strong>{rejected}</strong><span>Rejected</span></div>
    </div>
    {error && <div className="quality-error" role="alert"><AlertCircle size={15}/>{error}<button type="button" onClick={() => setRecordsRetry(value => value + 1)}>Retry monitoring records</button></div>}
    <section className="evidence-integrity-dashboard" aria-label="Evidence integrity summary">
      <div className="evidence-integrity-title">
        <div><strong>Attachment integrity and coverage</strong><span>File checksums and observation review results are reported separately.</span></div><button type="button" onClick={() => setIntegrityRetry(value => value + 1)}>Refresh integrity report</button>
        <span className="observation-evidence-unverified">Screening report · review required</span>
      </div>
      {integrityError && <div className="quality-error" role="alert">{integrityError} <button type="button" onClick={() => setIntegrityRetry(value => value + 1)}>Retry</button></div>}
      {integrity ? <>
        <div className="evidence-integrity-metrics">
          <div><strong>{integrity.scope.attachments}</strong><span>Attachments</span></div>
          <div><strong>{integrity.attachment_integrity.intact}</strong><span>Checksum intact</span></div>
          <div><strong>{integrity.observation_coverage.observations_without_attachments}</strong><span>Observations without files</span></div>
          <div><strong>{integrity.observation_coverage.observations_awaiting_measurement_review}</strong><span>Awaiting measurement review</span></div>
        </div>
        <div className="evidence-integrity-details">
          <span>Missing files: {integrity.attachment_integrity.missing_objects}</span>
          <span>Checksum failures: {integrity.attachment_integrity.checksum_failures}</span>
          <span>Duplicate file hashes: {integrity.attachment_integrity.duplicate_files}</span>
          <span>Unsupported types: {integrity.attachment_integrity.unsupported_types}</span>
          <span>Orphan attachments: {integrity.attachment_integrity.orphan_attachments}</span>
          <span>Missing metadata events: {integrity.attachment_integrity.missing_metadata_events}</span>
          <span>Metadata chain failures: {integrity.attachment_integrity.metadata_chain_failures}</span>
          <span>Metadata mismatches: {integrity.attachment_integrity.metadata_mismatches}</span>
          <span>Orphan metadata events: {integrity.attachment_integrity.orphan_events}</span>
          <span>Verified observations: {integrity.observation_coverage.verified_observations}</span>
          <span>Rejected observations: {integrity.observation_coverage.rejected_observations}</span>
        </div>
        <details className="evidence-integrity-findings">
          <summary>Attachment exceptions ({integrityExceptions.length})</summary>
          {integrityExceptions.length === 0
            ? <p>No attachment-level exceptions were returned by this report.</p>
            : <div className="table-scroll" role="region" tabIndex={0} aria-label="Attachment integrity exceptions table"><table aria-label="Attachment integrity exceptions">
              <thead><tr><th>File</th><th>Observation</th><th>Content</th><th>Metadata</th><th>Link</th><th>Duplicate hash</th></tr></thead>
              <tbody>{integrityExceptions.map(item => <tr key={item.attachment_id}>
                <td><strong>{item.filename}</strong><small>{item.attachment_id}</small><small>{item.media_type} · {(item.byte_size / 1024).toFixed(1)} KB</small></td>
                <td>{item.plan_id}<small>{item.indicator_id} · {item.observation_date}</small></td>
                <td>{item.integrity_status.replaceAll("_", " ")}</td>
                <td>{item.metadata_integrity_status.replaceAll("_", " ")}</td>
                <td>{item.observation_reference_exists ? "Linked" : "Orphaned"}</td>
                <td>{item.duplicate_checksum ? "Repeated" : "No repeat"}</td>
              </tr>)}</tbody>
            </table></div>}
        </details>
        <details className="evidence-integrity-findings">
          <summary>Observations without attachments ({integrity.observation_coverage.observations_without_attachments_refs.length})</summary>
          {integrity.observation_coverage.observations_without_attachments_refs.length === 0
            ? <p>Every observation in this snapshot has at least one registered attachment.</p>
            : <div className="table-scroll" role="region" tabIndex={0} aria-label="Observations without attachments table"><table aria-label="Observations without attachments">
              <thead><tr><th>Plan</th><th>Indicator</th><th>Observation date</th></tr></thead>
              <tbody>{integrity.observation_coverage.observations_without_attachments_refs.map(ref => <tr key={[ref.plan_id, ref.indicator_id, ref.observation_date].join("::")}>
                <td>{ref.plan_id}</td><td>{ref.indicator_id}</td><td>{ref.observation_date}</td>
              </tr>)}</tbody>
            </table></div>}
        </details>
        <small>Generated {new Date(integrity.generated_at).toLocaleString()}.</small>
      </> : !integrityError && <p>Loading evidence integrity report...</p>}
    </section>

    {notice && <div className="monitoring-review-notice" role="status"><CheckCircle2 size={15}/>{notice}</div>}
    {observations.length === 0 && <p className="monitoring-review-empty">No saved field observations are awaiting review.</p>}
    {records.map(record => record.manifest.indicators.flatMap(indicator => indicator.observations.map(observation => {
      const key = keyFor(record.plan_id, indicator.indicator_id, observation.date);
      const draft = drafts[key] ?? emptyDraft();
      const isExpanded = Boolean(expanded[key]);
      const isPending = observation.verification_status === "recorded_unverified";
      return <article className="observation-review-card" key={key} aria-labelledby={`observation-heading-${key}`}>
        <div className="observation-review-heading" id={`observation-heading-${key}`}>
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
          {(observation.reviewed_attachments?.length ?? 0) > 0 && <div><dt>Files included in review</dt><dd>{observation.reviewed_attachments?.map(item => `${item.filename} · ${item.sha256.slice(0, 12)}…`).join("; ")}</dd></div>}
        </dl>
        {(observation.correction_history?.length ?? 0) > 0 && <div className="observation-correction-history">
          <strong><History size={13}/> Correction history</strong>
          {observation.correction_history?.map((change, index) => <p key={index}>
            {change.previous_value.toLocaleString()} → {change.corrected_value.toLocaleString()} {indicator.unit}
            <span>Corrected by {change.corrected_by} · {change.corrected_at} · {change.reason}</span>
            <span>Previous verification state: {change.previous_verification_status.replaceAll("_", " ")}</span>
            <span>Evidence checklist: {EVIDENCE_CHECKS.filter(check => change.review_checklist[check.key]).length}/5 confirmed at correction</span>
            <span>Source: {change.previous_source_reference} → {change.corrected_source_reference}</span>
            <span>Method: {change.previous_verification_method} → {change.corrected_method}</span>
            {(change.previous_reviewed_attachments?.length ?? 0) > 0 && <span>Prior review files: {change.previous_reviewed_attachments?.map(item => `${item.filename} · ${item.sha256.slice(0, 12)}…`).join("; ")}</span>}
          </p>)}
        </div>}
        <ObservationEvidencePanel
          planId={record.plan_id}
          planVersion={record.version}
          indicatorId={indicator.indicator_id}
          observationDate={observation.date}
          onAttachmentAdded={refreshIntegrity}
          selectedAttachmentIds={selectedAttachments[key] ?? []}
          onSelectionChange={ids => setSelectedAttachments(current => ({...current,[key]:ids}))}
        />
        <button
          type="button"
          className="observation-review-toggle"
          aria-expanded={isExpanded}
          aria-controls={isExpanded ? `observation-review-form-${key}` : undefined}
          onClick={() => setExpanded(current => ({...current,[key]:!current[key]}))}
        >
          {isExpanded ? "Close review" : "Review or correct observation"}
        </button>
        {isExpanded && <div className="observation-review-form" id={`observation-review-form-${key}`}>
          <label>Reviewer name<input value={draft.reviewer} onChange={event => updateDraft(key,"reviewer",event.target.value)} maxLength={200}/></label>
          <label>Review note / correction reason<textarea value={draft.notes} onChange={event => updateDraft(key,"notes",event.target.value)} maxLength={4000} rows={2} placeholder="Record what source material was checked and the basis for this decision."/></label>
          <fieldset className="observation-evidence-checklist">
            <legend>Evidence review checklist · required to accept or correct</legend>
            {EVIDENCE_CHECKS.map(check => <label key={check.key}>
              <input type="checkbox" checked={draft[check.key]} onChange={event => updateDraft(key,check.key,event.target.checked)}/>
              <span>{check.label}</span>
            </label>)}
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
  </section>;
}
