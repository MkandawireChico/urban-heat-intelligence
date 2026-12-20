import { useState } from "react";
import {
  AlertCircle,
  Download,
  FileJson,
  FileUp,
  Printer,
  Info,
  MapPinned,
  ShieldAlert,
  ThermometerSun,
  Users,
} from "lucide-react";

type CitywideResult = {
  status?: string;
  population_weighted_lst_celsius?: number | null;
  represented_population_people?: number | null;
  valid_population_people?: number | null;
  population_support_fraction?: number | null;
  joint_valid_pixels?: number | null;
  temperature_units?: string;
};

type CitywideReport = {
  record_type: string;
  status: string;
  study_area?: string;
  boundary?: {
    file?: string;
    status?: string;
    sha256?: string;
    source?: { provider?: string };
  };
  population?: {
    data_source?: string;
    year?: number;
    sha256?: string;
    interpretation?: string;
  };
  grid?: {
    crs?: string;
    resolution_m?: number;
    buffer_m?: number;
  };
  temperature?: { sha256?: string; file?: string };
  temperature_alignment?: {
    target_valid_fraction?: number;
    method?: string;
  };
  minimum_lst_valid_fraction?: number;
  minimum_population_support_fraction?: number;
  citywide_result?: CitywideResult | null;
  limitations?: string[];
};

function formatNumber(value?: number | null): string {
  return typeof value === "number" && Number.isFinite(value)
    ? value.toLocaleString(undefined, { maximumFractionDigits: 2 })
    : "Not available";
}

function formatPercent(value?: number | null): string {
  return typeof value === "number" && Number.isFinite(value)
    ? `${(value * 100).toFixed(1)}%`
    : "Not available";
}

