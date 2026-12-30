import { useEffect, useMemo, useState } from "react";
import { AlertCircle, Download, Search, ShieldCheck } from "lucide-react";

type WorldCoverRecord = {
  [key: string]: unknown;
  class_area_km2: Record<string, number>;
  class_fraction: Record<string, number | null>;
  valid_classified_area_km2: number;
  valid_pixel_count: number;
  nodata_pixel_count: number;
  unsupported_class_pixel_count: number;
  polygon_pixel_count: number;
  valid_pixel_fraction: number | null;
  status: "review_required" | "no_valid_land_cover_pixels";
};

type WorldCoverReport = {
  record_type: "esa_worldcover_planning_area_summary";
  status: "review_required";
  area_id_field: string;
  area_count: number;
  reference_year: 2021;
  product_version: "v200";
  class_legend: Record<string, string>;
  records: WorldCoverRecord[];
  limitations: string[];
};

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";
const EXPECTED_CLASSES = ["10", "20", "30", "40", "50", "60", "70", "80", "90", "95", "100"];

function validateReport(value: unknown): WorldCoverReport {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error("WorldCover API returned an invalid report.");
  }
  const report = value as Record<string, unknown>;
  const legend = report.class_legend;
  if (
    report.record_type !== "esa_worldcover_planning_area_summary" ||
    report.status !== "review_required" ||
    report.reference_year !== 2021 ||
    report.product_version !== "v200" ||
    typeof report.area_id_field !== "string" || !report.area_id_field.trim() ||
    !Number.isInteger(report.area_count) || (report.area_count as number) < 1 ||
    !Array.isArray(report.records) ||
    report.records.length !== report.area_count ||
    typeof legend !== "object" || legend === null || Array.isArray(legend) ||
    Object.keys(legend).sort().join(",") !== [...EXPECTED_CLASSES].sort().join(",") ||
    Object.values(legend).some(label => typeof label !== "string" || !label.trim()) ||
    !Array.isArray(report.limitations) ||
    !report.limitations.every(item => typeof item === "string")
  ) throw new Error("WorldCover report metadata failed validation.");

  const ids = report.records.map((item, index) => {
    if (typeof item !== "object" || item === null || Array.isArray(item)) {
      throw new Error(`WorldCover planning area ${index + 1} is invalid.`);
    }
    const row = item as Record<string, unknown>;
    const id = row[report.area_id_field as string];
    const fractions = row.class_fraction;
    const areas = row.class_area_km2;
    if (
      typeof id !== "string" || !id.trim() ||
      typeof fractions !== "object" || fractions === null || Array.isArray(fractions) ||
      typeof areas !== "object" || areas === null || Array.isArray(areas) ||
      Object.keys(fractions).sort().join(",") !== [...EXPECTED_CLASSES].sort().join(",") ||
      Object.keys(areas).sort().join(",") !== [...EXPECTED_CLASSES].sort().join(",") ||
      !Number.isInteger(row.valid_pixel_count) || !Number.isInteger(row.nodata_pixel_count) ||
      !Number.isInteger(row.unsupported_class_pixel_count) || !Number.isInteger(row.polygon_pixel_count) ||
      (row.valid_pixel_count as number) < 0 || (row.nodata_pixel_count as number) < 0 ||
      (row.unsupported_class_pixel_count as number) < 0 || (row.polygon_pixel_count as number) < 0 ||
      (row.valid_pixel_count as number) + (row.nodata_pixel_count as number) +
        (row.unsupported_class_pixel_count as number) !== row.polygon_pixel_count ||
      typeof row.valid_classified_area_km2 !== "number" ||
      !Number.isFinite(row.valid_classified_area_km2) || row.valid_classified_area_km2 < 0 ||
      (row.valid_pixel_fraction !== null &&
        (typeof row.valid_pixel_fraction !== "number" || !Number.isFinite(row.valid_pixel_fraction) ||
          row.valid_pixel_fraction < 0 || row.valid_pixel_fraction > 1)) ||
      !["review_required", "no_valid_land_cover_pixels"].includes(String(row.status))
    ) throw new Error(`WorldCover planning area ${index + 1} failed validation.`);

    const fractionsRecord = fractions as Record<string, unknown>;
    const areasRecord = areas as Record<string, unknown>;
    for (const code of EXPECTED_CLASSES) {
      const fraction = fractionsRecord[code];
      const area = areasRecord[code];
      if (
        (fraction !== null && (typeof fraction !== "number" || !Number.isFinite(fraction) || fraction < 0 || fraction > 1)) ||
        typeof area !== "number" || !Number.isFinite(area) || area < 0
      ) throw new Error(`WorldCover class values are invalid for planning area ${id}.`);
    }
    return id;
  });
  if (new Set(ids).size !== ids.length) {
    throw new Error("WorldCover report contains duplicate planning-area identifiers.");
  }
  return report as unknown as WorldCoverReport;
}

