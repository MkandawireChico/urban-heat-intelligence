import { useEffect, useMemo, useState } from "react";
import { AlertCircle, Download, Search, ShieldCheck } from "lucide-react";

type VegetationRecord = {
  [key: string]: unknown;
  ndvi_mean: number | null;
  ndvi_median: number | null;
  ndvi_p10: number | null;
  ndvi_p90: number | null;
  valid_pixel_count: number;
  polygon_pixel_count: number;
  valid_pixel_fraction: number | null;
  status: "review_required" | "no_valid_ndvi_pixels";
};

type VegetationReport = {
  record_type: "sentinel2_planning_area_ndvi_summary";
  schema_version: "1.0";
  status: "review_required";
  geographic_unit: "planning_area";
  area_id_field: string;
  area_count: number;
  provenance: {
    scene_id?: string | null;
    acquired_at?: string | null;
    ndvi_raster_sha256: string;
    ndvi_processing_report_sha256: string;
    planning_areas_sha256: string;
    planning_areas_metadata_sha256: string;
    boundary_sha256: string;
    boundary_metadata_sha256: string;
  };
  records: VegetationRecord[];
  limitations: string[];
};

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";
const HASH_KEYS = [
  "ndvi_raster_sha256",
  "ndvi_processing_report_sha256",
  "planning_areas_sha256",
  "planning_areas_metadata_sha256",
  "boundary_sha256",
  "boundary_metadata_sha256",
] as const;

function validateReport(value: unknown): VegetationReport {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error("Sentinel-2 API returned an invalid report.");
  }
  const report = value as Record<string, unknown>;
  const provenance = report.provenance;
  if (
    report.record_type !== "sentinel2_planning_area_ndvi_summary" ||
    report.schema_version !== "1.0" ||
    report.status !== "review_required" ||
    report.geographic_unit !== "planning_area" ||
    typeof report.area_id_field !== "string" || !report.area_id_field.trim() ||
    !Number.isInteger(report.area_count) || (report.area_count as number) < 1 ||
    !Array.isArray(report.records) || report.records.length !== report.area_count ||
    typeof provenance !== "object" || provenance === null || Array.isArray(provenance) ||
    !Array.isArray(report.limitations) || !report.limitations.every(item => typeof item === "string")
  ) throw new Error("Sentinel-2 report metadata failed validation.");

  const source = provenance as Record<string, unknown>;
  if (HASH_KEYS.some(key => typeof source[key] !== "string" || !/^[a-f0-9]{64}$/i.test(source[key] as string))) {
    throw new Error("Sentinel-2 report contains missing or invalid provenance checksums.");
  }
  if (source.scene_id !== undefined && source.scene_id !== null && typeof source.scene_id !== "string") {
    throw new Error("Sentinel-2 scene identifier is invalid.");
  }
  if (source.acquired_at !== undefined && source.acquired_at !== null && typeof source.acquired_at !== "string") {
    throw new Error("Sentinel-2 acquisition timestamp is invalid.");
  }

  const ids = report.records.map((item, index) => {
    if (typeof item !== "object" || item === null || Array.isArray(item)) {
      throw new Error(`Vegetation planning area ${index + 1} is invalid.`);
    }
    const row = item as Record<string, unknown>;
    const id = row[report.area_id_field as string];
    const valid = row.valid_pixel_count;
    const total = row.polygon_pixel_count;
    const fraction = row.valid_pixel_fraction;
    if (
      typeof id !== "string" || !id.trim() ||
      !Number.isInteger(valid) || !Number.isInteger(total) ||
      (valid as number) < 0 || (total as number) < 0 || (valid as number) > (total as number) ||
      (fraction !== null && (typeof fraction !== "number" || !Number.isFinite(fraction) || fraction < 0 || fraction > 1)) ||
      (total === 0 ? fraction !== null : fraction === null || Math.abs(fraction - (valid as number) / (total as number)) > 1e-6) ||
      !["review_required", "no_valid_ndvi_pixels"].includes(String(row.status))
    ) throw new Error(`Vegetation pixel support is invalid for planning area ${String(id)}.`);

    const statistics = ["ndvi_mean", "ndvi_median", "ndvi_p10", "ndvi_p90"] as const;
    for (const key of statistics) {
      const statistic = row[key];
      if (statistic !== null && (typeof statistic !== "number" || !Number.isFinite(statistic) || statistic < -1 || statistic > 1)) {
        throw new Error(`Invalid ${key} value for planning area ${String(id)}.`);
      }
    }
    if ((valid as number) === 0) {
      if (row.status !== "no_valid_ndvi_pixels" || statistics.some(key => row[key] !== null)) {
        throw new Error(`Empty NDVI support is inconsistent for planning area ${String(id)}.`);
      }
    } else if (
      row.status !== "review_required" ||
      statistics.some(key => typeof row[key] !== "number") ||
      !((row.ndvi_p10 as number) <= (row.ndvi_median as number) && (row.ndvi_median as number) <= (row.ndvi_p90 as number))
    ) throw new Error(`NDVI statistics do not reconcile for planning area ${String(id)}.`);
    return id;
  });
  if (new Set(ids).size !== ids.length) {
    throw new Error("Vegetation report contains duplicate planning-area identifiers.");
  }
  return report as unknown as VegetationReport;
}