export default function CitywideScreeningReview() {
  const [report, setReport] = useState<CitywideReport | null>(null);
  const [filename, setFilename] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function loadFile(file?: File) {
    if (!file) return;
    setBusy(true);
    setError("");
    try {
      const parsed: unknown = JSON.parse(await file.text());
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
        throw new Error("The selected file must contain a JSON object.");
      }
      const value = parsed as CitywideReport;
      if (value.record_type !== "provisional_citywide_population_weighted_lst_screen") {
        throw new Error("Choose a provisional city-wide population-weighted LST report.");
      }
      if (
        value.citywide_result !== null
        && value.citywide_result !== undefined
        && typeof value.citywide_result !== "object"
      ) {
        throw new Error("The city-wide result field is invalid.");
      }
      setReport(value);
      setFilename(file.name);
    } catch (cause) {
      setReport(null);
      setFilename("");
      setError(cause instanceof Error ? cause.message : "The JSON report could not be read.");
    } finally {
      setBusy(false);
    }
  }

  const result = report?.citywide_result;
  const isReviewRequired = report?.status === "review_required";
  const boundaryIsProvisional = report?.boundary?.status?.startsWith("provisional") ?? false;

  function downloadCsv() {
    if (!report) return;
    const row: Record<string, unknown> = {
      report_status: report.status,
      study_area: report.study_area,
      boundary_status: report.boundary?.status,
      boundary_source: report.boundary?.source?.provider,
      population_source: report.population?.data_source,
      population_year: report.population?.year,
      population_weighted_lst_celsius: result?.population_weighted_lst_celsius,
      represented_population_people: result?.represented_population_people,
      valid_population_people: result?.valid_population_people,
      population_support_fraction: result?.population_support_fraction,
      minimum_population_support_fraction: report.minimum_population_support_fraction,
      target_lst_valid_fraction: report.temperature_alignment?.target_valid_fraction,
      minimum_lst_valid_fraction: report.minimum_lst_valid_fraction,
      analysis_grid_crs: report.grid?.crs,
      analysis_grid_resolution_m: report.grid?.resolution_m,
      boundary_sha256: report.boundary?.sha256,
      population_sha256: report.population?.sha256,
      composite_sha256: report.temperature?.sha256,
    };
    const columns = Object.keys(row);
    const escapeCsv = (value: unknown) => {
      const raw = value === null || value === undefined ? "" : String(value);
      return `"${raw.replaceAll('"', '""')}"`;
    };
    const csv = [
      columns.map(escapeCsv).join(","),
      columns.map(key => escapeCsv(row[key])).join(","),
    ].join("\\r\\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = "blantyre_citywide_lst_screening.csv";
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    URL.revokeObjectURL(url);
  }

  return (
    <section className="panel citywide-review-panel">
      <div className="section-heading">
        <div>
          <h2>City-wide heat and population evidence</h2>
          <p>Review the provisional population-weighted satellite LST result.</p>
        </div>
        <span className="citywide-review-icon"><MapPinned size={18}/></span>
      </div>

      <div className="citywide-upload">
        <div className="citywide-upload-icon"><FileJson size={19}/></div>
        <div className="citywide-upload-copy">
          <strong>Open a city-wide screening report</strong>
          <span>Choose the JSON report generated by the population-weighted LST workflow.</span>
        </div>
        <label className="citywide-upload-button">
          <FileUp size={15}/>
          {busy ? "Reading…" : "Choose report"}
          <input
            type="file"
            accept=".json,application/json"
            disabled={busy}
            onChange={event => void loadFile(event.currentTarget.files?.[0])}
          />
        </label>
      </div>

      {error && <div className="citywide-review-error" role="alert"><AlertCircle size={15}/>{error}</div>}
      {!report && !error && (
        <div className="citywide-review-empty"><Info size={15}/><span>Report files are read locally in this browser. No upload takes place.</span></div>
      )}

      {report && (
        <div className="citywide-review-results" aria-live="polite">
          <div className="citywide-report-heading">
            <div><strong>{filename}</strong><span>{report.study_area ?? "Blantyre city-wide study area"}</span></div>
            <div className="citywide-export-actions">
              <button type="button" onClick={downloadCsv}><Download size={13}/>Download CSV</button>
              <button type="button" onClick={() => window.print()}><Printer size={13}/>Print / Save PDF</button>
              <span className={isReviewRequired ? "citywide-status is-review" : "citywide-status is-hold"}>
                {isReviewRequired ? "Review required" : report.status.replaceAll("_", " ")}
              </span>
            </div>
          </div>

          {result ? <div className="citywide-metrics">
            <article>
              <span className="citywide-metric-icon heat"><ThermometerSun size={16}/></span>
              <strong>{formatNumber(result.population_weighted_lst_celsius)}{typeof result.population_weighted_lst_celsius === "number" ? " °C" : ""}</strong>
              <span>Population-weighted satellite LST</span>
            </article>
            <article>
              <span className="citywide-metric-icon people"><Users size={16}/></span>
              <strong>{formatNumber(result.represented_population_people)}</strong>
              <span>Modelled population represented</span>
            </article>
            <article>
              <span className="citywide-metric-icon coverage"><ShieldAlert size={16}/></span>
              <strong>{formatPercent(result.population_support_fraction)}</strong>
              <span>Population support fraction</span>
            </article>
            <article>
              <span className="citywide-metric-icon coverage"><MapPinned size={16}/></span>
              <strong>{formatPercent(report.temperature_alignment?.target_valid_fraction)}</strong>
              <span>Valid LST support in target grid</span>
            </article>
          </div> : <div className="citywide-no-result"><AlertCircle size={16}/><span>No valid city-wide weighted result was produced. The report status and source checks explain why the workflow remains on hold.</span></div>}

          <div className="citywide-provenance-grid">
            <div><span>Boundary</span><strong>{boundaryIsProvisional ? "Provisional 2018 extent" : "Status not verified"}</strong></div>
            <div><span>Boundary source</span><strong>{report.boundary?.source?.provider ?? "Not recorded"}</strong></div>
            <div><span>Population source</span><strong>{report.population?.data_source ?? "Not recorded"}</strong></div>
            <div><span>Population year</span><strong>{report.population?.year ?? "Not recorded"}</strong></div>
            <div><span>Analysis grid</span><strong>{report.grid?.resolution_m ?? "Not recorded"} m</strong></div>
            <div><span>Projected CRS</span><strong>{report.grid?.crs ?? "Not recorded"}</strong></div>
            <div><span>Minimum population support</span><strong>{formatPercent(report.minimum_population_support_fraction)}</strong></div>
          </div>

          <div className="citywide-review-warning">
            <AlertCircle size={16}/>
            <div>
              <strong>City-wide screening only</strong>
              <span>WorldPop values are modelled estimates. The temperature measure is satellite land-surface temperature, not air temperature, personal exposure or clinical heat risk. No ward rankings are produced.</span>
            </div>
          </div>

          {report.limitations && <div className="citywide-limitations"><strong>Report limitations</strong><ul>{report.limitations.map(item => <li key={item}>{item}</li>)}</ul></div>}
        </div>
      )}
    </section>
  );
}