function formatNumber(value: number, digits = 1): string {
  return new Intl.NumberFormat("en", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(value);
}

export default function WorldCoverIndicatorsWorkbench() {
  const [report, setReport] = useState<WorldCoverReport | null>(null);
  const [message, setMessage] = useState("Loading validated ESA WorldCover class areas…");
  const [query, setQuery] = useState("");
  const [retryKey, setRetryKey] = useState(0);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    setLoading(true);
    setReport(null);
    setMessage("Loading validated ESA WorldCover class areas…");
    fetch(`${API_BASE}/api/v1/worldcover-indicators`, { signal: controller.signal })
      .then(async response => {
        if (response.status === 503) throw new Error("No reviewed WorldCover planning-area summary is published.");
        if (response.status === 409) throw new Error("WorldCover summary uses a stale boundary or planning-area version.");
        if (!response.ok) throw new Error("WorldCover summary failed API validation.");
        return response.json() as Promise<unknown>;
      })
      .then(value => {
        const checked = validateReport(value);
        if (active) setReport(checked);
      })
      .catch(error => {
        if (active && !controller.signal.aborted) setMessage(error instanceof Error ? error.message : "WorldCover summary is unavailable.");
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
      <h2>{loading ? "Loading land-cover indicators" : "Land-cover indicators unavailable"}</h2>
      <p role={loading ? "status" : "alert"} aria-live="polite">{message}</p>
      <p>ESA WorldCover 2021 v200 is historical modelled classification. No class proportions are estimated in the browser.</p>
      <button type="button" className="button button--secondary" disabled={loading} onClick={() => setRetryKey(value => value + 1)}>Retry WorldCover report</button>
    </section>;
  }

  const classes = EXPECTED_CLASSES;
  const legend = report.class_legend;
  return <section className="panel spatial-screening-workbench">
    <div className="spatial-screening-heading">
      <div>
        <h2>Land-cover composition by planning area</h2>
        <p>ESA WorldCover 2021 v200 · 10 m nominal resolution · historical classification</p>
      </div>
      <a className="spatial-screening-export" href={`${API_BASE}/api/v1/worldcover-indicators.csv`}>
        <Download size={14}/> Export class areas
      </a>
    </div>
    <div className="spatial-screening-status">
      <ShieldCheck size={15}/>
      <span>{report.area_count} planning areas · review required · fractions use valid classified area</span>
    </div>
    <label className="spatial-screening-search">
      <Search size={15}/>
      <input value={query} onChange={event => setQuery(event.target.value)} placeholder="Filter by planning-area ID" aria-label="Filter WorldCover planning areas"/>
    </label>
    <div className="spatial-screening-table-wrap">
      <table className="spatial-screening-table">
        <thead><tr>
          <th>Area ID</th>
          {classes.map(code => <th key={code}>{legend[code]} (%)</th>)}
          <th>Valid pixels (%)</th>
          <th>Valid area (km²)</th>
          <th>Pixel support</th>
          <th>Status</th>
        </tr></thead>
        <tbody>{filtered.map(({record, id}) => <tr key={id}>
          <td>{id}</td>
          {classes.map(code => {
            const fraction = record.class_fraction[code];
            return <td key={code}>{fraction === null ? "Not available" : formatNumber(fraction * 100)}%</td>;
          })}
          <td>{record.valid_pixel_fraction === null ? "Not available" : `${formatNumber(record.valid_pixel_fraction * 100)}%`}</td>
          <td>{formatNumber(record.valid_classified_area_km2, 3)}</td>
          <td>{formatNumber(record.valid_pixel_count, 0)} / {formatNumber(record.polygon_pixel_count, 0)}</td>
          <td>{record.status.replaceAll("_", " ")}</td>
        </tr>)}</tbody>
      </table>
      {filtered.length === 0 && <p className="spatial-screening-empty">No planning-area identifiers match your filter.</p>}
    </div>
    <div className="spatial-screening-limitations">
      <strong>Interpretation limits</strong>
      <p>{report.limitations.join(" ")}</p>
      <p>Class proportions are not current field observations, canopy cover, building condition, shade or measured cooling. The provisional planning polygons are not confirmed NSO census wards.</p>
    </div>
  </section>;
}
