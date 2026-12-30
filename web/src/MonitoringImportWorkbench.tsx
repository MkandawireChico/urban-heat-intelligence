import { authenticatedFetch } from "./auth/authenticatedFetch";
import { useEffect, useRef, useState } from "react";
import { AlertCircle, CheckCircle2, FileSpreadsheet, UploadCloud } from "lucide-react";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";
const MAX_IMPORT_BYTES = 5 * 1024 * 1024;

type PreviewRow = {
  row_number: number;
  plan_id: string;
  indicator_id: string;
  indicator_name: string | null;
  unit: string | null;
  date: string;
  value: number | null;
  source_reference: string;
  verification_method: string;
  notes: string | null;
  status: "valid" | "rejected";
  errors: string[];
};
type Preview = {
  record_type: "monitoring_csv_import_preview";
  batch_id: string | null;
  status: string;
  csv_sha256: string;
  plan_id: string | null;
  plan_version: number | null;
  row_count: number;
  valid_row_count: number;
  rejected_row_count: number;
  capacity_warnings: Array<{
    indicator_id: string; indicator_name: string;
    remaining_capacity: number; valid_rows_offered: number; message: string;
  }>;
  rows: PreviewRow[];
  limitations: string[];
};

function validatePreview(value: unknown): Preview {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error("Monitoring import preview returned an invalid response.");
  }
  const preview = value as Record<string, unknown>;
  if (
    preview.record_type !== "monitoring_csv_import_preview" ||
    (preview.batch_id !== null && typeof preview.batch_id !== "string") ||
    !["ready_for_review", "hold"].includes(String(preview.status)) ||
    typeof preview.csv_sha256 !== "string" || !/^[a-f0-9]{64}$/i.test(preview.csv_sha256) ||
    (preview.plan_id !== null && typeof preview.plan_id !== "string") ||
    (preview.plan_version !== null && (!Number.isInteger(preview.plan_version) || (preview.plan_version as number) < 1)) ||
    !Number.isInteger(preview.row_count) || (preview.row_count as number) < 0 ||
    !Number.isInteger(preview.valid_row_count) || (preview.valid_row_count as number) < 0 ||
    !Number.isInteger(preview.rejected_row_count) || (preview.rejected_row_count as number) < 0 ||
    (preview.valid_row_count as number) + (preview.rejected_row_count as number) !== preview.row_count ||
    !Array.isArray(preview.rows) || preview.rows.length !== preview.row_count ||
    !Array.isArray(preview.capacity_warnings) || !Array.isArray(preview.limitations) ||
    !preview.limitations.every(item => typeof item === "string") ||
    (preview.status === "ready_for_review" && (typeof preview.batch_id !== "string" || typeof preview.plan_id !== "string" || !Number.isInteger(preview.plan_version)))
  ) throw new Error("Monitoring import preview metadata or row totals failed validation.");

  const rows = preview.rows.map((entry, index) => {
    if (typeof entry !== "object" || entry === null || Array.isArray(entry)) {
      throw new Error(`Import preview row ${index + 1} is invalid.`);
    }
    const row = entry as Record<string, unknown>;
    if (
      !Number.isInteger(row.row_number) || (row.row_number as number) < 1 || (row.row_number as number) > (preview.row_count as number) ||
      typeof row.plan_id !== "string" || typeof row.indicator_id !== "string" ||
      (row.indicator_name !== null && typeof row.indicator_name !== "string") ||
      (row.unit !== null && typeof row.unit !== "string") ||
      typeof row.date !== "string" ||
      (row.value !== null && (typeof row.value !== "number" || !Number.isFinite(row.value))) ||
      typeof row.source_reference !== "string" || typeof row.verification_method !== "string" ||
      (row.notes !== null && typeof row.notes !== "string") ||
      !["valid", "rejected"].includes(String(row.status)) ||
      !Array.isArray(row.errors) || !row.errors.every(item => typeof item === "string")
    ) throw new Error(`Import preview row ${index + 1} has invalid fields.`);
    return row as unknown as PreviewRow;
  });
  if (
    new Set(rows.map(row => row.row_number)).size !== rows.length ||
    rows.filter(row => row.status === "valid").length !== preview.valid_row_count ||
    rows.filter(row => row.status === "rejected").length !== preview.rejected_row_count
  ) throw new Error("Monitoring import row identifiers or validation totals are inconsistent.");

  const warnings = preview.capacity_warnings.map((entry, index) => {
    if (typeof entry !== "object" || entry === null || Array.isArray(entry)) {
      throw new Error(`Capacity warning ${index + 1} is invalid.`);
    }
    const warning = entry as Record<string, unknown>;
    if (
      typeof warning.indicator_id !== "string" || typeof warning.indicator_name !== "string" ||
      typeof warning.message !== "string" ||
      !Number.isFinite(warning.remaining_capacity) || (warning.remaining_capacity as number) < 0 ||
      !Number.isInteger(warning.valid_rows_offered) || (warning.valid_rows_offered as number) < 0
    ) throw new Error(`Capacity warning ${index + 1} has invalid fields.`);
    return warning;
  });
  return { ...preview, rows, capacity_warnings: warnings } as unknown as Preview;
}

