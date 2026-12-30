import { useEffect, useMemo, useState } from "react";
import { AlertCircle, Download, Search, ShieldCheck } from "lucide-react";
import BoundaryMap from "./BoundaryMap";
import OSMContextIndicators from "./OSMContextIndicators";
import WorldCoverIndicatorsWorkbench from "./WorldCoverIndicatorsWorkbench";
import VegetationIndicatorsWorkbench from "./VegetationIndicatorsWorkbench";
import CrossIndicatorEvidenceAlignment from "./CrossIndicatorEvidenceAlignment";

type PopulationRecord = {
  ID_: string;
  worldpop_population_estimate_people: number | null;
  worldpop_population_density_people_per_km2: number | null;
  worldpop_valid_fraction: number | null;
  worldpop_data_year: number;
  worldpop_status: string;
  ndvi_oct_mean: number | null;
  ndvi_oct_status: string;
  worldcover_status: string;
  [key: string]: unknown;
};
type IntegratedPayload = {
  record_type: "blantyre_planning_area_integrated_dataset";
  geographic_unit: "planning_area";
  overall_status: "review_required";
  area_count: number;
  area_id_field: "ID_";
  records: PopulationRecord[];
  limitations: string[];
};

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

function numberText(value: unknown, digits = 0): string {
  if (typeof value !== "number" || !Number.isFinite(value)) return "Not available";
  return new Intl.NumberFormat("en", {
    maximumFractionDigits: digits,
    minimumFractionDigits: digits,
  }).format(value);
}

function percentageText(value: unknown): string {
  return typeof value === "number" && Number.isFinite(value)
    ? `${numberText(value * 100, 1)}%`
    : "Not available";
}

function validateIntegratedDataset(value: unknown): IntegratedPayload {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new Error("Integrated population dataset returned an invalid response.");
  }
  const payload = value as Record<string, unknown>;
  if (
    payload.record_type !== "blantyre_planning_area_integrated_dataset" ||
    payload.geographic_unit !== "planning_area" ||
    payload.overall_status !== "review_required" ||
    payload.area_id_field !== "ID_" ||
    !Number.isInteger(payload.area_count) ||
    (payload.area_count as number) < 1 ||
    !Array.isArray(payload.records) ||
    payload.records.length !== payload.area_count ||
    !Array.isArray(payload.limitations) ||
    !payload.limitations.every(item => typeof item === "string")
  ) throw new Error("Integrated population dataset failed metadata validation.");

  const identifiers = new Set<string>();
  for (const [index, item] of payload.records.entries()) {
    if (typeof item !== "object" || item === null || Array.isArray(item)) {
      throw new Error(`Population record ${index + 1} is invalid.`);
    }
    const record = item as Record<string, unknown>;
    if (typeof record.ID_ !== "string" || !record.ID_.trim() || identifiers.has(record.ID_)) {
      throw new Error("Population dataset contains missing or duplicate area identifiers.");
    }
    identifiers.add(record.ID_);
    for (const field of [
      "worldpop_population_estimate_people",
      "worldpop_population_density_people_per_km2",
      "worldpop_valid_fraction",
    ]) {
      const metric = record[field];
      if (metric !== null && metric !== undefined &&
        (typeof metric !== "number" || !Number.isFinite(metric) ||
          (field === "worldpop_population_estimate_people" && metric < 0) ||
          (field === "worldpop_valid_fraction" && (metric < 0 || metric > 1)))) {
        throw new Error(`Population record ${index + 1} has an invalid ${field} value.`);
      }
    }
  }
  return payload as unknown as IntegratedPayload;
}

