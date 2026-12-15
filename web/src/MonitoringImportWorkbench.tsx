import { useState } from "react";
import { AlertCircle, CheckCircle2, FileSpreadsheet, UploadCloud } from "lucide-react";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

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

  async function createPreview() {
    if (!file) {
      setError("Choose a CSV file first.");
      return;
    }
    setBusy(true); setError(""); setSuccess(""); setPreview(null); setSelected([]);
    try {
      const form = new FormData();
      form.append("file", file);
      const response = await fetch(`${API_BASE}/api/v1/monitoring-imports/preview`, {
        method: "POST", body: form,
      });
      const payload = await response.json() as Preview | {detail?: string};
      if (!response.ok) throw new Error("detail" in payload && payload.detail ? payload.detail : "CSV preview failed.");
      const result = payload as Preview;
      setPreview(result);
      setSelected(result.rows.filter(row => row.status === "valid").map(row => row.row_number));
      if (!result.batch_id) setError("No valid rows are ready for import. Correct the rejected rows and upload a revised CSV.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to preview CSV.");
    } finally {
      setBusy(false);
    }
  }

  async function commitImport() {
    if (!preview?.batch_id || !preview.plan_version || !preview.plan_id || !selected.length) return;
    if (!reviewer.trim() || !approvalNote.trim()) {
      setError("Enter the approving reviewer and approval note before importing.");
      return;
    }
    setBusy(true); setError(""); setSuccess("");
    try {
      const response = await fetch(
        `${API_BASE}/api/v1/monitoring-imports/${encodeURIComponent(preview.batch_id)}/commit`,
        {
          method: "POST", headers: {"Content-Type":"application/json"},
          body: JSON.stringify({
            selected_row_numbers: selected,
            expected_version: preview.plan_version,
            reviewer: reviewer.trim(),
            approval_note: approvalNote.trim(),
          }),
        },
      );
      const payload = await response.json() as {
        detail?: string; imported_observation_count?: number; version?: number;
      };
      if (!response.ok) throw new Error(payload.detail ?? "Import commit failed.");
      setSuccess(`${payload.imported_observation_count} observations appended as unverified. Monitoring plan is now version ${payload.version}.`);
      onImported(preview.plan_id);
      setPreview(null); setSelected([]); setFile(null); setFileInputKey(key => key + 1);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to commit CSV import.");
    } finally {
      setBusy(false);
    }
  }

  return <section className="monitoring-import" aria-label="CSV observation import">
    <div className="monitoring-section-title">
      <div><h3>Import field observations</h3><p>Preview, reconcile and approve CSV rows before adding them to a saved monitoring plan.</p></div>
      <FileSpreadsheet size={20}/>
    </div>
    <div className="monitoring-import-upload">
      <label className="monitoring-import-file">
        <span>CSV file</span>
        <input key={fileInputKey} type="file" accept=".csv,text/csv" onChange={event => {
          setFile(event.target.files?.[0] ?? null); setPreview(null);
          setSelected([]); setError(""); setSuccess("");
        }}/>
      </label>
      <button type="button" className="button button--secondary" disabled={!file || busy} onClick={() => void createPreview()}>
        <UploadCloud size={15}/>{busy ? "Working…" : "Preview CSV"}
      </button>
      <a href="data:text/csv;charset=utf-8,plan_id%2Cindicator_id%2Cdate%2Cvalue%2Csource_reference%2Cverification_method%2Cnotes%0Amonitoring-plan-id%2COUT-01%2C2026-11-20%2C12%2Cfield-register%2CManual%20count%2CField%20visit" download="monitoring-observation-template.csv">Download CSV template</a>
    </div>
    <p className="monitoring-import-format">Required columns: plan_id, indicator_id, date, value, source_reference, verification_method. Optional: notes. One existing plan per CSV. Maximum 1,000 rows and 5 MiB.</p>
    {error && <div className="quality-error" role="alert"><AlertCircle size={15}/>{error}</div>}
    {success && <div className="monitoring-import-success" role="status"><CheckCircle2 size={16}/>{success}</div>}
    {preview && <div className="monitoring-import-preview">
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
        <label><input type="checkbox" checked={preview.valid_row_count > 0 && selected.length === preview.valid_row_count} onChange={event => setSelected(event.target.checked ? preview.rows.filter(row => row.status === "valid").map(row => row.row_number) : [])}/> Select all valid rows</label>
        <span>{selected.length} selected</span>
      </div>
      <div className="monitoring-import-table-wrap"><table className="monitoring-import-table">
        <thead><tr><th>Import</th><th>CSV row</th><th>Indicator / unit</th><th>Date</th><th>Value</th><th>Source reference</th><th>Method</th><th>Validation</th></tr></thead>
        <tbody>{preview.rows.map(row => <tr key={row.row_number}>
          <td>{row.status === "valid" ? <input aria-label={`Select CSV row ${row.row_number}`} type="checkbox" checked={selected.includes(row.row_number)} onChange={event => setSelected(items => event.target.checked ? [...items, row.row_number] : items.filter(value => value !== row.row_number))}/> : "—"}</td>
          <td>{row.row_number}</td><td>{row.indicator_name ?? (row.indicator_id || "Missing")} <small>{row.indicator_id} · {row.unit ?? "unit unknown"}</small></td><td>{row.date}</td><td>{row.value ?? "Invalid"}</td><td>{row.source_reference || "Missing"}</td><td>{row.verification_method || "Missing"}</td>
          <td><span className={row.status === "valid" ? "monitoring-import-valid" : "monitoring-import-rejected"}>{row.status}</span>{row.errors.length > 0 && <small>{row.errors.join("; ")}</small>}</td>
        </tr>)}</tbody>
      </table></div>
      <div className="monitoring-import-approval">
        <label>Import reviewer<input required value={reviewer} onChange={event => setReviewer(event.target.value)} placeholder="Name of person approving the import"/></label>
        <label>Approval note<input required value={approvalNote} onChange={event => setApprovalNote(event.target.value)} placeholder="Record reconciliation checks and approval rationale"/></label>
      </div>
      <div className="monitoring-import-commit">
        <span>CSV SHA-256: {preview.csv_sha256.slice(0, 16)}…</span>
        <button type="button" disabled={busy || !preview.batch_id || !selected.length} onClick={() => void commitImport()}>
          {busy ? "Committing…" : `Import ${selected.length} selected rows`}
        </button>
      </div>
      <ul className="monitoring-import-limitations">{preview.limitations.map(item => <li key={item}>{item}</li>)}</ul>
    </div>}
  </section>;
}