export default function MonitoringImportWorkbench({
  onImported,
}: {
  onImported: (planId: string) => void;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [selected, setSelected] = useState<number[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [reviewer, setReviewer] = useState("");
  const [approvalNote, setApprovalNote] = useState("");
  const [fileInputKey, setFileInputKey] = useState(0);
  const previewRequestId = useRef(0);
  const previewController = useRef<AbortController | null>(null);
  const commitInFlight = useRef(false);

  useEffect(() => () => {
    previewRequestId.current += 1;
    previewController.current?.abort();
    previewController.current = null;
  }, []);

  async function createPreview() {
    if (!file) {
      setError("Choose a CSV file first.");
      return;
    }
    previewController.current?.abort();
    const controller = new AbortController();
    previewController.current = controller;
    const requestId = ++previewRequestId.current;
    const selectedFile = file;
    setBusy(true); setError(""); setSuccess(""); setPreview(null); setSelected([]);
    try {
      const form = new FormData();
      form.append("file", selectedFile);
      const response = await authenticatedFetch(`${API_BASE}/api/v1/monitoring-imports/preview`, {
        method: "POST", body: form, signal: controller.signal,
      });
      const payload = await response.json() as unknown;
      if (!response.ok) {
        const detail = typeof payload === "object" && payload !== null
          ? (payload as { detail?: string }).detail
          : undefined;
        throw new Error(typeof detail === "string" ? detail : "CSV preview failed.");
      }
      const result = validatePreview(payload);
      if (requestId !== previewRequestId.current) return;
      setPreview(result);
      setSelected(result.rows.filter(row => row.status === "valid").map(row => row.row_number));
      if (!result.batch_id) setError("No valid rows are ready for import. Correct the rejected rows and upload a revised CSV.");
    } catch (reason) {
      if (requestId === previewRequestId.current && !controller.signal.aborted) {
        setError(reason instanceof Error ? reason.message : "Unable to preview CSV.");
      }
    } finally {
      if (requestId === previewRequestId.current) {
        setBusy(false);
        previewController.current = null;
      }
    }
  }

  async function commitImport() {
    const currentPreview = preview;
    const selectedRows = [...selected];
    if (
      commitInFlight.current ||
      currentPreview?.status !== "ready_for_review" ||
      !currentPreview.batch_id ||
      !currentPreview.plan_version ||
      !currentPreview.plan_id ||
      !selectedRows.length ||
      new Set(selectedRows).size !== selectedRows.length ||
      selectedRows.some(rowNumber => !currentPreview.rows.some(row => row.row_number === rowNumber && row.status === "valid"))
    ) return;
    if (!reviewer.trim() || !approvalNote.trim()) {
      setError("Enter the approving reviewer and approval note before importing.");
      return;
    }
    commitInFlight.current = true;
    setBusy(true); setError(""); setSuccess("");
    try {
      const response = await authenticatedFetch(
        `${API_BASE}/api/v1/monitoring-imports/${encodeURIComponent(currentPreview.batch_id)}/commit`,
        {
          method: "POST", headers: {"Content-Type":"application/json"},
          body: JSON.stringify({
            selected_row_numbers: selectedRows,
            expected_version: currentPreview.plan_version,
            reviewer: reviewer.trim(),
            approval_note: approvalNote.trim(),
          }),
        },
      );
      const payload = await response.json() as unknown;
      if (!response.ok) {
        const detail = typeof payload === "object" && payload !== null
          ? (payload as { detail?: string }).detail
          : undefined;
        throw new Error(typeof detail === "string" ? detail : "Import commit failed.");
      }
      if (
        typeof payload !== "object" || payload === null ||
        (payload as Record<string, unknown>).status !== "committed" ||
        (payload as Record<string, unknown>).batch_id !== currentPreview.batch_id ||
        (payload as Record<string, unknown>).plan_id !== currentPreview.plan_id ||
        (payload as Record<string, unknown>).verification_status !== "recorded_unverified" ||
        !Number.isInteger((payload as Record<string, unknown>).imported_observation_count) ||
        ((payload as Record<string, unknown>).imported_observation_count as number) !== selectedRows.length ||
        !Number.isInteger((payload as Record<string, unknown>).version) ||
        ((payload as Record<string, unknown>).version as number) !== currentPreview.plan_version + 1 ||
        typeof (payload as Record<string, unknown>).record_hash !== "string" ||
        !/^[a-f0-9]{64}$/i.test((payload as Record<string, unknown>).record_hash as string)
      ) throw new Error("Import commit response does not reconcile with the batch, selected rows, unverified status and expected plan version.");
      const committed = payload as { imported_observation_count: number; version: number };
      setSuccess(`${committed.imported_observation_count} observations appended as unverified. Monitoring plan is now version ${committed.version}.`);
      onImported(currentPreview.plan_id);
      setPreview(null); setSelected([]); setFile(null); setFileInputKey(key => key + 1);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to commit CSV import.");
    } finally {
      commitInFlight.current = false;
      setBusy(false);
    }
  }

  return <section className="monitoring-import" aria-label="CSV observation import" aria-busy={busy}>
    <div className="monitoring-section-title">
      <div><h3>Import field observations</h3><p>Preview, reconcile and approve CSV rows before adding them to a saved monitoring plan.</p></div>
      <FileSpreadsheet size={20}/>
    </div>
    <div className="monitoring-import-upload">
      <label className="monitoring-import-file">
        <span>CSV file</span>
        <input key={fileInputKey} type="file" accept=".csv,text/csv" disabled={busy} aria-describedby="monitoring-import-format" onChange={event => {
          previewRequestId.current += 1;
          previewController.current?.abort();
          previewController.current = null;
          setBusy(false);
          const selectedFile = event.target.files?.[0] ?? null;
          setPreview(null);
          setSelected([]); setError(""); setSuccess("");
          if (selectedFile && selectedFile.size > MAX_IMPORT_BYTES) {
            setFile(null);
            setFileInputKey(key => key + 1);
            setError("CSV files must be 5 MiB or smaller. Select a smaller export before previewing.");
            return;
          }
          setFile(selectedFile);
        }}/>
      </label>
      <button type="button" className="button button--secondary" disabled={!file || busy} onClick={() => void createPreview()}>
        <UploadCloud size={15}/>{busy ? "Working…" : "Preview CSV"}
      </button>
      
      {file && <span className="monitoring-import-file-meta" role="status">{file.name} · {(file.size / (1024 * 1024)).toFixed(2)} MiB</span>}
    </div>
    <p id="monitoring-import-format" className="monitoring-import-format">Required columns: plan_id, indicator_id, date, value, source_reference, verification_method. Optional: notes. One existing plan per CSV. Maximum 1,000 rows and 5 MiB.</p>
    {error && <div className="quality-error" role="alert"><AlertCircle size={15}/>{error}</div>}
    {success && <div className="monitoring-import-success" role="status"><CheckCircle2 size={16}/>{success}</div>}
    {preview && <div className="monitoring-import-preview" aria-live="polite">
      <div className="monitoring-import-summary">
        <div><strong>{preview.plan_id ?? "Plan not resolved"}</strong><span>Plan version at preview: {preview.plan_version ?? "Unavailable"}</span></div>
        <div><b>{preview.valid_row_count}</b><span>Valid</span></div>
        <div><b>{preview.rejected_row_count}</b><span>Rejected</span></div>
        <div><b>{preview.row_count}</b><span>CSV rows</span></div>
      </div>
      {preview.capacity_warnings.length > 0 && <div className="monitoring-import-capacity">
        {preview.capacity_warnings.map(item => <p key={item.indicator_id}>
          <strong>{item.indicator_name} ({item.indicator_id}):</strong> {item.message}
        </p>)}
      </div>}
      <div className="monitoring-import-select-actions">
        <label><input type="checkbox" disabled={busy} checked={preview.valid_row_count > 0 && selected.length === preview.valid_row_count} onChange={event => setSelected(event.target.checked ? preview.rows.filter(row => row.status === "valid").map(row => row.row_number) : [])}/> Select all valid rows</label>
        <span>{selected.length} selected</span>
      </div>
      <div className="monitoring-import-table-wrap" aria-busy={busy}><table className="monitoring-import-table">
        <thead><tr><th>Import</th><th>CSV row</th><th>Indicator / unit</th><th>Date</th><th>Value</th><th>Source reference</th><th>Method</th><th>Validation</th></tr></thead>
        <tbody>{preview.rows.map(row => <tr key={row.row_number}>
          <td>{row.status === "valid" ? <input aria-label={`Select CSV row ${row.row_number}`} type="checkbox" disabled={busy} checked={selected.includes(row.row_number)} onChange={event => setSelected(items => event.target.checked ? [...items, row.row_number] : items.filter(value => value !== row.row_number))}/> : "—"}</td>
          <td>{row.row_number}</td><td>{row.indicator_name ?? (row.indicator_id || "Missing")} <small>{row.indicator_id} · {row.unit ?? "unit unknown"}</small></td><td>{row.date}</td><td>{row.value ?? "Invalid"}</td><td>{row.source_reference || "Missing"}</td><td>{row.verification_method || "Missing"}</td>
          <td><span className={row.status === "valid" ? "monitoring-import-valid" : "monitoring-import-rejected"}>{row.status}</span>{row.errors.length > 0 && <small>{row.errors.join("; ")}</small>}</td>
        </tr>)}</tbody>
      </table></div>
      <div className="monitoring-import-approval">
        <label>Import reviewer<input required disabled={busy} value={reviewer} onChange={event => setReviewer(event.target.value)} placeholder="Name of person approving the import"/></label>
        <label>Approval note<input required disabled={busy} value={approvalNote} onChange={event => setApprovalNote(event.target.value)} placeholder="Record reconciliation checks and approval rationale"/></label>
      </div>
      <div className="monitoring-import-commit">
        <span>CSV SHA-256: {preview.csv_sha256.slice(0, 16)}…</span>
        <button type="button" disabled={busy || !preview.batch_id || !selected.length} onClick={() => void commitImport()}>
          {busy ? "Committing…" : `Import ${selected.length} selected rows`}
        </button>
      </div>
      <details className="monitoring-import-limitations"><summary>Import details</summary><ul>{preview.limitations.map(item => <li key={item}>{item}</li>)}</ul></details>
    </div>}
  </section>;
}