function numberText(value: number | null, digits = 3): string {
  return value === null ? "Not available" : new Intl.NumberFormat("en", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(value);
}

function dateText(value: string | null | undefined): string {
  if (!value) return "Not supplied";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString();
}

export default function VegetationIndicatorsWorkbench() {
  const [report, setReport] = useState<VegetationReport | null>(null);
  const [message, setMessage] = useState("Loading validated Sentinel-2 vegetation indicators…");
  const [query, setQuery] = useState("");
  const [retryKey, setRetryKey] = useState(0);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    setLoading(true);
    setReport(null);
    setMessage("Loading validated Sentinel-2 vegetation indicators…");
    fetch(`${API_BASE}/api/v1/vegetation-indicators`, { signal: controller.signal })
      .then(async response => {
        if (response.status === 503) throw new Error("No Sentinel-2 planning-area summary is published.");
        if (response.status === 409) throw new Error("Vegetation summary uses a stale boundary or planning-area version.");
        if (!response.ok) throw new Error("Sentinel-2 summary failed API validation.");
        return response.json() as Promise<unknown>;
      })
      .then(value => {
        const checked = validateReport(value);
        if (active) setReport(checked);
      })
      .catch(error => {
        if (active && !controller.signal.aborted) setMessage(error instanceof Error ? error.message : "Sentinel-2 indicators are unavailable.");
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; controller.abort(); };
  }, [retryKey]);

  const filtered = useMemo(() => {
    if (!report) return [];
    const term = query.trim().toLowerCase();
    return report.records
      .map(record => ({ record, id: String(record[report.area_id_field]) }))
      .filter(item => item.id.toLowerCase().includes(term))
      .sort((a, b) => a.id.localeCompare(b.id));
  }, [report, query]);

  if (!report) {
    return <section className="panel spatial-screening-state" aria-busy={loading}>
      {loading ? <ShieldCheck size={20}/> : <AlertCircle size={20}/>}
      <h2>{loading ? "Loading vegetation indicators" : "Vegetation indicators unavailable"}</h2>
      <p role={loading ? "status" : "alert"} aria-live="polite">{message}</p>
      <p>NDVI describes spectral greenness. No vegetation values are estimated in the browser.</p>
      <button type="button" className="button button--secondary" disabled={loading} onClick={() => setRetryKey(value => value + 1)}>Retry vegetation report</button>
    </section>;
  }

  const supported = report.records.filter(row => row.valid_pixel_count > 0).length;
  const meanSupport = report.records.length
    ? report.records.reduce((sum, row) => sum + (row.valid_pixel_fraction ?? 0), 0) / report.records.length
    : 0;

  return <section className="panel spatial-screening-workbench">
    <div className="spatial-screening-heading">
      <div>
        <h2>Vegetation greenness by planning area</h2>
        <p>Sentinel-2 Level-2A · NDVI · one scene, not a seasonal average</p>
      </div>
      <a className="spatial-screening-export" href={`${API_BASE}/api/v1/vegetation-indicators.csv`}>
        <Download size={14}/> Export NDVI CSV
      </a>
    </div>
    <div className="spatial-screening-status">
      <ShieldCheck size={15}/>
      <span>{report.area_count} areas · {supported} with valid pixels · review required</span>
    </div>
    <div className="spatial-screening-summary">
      <div><small>Areas in report</small><strong>{report.area_count}</strong></div>
      <div><small>Areas with valid NDVI</small><strong>{supported}</strong></div>
      <div><small>Mean area pixel support</small><strong>{numberText(meanSupport * 100, 1)}%</strong></div>
    </div>
    <div className="spatial-provenance-meta">
      <span>Scene: {report.provenance.scene_id ?? "Not supplied"}</span>
      <span>Acquired: {dateText(report.provenance.acquired_at)}</span>
    </div>
    <label className="spatial-screening-search">
      <Search size={15}/>
      <input value={query} onChange={event => setQuery(event.target.value)} placeholder="Filter by planning-area ID" aria-label="Filter vegetation planning areas"/>
    </label>
    <div className="spatial-screening-table-wrap">
      <table className="spatial-screening-table">
        <thead><tr>
          <th>Area ID</th><th>Mean NDVI</th><th>Median NDVI</th><th>P10–P90</th>
          <th>Valid coverage</th><th>Valid pixels</th><th>Status</th>
        </tr></thead>
        <tbody>{filtered.map(({record, id}) => <tr key={id}>
          <td>{id}</td>
          <td>{numberText(record.ndvi_mean)}</td>
          <td>{numberText(record.ndvi_median)}</td>
          <td>{record.ndvi_p10 === null || record.ndvi_p90 === null
            ? "Not available"
            : `${numberText(record.ndvi_p10)}–${numberText(record.ndvi_p90)}`}</td>
          <td>{record.valid_pixel_fraction === null ? "Not available" : `${numberText(record.valid_pixel_fraction * 100, 1)}%`}</td>
          <td>{numberText(record.valid_pixel_count, 0)} / {numberText(record.polygon_pixel_count, 0)}</td>
          <td>{record.status.replaceAll("_", " ")}</td>
        </tr>)}</tbody>
      </table>
      {filtered.length === 0 && <p className="spatial-screening-empty">No planning-area identifiers match your filter.</p>}
    </div>
    <div className="spatial-screening-limitations">
      <strong>Interpretation limits</strong>
      <p>{report.limitations.join(" ")}</p>
      <p>NDVI is not canopy cover, shade, biomass, cooling, land-cover classification or heat risk. A single acquisition does not describe seasonal vegetation conditions. The planning polygons are provisional and are not confirmed NSO census wards.</p>
    </div>
  </section>;
}