export default function PopulationIndicatorsWorkbench() {
  const [payload, setPayload] = useState<IntegratedPayload | null>(null);
  const [message, setMessage] = useState("Loading modelled population estimates…");
  const [loading, setLoading] = useState(true);
  const [query, setQuery] = useState("");
  const [retryKey, setRetryKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    setPayload(null);
    setLoading(true);
    setMessage("Loading modelled population estimates…");
    fetch(`${API_BASE}/api/v1/integrated-dataset`, { signal: controller.signal })
      .then(async response => {
        if (!response.ok) throw new Error("The integrated population dataset is unavailable.");
        return response.json() as Promise<unknown>;
      })
      .then(value => {
        const validated = validateIntegratedDataset(value);
        if (active) setPayload(validated);
      })
      .catch(error => {
        if (active && !controller.signal.aborted) setMessage(error instanceof Error ? error.message : "The population dataset could not be loaded.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; controller.abort(); };
  }, [retryKey]);

  const records = useMemo(() => [...(payload?.records ?? [])].sort((a, b) => a.ID_.localeCompare(b.ID_)), [payload]);
  const filtered = records.filter(record => record.ID_.toLowerCase().includes(query.trim().toLowerCase()));
  const withPopulation = records.filter(record =>
    typeof record.worldpop_population_estimate_people === "number" &&
    Number.isFinite(record.worldpop_population_estimate_people)
  ).length;
  const withDensity = records.filter(record =>
    typeof record.worldpop_population_density_people_per_km2 === "number" &&
    Number.isFinite(record.worldpop_population_density_people_per_km2)
  ).length;

  return <section className="panel spatial-screening-workbench" aria-busy={loading}>
    <div className="spatial-screening-heading">
      <div><h2>Population distribution</h2><p>Review 2024 WorldPop modelled estimates and pixel support across the provisional Blantyre planning areas.</p></div>
      {payload && <a className="spatial-screening-export" href={`${API_BASE}/api/v1/integrated-dataset.csv`}><Download size={14}/> Export integrated CSV</a>}
    </div>
    {payload ? <>
      <div className="spatial-screening-status" role="status"><ShieldCheck size={15}/><span>{payload.area_count} planning areas · {payload.overall_status.replaceAll("_", " ")} · WorldPop 2024</span></div>
      <BoundaryMap initialMetric="population_estimate_people"/>
      <div className="spatial-screening-summary" aria-live="polite">
        <div><small>Source areas in dataset</small><strong>{numberText(payload.area_count)}</strong></div>
        <div><small>Areas with population estimates</small><strong>{numberText(withPopulation)}</strong></div>
        <div><small>Areas with density estimates</small><strong>{numberText(withDensity)}</strong></div>
      </div>
      <label className="spatial-screening-search"><Search size={15}/><input value={query} onChange={event => setQuery(event.target.value)} placeholder="Filter by planning-area ID" aria-label="Filter planning areas by identifier"/></label>
      <div className="spatial-screening-table-wrap">
        <table className="spatial-screening-table">
          <thead><tr><th>Planning-area ID</th><th>Modelled population</th><th>Density (people/km²)</th><th>Valid population pixels</th><th>NDVI mean · Oct 2025</th><th>Source status</th></tr></thead>
          <tbody>{filtered.map(record => <tr key={record.ID_}>
            <td>{record.ID_}</td>
            <td>{numberText(record.worldpop_population_estimate_people)}</td>
            <td>{numberText(record.worldpop_population_density_people_per_km2, 1)}</td>
            <td>{percentageText(record.worldpop_valid_fraction)}</td>
            <td>{numberText(record.ndvi_oct_mean, 3)}</td>
            <td><span className="spatial-record-status spatial-record-status--review_required">{String(record.worldpop_status ?? "review_required").replaceAll("_", " ")}</span></td>
          </tr>)}</tbody>
        </table>
        {filtered.length === 0 && <p className="spatial-screening-empty">No planning-area identifiers match your filter.</p>}
      </div>
    </> : loading ? <div className="spatial-screening-state spatial-screening-state--inline" role="status" aria-live="polite">
      <div><strong>Loading population data</strong><p>{message}</p></div>
    </div> : <div className="spatial-screening-state spatial-screening-state--inline" role="alert">
      <AlertCircle size={19}/><div><strong>Population data not loaded</strong><p>{message}</p><button type="button" className="readiness-export" onClick={() => setRetryKey(current => current + 1)}>Retry data connection</button></div>
    </div>}
    <p className="map-indicator-caveat">WorldPop values are modelled 2024 estimates, not census counts. Population pixel support varies by planning area. These 2018 source polygons are provisional and are not confirmed NSO census wards. The table does not report individual exposure or population-weighted heat.</p>
    <WorldCoverIndicatorsWorkbench/>
    <VegetationIndicatorsWorkbench/>
    <OSMContextIndicators/>
    <CrossIndicatorEvidenceAlignment/>
  </section>;
}
