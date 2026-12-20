import { useCallback, useEffect, useState, type FormEvent } from "react";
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
  reviewed_attachments?: Array<{
    attachment_id: string; filename: string; media_type: string;
    sha256: string; checksum_verified_at: string;
  }>;
  correction_history?: Array<{
    previous_value: number; corrected_value: number; corrected_by: string;
    corrected_at: string; reason: string; previous_source_reference: string;
    corrected_source_reference: string; previous_verification_method: string;
    corrected_method: string;
    previous_reviewed_attachments?: Array<{
      attachment_id: string; filename: string; media_type: string;
      sha256: string; checksum_verified_at: string;
    }>;
  }>;
};
type Indicator = { indicator_id: string; name: string; unit: string; observations: Observation[] };
type MonitoringRecord = {
  plan_id: string; version: number; manifest: { site_id: string; geography: string; indicators: Indicator[] };
};
function validateObservationRecords(value: unknown): MonitoringRecord[] {
  if (!Array.isArray(value)) throw new Error("Monitoring plans response must be a list.");
  const planIds = new Set<string>();
  const records = value.map((entry, planIndex) => {
    if (typeof entry !== "object" || entry === null || Array.isArray(entry)) {
      throw new Error(`Monitoring plan ${planIndex + 1} is invalid.`);
    }
    const plan = entry as Record<string, unknown>;
    const manifest = plan.manifest as Record<string, unknown> | null;
    if (typeof plan.plan_id !== "string" || !plan.plan_id.trim() ||
      !Number.isInteger(plan.version) || (plan.version as number) < 1 ||
      !manifest || manifest.plan_id !== plan.plan_id ||
      typeof manifest.site_id !== "string" || !manifest.site_id.trim() ||
      !Array.isArray(manifest.indicators) || !manifest.indicators.length ||
      planIds.has(plan.plan_id)) {
      throw new Error(`Monitoring plan ${planIndex + 1} has invalid identity, version, site or indicators.`);
    }
    planIds.add(plan.plan_id);
    const indicatorIds = new Set<string>();
    for (const [indicatorIndex, rawIndicator] of manifest.indicators.entries()) {
      if (typeof rawIndicator !== "object" || rawIndicator === null || Array.isArray(rawIndicator)) {
        throw new Error(`Monitoring plan ${plan.plan_id} indicator ${indicatorIndex + 1} is invalid.`);
      }
      const indicator = rawIndicator as Record<string, unknown>;
      if (typeof indicator.indicator_id !== "string" || !indicator.indicator_id.trim() ||
        typeof indicator.name !== "string" || !indicator.name.trim() ||
        typeof indicator.unit !== "string" || !Array.isArray(indicator.observations) ||
        indicatorIds.has(indicator.indicator_id)) {
        throw new Error(`Monitoring plan ${plan.plan_id} contains invalid or duplicate indicator metadata.`);
      }
      indicatorIds.add(indicator.indicator_id);
      const dates = new Set<string>();
      for (const [observationIndex, rawObservation] of indicator.observations.entries()) {
        if (typeof rawObservation !== "object" || rawObservation === null || Array.isArray(rawObservation)) {
          throw new Error(`Monitoring plan ${plan.plan_id} contains an invalid observation.`);
        }
        const observation = rawObservation as Record<string, unknown>;
        const date = observation.date;
        const validDate = typeof date === "string" && /^\\d{4}-\\d{2}-\\d{2}$/.test(date) &&
          Number.isFinite(Date.parse(`${date}T00:00:00Z`)) &&
          new Date(`${date}T00:00:00Z`).toISOString().slice(0, 10) === date;
        if (!validDate || typeof observation.value !== "number" || !Number.isFinite(observation.value) ||
          typeof observation.source_reference !== "string" ||
          typeof observation.verification_method !== "string" ||
          !["recorded_unverified", "verified", "rejected"].includes(String(observation.verification_status)) ||
          dates.has(date as string)) {
          throw new Error(`Monitoring plan ${plan.plan_id} indicator ${indicator.indicator_id} observation ${observationIndex + 1} has invalid or duplicate data.`);
        }
        dates.add(date as string);
      }
    }
    return plan as unknown as MonitoringRecord;
  });
  return records;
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
const emptyDraft = (): Draft => ({
  reviewer: "", notes: "", corrected_value: "", corrected_source_reference: "", corrected_method: "",
  source_material_examined: false, site_and_date_match: false,
  indicator_and_unit_match: false, method_matches_indicator: false,
  transcription_reconciled: false,
});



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
  };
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
    typeof report.generated_at !== "string" || !Number.isFinite(Date.parse(report.generated_at)) ||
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
  if (attachments.length !== scope.attachments) throw new Error("Attachment detail count does not match report scope.");
  if (!Array.isArray(report.interpretation_limits) || !report.interpretation_limits.every(item => typeof item === "string")) {
    throw new Error("Evidence integrity interpretation limits are missing.");
  }
  return report as unknown as EvidenceIntegrityReport;
}

