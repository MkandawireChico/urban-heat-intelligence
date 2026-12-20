import { useMemo, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  FileJson,
  FileUp,
  Info,
  ShieldCheck,
  XCircle,
} from "lucide-react";

type SceneRow = {
  scene_id: string;
  acquired_at?: string | null;
  platform?: string | null;
  processing_level?: string | null;
  cloud_cover_percent?: number | null;
  valid_pixel_fraction?: number | null;
  status: string;
  rejection_reasons: string[];
};

type ReviewDocument = {
  record_type: string;
  selected_scene_count?: number;
  candidate_scene_count?: number;
  eligible_scene_count?: number;
  selected_scenes?: Array<Record<string, unknown>>;
  rejected_scenes?: Array<Record<string, unknown>>;
  scenes?: Array<Record<string, unknown>>;
  selection_status?: string;
  status?: string;
  criteria?: Record<string, unknown>;
  source_discovery_sha256?: string;
  limitations?: string[];
};

const supportedTypes = new Set([
  "landsat_stac_scene_discovery",
  "landsat_scene_selection",
  "landsat_scene_quality_assessment",
]);

function text(value: unknown): string {
  return typeof value === "string" && value.trim() ? value : "Not recorded";
}

function number(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function sceneRows(document: ReviewDocument): SceneRow[] {
  if (document.record_type === "landsat_scene_quality_assessment") {
    return (document.scenes ?? []).map((scene, index) => ({
      scene_id: text(scene.scene_id) === "Not recorded" ? `Scene ${index + 1}` : String(scene.scene_id),
      acquired_at: typeof scene.acquired_at === "string" ? scene.acquired_at : null,
      platform: typeof scene.platform === "string" ? scene.platform : null,
      processing_level: typeof scene.processing_level === "string" ? scene.processing_level : null,
      cloud_cover_percent: number(scene.scene_cloud_cover_percent),
      valid_pixel_fraction: number(scene.valid_pixel_fraction),
      status: text(scene.status),
      rejection_reasons: Array.isArray(scene.rejection_reasons)
        ? scene.rejection_reasons.filter((reason): reason is string => typeof reason === "string")
        : [],
    }));
  }

  if (document.record_type === "landsat_scene_selection") {
    const selected = (document.selected_scenes ?? []).map(scene => ({
      scene_id: text(scene.item_id),
      acquired_at: typeof scene.acquired_at === "string" ? scene.acquired_at : null,
      platform: typeof scene.platform === "string" ? scene.platform : null,
      processing_level: typeof scene.processing_level === "string" ? scene.processing_level : null,
      cloud_cover_percent: number(scene.cloud_cover_percent),
      valid_pixel_fraction: null,
      status: "Selected candidate",
      rejection_reasons: [],
    }));
    const rejected = (document.rejected_scenes ?? []).map(scene => ({
      scene_id: text(scene.scene_id),
      acquired_at: null,
      platform: null,
      processing_level: null,
      cloud_cover_percent: null,
      valid_pixel_fraction: null,
      status: "Rejected",
      rejection_reasons: [text(scene.reason)],
    }));
    return [...selected, ...rejected];
  }

  return (document.scenes ?? []).map((scene, index) => ({
    scene_id: text(scene.item_id) === "Not recorded" ? `Scene ${index + 1}` : String(scene.item_id),
    acquired_at: typeof scene.acquired_at === "string" ? scene.acquired_at : null,
    platform: typeof scene.platform === "string" ? scene.platform : null,
    processing_level: typeof scene.processing_level === "string" ? scene.processing_level : null,
    cloud_cover_percent: number(scene.cloud_cover_percent),
    valid_pixel_fraction: null,
    status: "Discovered",
    rejection_reasons: [],
  }));
}

function percent(value: number | null): string {
  return value === null ? "Not assessed" : `${(value * 100).toFixed(1)}%`;
}

export default function LandsatSceneReview() {
  const [document, setDocument] = useState<ReviewDocument | null>(null);
  const [filename, setFilename] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const rows = useMemo(() => document ? sceneRows(document) : [], [document]);
  const selectedCount = document?.record_type === "landsat_scene_quality_assessment"
    ? document.eligible_scene_count ?? 0
    : document?.record_type === "landsat_scene_selection"
      ? document.selected_scene_count ?? 0
      : document?.record_type === "landsat_stac_scene_discovery"
        ? rows.length
        : 0;
  const rejectedCount = document?.record_type === "landsat_scene_quality_assessment"
    ? rows.filter(row => row.status !== "candidate_for_composite_review").length
    : document?.record_type === "landsat_scene_selection"
      ? (document.rejected_scenes?.length ?? 0)
      : 0;

  async function loadFile(file?: File) {
    if (!file) return;
    setBusy(true);
    setError("");
    try {
      const parsed: unknown = JSON.parse(await file.text());
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
        throw new Error("The selected file must contain a JSON object.");
      }
      const value = parsed as ReviewDocument;
      if (!supportedTypes.has(value.record_type)) {
        throw new Error("Choose a Landsat discovery, selection or scene-quality JSON report.");
      }
      const list = value.record_type === "landsat_scene_quality_assessment"
        ? value.scenes
        : value.record_type === "landsat_scene_selection"
          ? value.selected_scenes
          : value.scenes;
      if (!Array.isArray(list)) {
        throw new Error("The report is missing its scene list.");
      }
      setDocument(value);
      setFilename(file.name);
    } catch (cause) {
      setDocument(null);
      setFilename("");
      setError(cause instanceof Error ? cause.message : "The JSON report could not be read.");
    } finally {
      setBusy(false);
    }
  }

  const status = document?.selection_status ?? document?.status ?? "Discovery results";
  const isHold = status.startsWith("hold") || status.includes("insufficient");
  const isReady = status === "candidate_set_ready_for_manual_review"
    || status === "candidate_set_meets_minimum_count";

  return (
    <section className="panel landsat-review-panel">
      <div className="section-heading">
        <div>
          <h2>Satellite scene review</h2>
          <p>Inspect Landsat discovery, selection and pixel-quality reports.</p>
        </div>
        <span className="landsat-review-icon"><ShieldCheck size={18}/></span>
      </div>

      <div className="landsat-upload">
        <div className="landsat-upload-icon"><FileJson size={20}/></div>
        <div className="landsat-upload-copy">
          <strong>Open a Landsat JSON report</strong>
          <span>Choose a discovery, scene-selection or scene-quality report from your project outputs.</span>
        </div>
        <label className="landsat-upload-button">
          <FileUp size={15}/>
          {busy ? "Reading…" : "Choose file"}
          <input
            type="file"
            accept=".json,application/json"
            disabled={busy}
            onChange={event => void loadFile(event.currentTarget.files?.[0])}
          />
        </label>
      </div>

      {error && <div className="landsat-review-error" role="alert"><AlertCircle size={15}/>{error}</div>}

      {!document && !error && (
        <div className="landsat-review-empty">
          <Info size={16}/>
          <span>Reports are read in this browser only. Files are not uploaded to the API.</span>
        </div>
      )}

      {document && (
        <div className="landsat-review-results" aria-live="polite">
          <div className="landsat-review-summary">
            <div className="landsat-review-file">
              <FileJson size={16}/>
              <div><strong>{filename}</strong><span>{document.record_type.replaceAll("_", " ")}</span></div>
            </div>
            <span className={isHold ? "landsat-review-state is-hold" : isReady ? "landsat-review-state is-ready" : "landsat-review-state"}>
              {isHold ? <XCircle size={14}/> : isReady ? <CheckCircle2 size={14}/> : <Info size={14}/>}
              {status.replaceAll("_", " ")}
            </span>
          </div>
          <div className="landsat-review-metrics">
            <div><strong>{rows.length}</strong><span>Scene records</span></div>
            <div><strong>{selectedCount}</strong><span>{document.record_type === "landsat_scene_quality_assessment" ? "Eligible scenes" : "Selected scenes"}</span></div>
            <div><strong>{rejectedCount}</strong><span>Rejected or held</span></div>
          </div>
          <div className="landsat-review-table-wrap">
            <table className="landsat-review-table">
              <thead><tr><th>Scene</th><th>Acquired</th><th>Platform</th><th>Cloud</th><th>Valid pixels</th><th>Status</th></tr></thead>
              <tbody>
                {rows.map(row => (
                  <tr key={row.scene_id}>
                    <td><strong>{row.scene_id}</strong>{row.rejection_reasons.length > 0 && <small>{row.rejection_reasons.join(", ").replaceAll("_", " ")}</small>}</td>
                    <td>{row.acquired_at ? row.acquired_at.slice(0, 10) : "Not recorded"}</td>
                    <td>{row.platform ?? "Not recorded"}</td>
                    <td>{row.cloud_cover_percent === null ? "Not recorded" : `${row.cloud_cover_percent.toFixed(1)}%`}</td>
                    <td>{percent(row.valid_pixel_fraction)}</td>
                    <td><span className={row.rejection_reasons.length ? "landsat-row-status is-rejected" : "landsat-row-status"}>{row.status.replaceAll("_", " ")}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {document.criteria && <details className="landsat-review-details"><summary>Selection criteria</summary><pre>{JSON.stringify(document.criteria, null, 2)}</pre></details>}
          {document.source_discovery_sha256 && <p className="landsat-review-digest">Discovery file SHA-256: <code>{document.source_discovery_sha256}</code></p>}
          {document.limitations && <div className="landsat-review-limitations"><strong>Review limits</strong><ul>{document.limitations.map(item => <li key={item}>{item}</li>)}</ul></div>}
        </div>
      )}
    </section>
  );
}