function validateAttachmentIntegrityRows(value: unknown): unknown[] {
  if (!Array.isArray(value)) throw new Error("Attachment integrity details must be an array.");
  const ids = value.map((entry, index) => {
    if (typeof entry !== "object" || entry === null || Array.isArray(entry)) {
      throw new Error(`Attachment integrity row ${index + 1} is invalid.`);
    }
    const row = entry as Record<string, unknown>;
    if (
      typeof row.attachment_id !== "string" || !row.attachment_id.trim() ||
      typeof row.sha256 !== "string" || !/^[a-f0-9]{64}$/i.test(row.sha256) ||
      !["intact", "missing_object", "checksum_mismatch", "unsupported_type"].includes(String(row.integrity_status)) ||
      !["intact", "missing_event", "invalid_event", "metadata_mismatch"].includes(String(row.metadata_integrity_status)) ||
      typeof row.observation_reference_exists !== "boolean" ||
      typeof row.duplicate_checksum !== "boolean"
    ) throw new Error(`Attachment integrity row ${index + 1} has invalid fields.`);
    return row.attachment_id;
  });
  if (new Set(ids).size !== ids.length) throw new Error("Attachment integrity report contains duplicate IDs.");
  return value;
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
  const endpoint = `${API_BASE}/api/v1/monitoring-plans/${encodeURIComponent(planId)}/observations/${encodeURIComponent(indicatorId)}/${observationDate}/evidence`;

  const refresh = useCallback(async () => {
    const response = await fetch(endpoint);
    if (!response.ok) throw new Error("Unable to load observation attachments.");
    setAttachments(validateAttachmentList(await response.json() as unknown));
  }, [endpoint]);

  useEffect(() => {
    let active = true;
    fetch(endpoint).then(async response => {
      if (!response.ok) throw new Error("Unable to load observation attachments.");
      return validateAttachmentList(await response.json() as unknown);
    }).then(items => { if (active) setAttachments(items); })
      .catch(reason => { if (active) setError(reason instanceof Error ? reason.message : "Attachment register unavailable."); });
    return () => { active = false; };
  }, [endpoint]);

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file || !description.trim() || !uploader.trim()) {
      setError("Select a file and enter its source description and uploader name.");
      return;
    }
    const body = new FormData();
    body.append("file", file);
    body.append("source_description", description.trim());
    body.append("uploaded_by", uploader.trim());
    body.append("expected_version", String(planVersion));
    setBusy(true); setError(""); setNotice("");
    try {
      const response = await fetch(endpoint, {method: "POST", body});
      const payload = await response.json() as unknown;
      if (!response.ok) {
        const detail = typeof payload === "object" && payload !== null
          ? (payload as {detail?: string}).detail
          : undefined;
        throw new Error(typeof detail === "string" ? detail : "Attachment upload failed.");
      }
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
      setBusy(false);
    }
  }

  async function download(attachment: Attachment) {
    setBusy(true); setError("");
    try {
      const response = await fetch(`${API_BASE}/api/v1/monitoring-evidence/${encodeURIComponent(attachment.attachment_id)}/content`);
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
      setBusy(false);
    }
  }

  return <section className="observation-evidence-panel" aria-label="Observation source attachments">
    <div className="observation-evidence-heading">
      <div><strong>Source attachments</strong><span>{attachments.length} file{attachments.length === 1 ? "" : "s"} linked to this observation</span></div>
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
    <form className="observation-evidence-upload" onSubmit={event => void upload(event)}>
      <label>Attach source file
        <input id={`evidence-file-${planId}-${indicatorId}-${observationDate}`} type="file" accept=".pdf,.jpg,.jpeg,.png,.csv,.txt,application/pdf,image/jpeg,image/png,text/csv,text/plain" onChange={event => setFile(event.target.files?.[0] ?? null)}/>
      </label>
      <label>Source description<input value={description} onChange={event => setDescription(event.target.value)} maxLength={1000} placeholder="Signed site register, photograph, field sheet..."/></label>
      <label>Uploader name<input value={uploader} onChange={event => setUploader(event.target.value)} maxLength={200}/></label>
      <button type="submit" disabled={busy || !file || !description.trim() || !uploader.trim()}>{busy ? "Working..." : "Attach source"}</button>
    </form>
    <p className="observation-evidence-note">Attachments preserve file checksums and provenance metadata. A checksum does not prove source authenticity, measurement accuracy or reviewer authority. Do not upload personal or sensitive information.</p>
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
  const [selectedAttachments, setSelectedAttachments] = useState<Record<string, string[]>>({});
  const [exportBusy, setExportBusy] = useState("");
  const [exportError, setExportError] = useState("");
  const [exportNotice, setExportNotice] = useState("");

  const refresh = useCallback(async () => {
    const response = await fetch(`${API_BASE}/api/v1/monitoring-plans`);
    if (!response.ok) throw new Error("Saved monitoring plans are unavailable.");
    setRecords(validateObservationRecords(await response.json() as unknown));
  }, []);

  const refreshIntegrity = useCallback(async () => {
    const response = await fetch(`${API_BASE}/api/v1/monitoring-evidence/integrity`);
    if (!response.ok) throw new Error("Evidence integrity report is unavailable.");
    setIntegrity(validateIntegrityReport(await response.json() as unknown));
    setIntegrityError("");
  }, []);

  useEffect(() => {
    let active = true;
    refreshIntegrity().catch(reason => {
      if (active) setIntegrityError(reason instanceof Error ? reason.message : "Evidence integrity report unavailable.");
    });
    return () => { active = false; };
  }, [refreshIntegrity, integrityRetry]);

  useEffect(() => {
    let active = true;
    fetch(`${API_BASE}/api/v1/monitoring-plans`)
      .then(async response => {
        if (!response.ok) throw new Error("Saved monitoring plans are unavailable.");
        return await response.json() as MonitoringRecord[];
      })
      .then(data => { if (active) setRecords(validateObservationRecords(data)); })
      .catch(reason => { if (active) setError(reason instanceof Error ? reason.message : "Unable to load observations."); });
    return () => { active = false; };
  }, [recordsRetry]);

  async function downloadAuditPackage(planId: string) {
    setExportBusy(planId); setExportError(""); setExportNotice("");
    try {
      const response = await fetch(
        `${API_BASE}/api/v1/monitoring-plans/${encodeURIComponent(planId)}/audit-export`,
      );
      if (!response.ok) {
        const payload = await response.json() as {detail?: string};
        throw new Error(payload.detail ?? "Audit package export failed.");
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
      const payload = await response.json() as { detail?: string; version?: number };
      if (!response.ok) throw new Error(payload.detail ?? "Observation review failed.");
      setNotice(`${indicator.name} · ${observation.date}: ${action} recorded in plan version ${payload.version}.`);
      setDrafts(current => ({ ...current, [key]: emptyDraft() }));
      setSelectedAttachments(current => ({ ...current, [key]: [] }));
      await refresh();
      await onUpdated?.();
      await refreshIntegrity();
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
      <small>Exports are point-in-time records. Reviewer identities are not authenticated. Files included in the ZIP passed checksum verification at export time; this does not prove source authenticity or measurement accuracy.</small>
    </section>
    <div className="observation-review-summary">
      <div><strong>{pending}</strong><span>Awaiting review</span></div>
      <div><strong>{verified}</strong><span>Verified</span></div>
      <div><strong>{rejected}</strong><span>Rejected</span></div>
    </div>
    {error && <div className="quality-error" role="alert"><AlertCircle size={15}/>{error}<button type="button" onClick={() => setRecordsRetry(value => value + 1)}>Retry monitoring records</button></div>}
    <section className="evidence-integrity-dashboard" aria-label="Evidence integrity summary">
      <div className="evidence-integrity-title">
        <div><strong>Evidence integrity and coverage</strong><span>File integrity and observation review are reported separately.</span></div><button type="button" onClick={() => setIntegrityRetry(value => value + 1)}>Refresh integrity report</button>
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
        <small>Generated {new Date(integrity.generated_at).toLocaleString()}. Missing attachments do not prove invalid measurements. Duplicate hashes do not prove duplicate observations. Checksums do not establish source authenticity.</small>
      </> : !integrityError && <p>Loading evidence integrity report...</p>}
    </section>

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
          {(observation.reviewed_attachments?.length ?? 0) > 0 && <div><dt>Files included in review</dt><dd>{observation.reviewed_attachments?.map(item => `${item.filename} · ${item.sha256.slice(0, 12)}…`).join("; ")}</dd></div>}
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
        <ObservationEvidencePanel
          planId={record.plan_id}
          planVersion={record.version}
          indicatorId={indicator.indicator_id}
          observationDate={observation.date}
          onAttachmentAdded={refreshIntegrity}
          selectedAttachmentIds={selectedAttachments[key] ?? []}
          onSelectionChange={ids => setSelectedAttachments(current => ({...current,[key]:ids}))}
        />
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
