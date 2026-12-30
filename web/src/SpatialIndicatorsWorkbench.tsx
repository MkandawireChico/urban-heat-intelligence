import { useEffect, useMemo, useState } from "react";
import { AlertCircle, Download, Search, ShieldCheck } from "lucide-react";
import BoundaryMap from "./BoundaryMap";
import OSMContextIndicators from "./OSMContextIndicators";
import WorldCoverIndicatorsWorkbench from "./WorldCoverIndicatorsWorkbench";
import VegetationIndicatorsWorkbench from "./VegetationIndicatorsWorkbench";
import CrossIndicatorEvidenceAlignment from "./CrossIndicatorEvidenceAlignment";

type ScreeningRecord = {
  record_status?: string;
  population_estimate_people?: number | null;
  population_valid_fraction?: number | null;
  population_weighted_lst_celsius?: number | null;
  represented_population_people?: number | null;
  population_support_fraction?: number | null;
  lst_mean_celsius?: number | null;
  lst_median_celsius?: number | null;
  lst_p10_celsius?: number | null;
  lst_p90_celsius?: number | null;
  lst_valid_fraction?: number | null;
  [key: string]: unknown;
};
type ReadinessArea = {
  area_id: string;
  status: string;
  grid_cells: number;
  population_valid_cells: number;
  population_valid_cell_fraction?: number | null;
  lst_valid_cells: number;
  lst_valid_cell_fraction?: number | null;
  lst_cells_with_valid_source_support?: number;
  mean_lst_source_valid_fraction?: number | null;
  reason?: string;
};
type ReadinessAssessment = {
  overall_status: string;
  exact_grid_compatibility: Record<string, boolean>;
  boundary_crs: string;
  area_count: number;
  areas: ReadinessArea[];
  limitations: string[];
};
type ScreeningPayload = {
  record_type: "planning_area_analytical_screening_dataset";
  geographic_unit: "planning_area";
  ward_equivalence_confirmed: false;
  schema_version: string;
  overall_status: "ready_for_review" | "review_required" | "hold";
  area_count: number;
  area_id_field: string;
  grid: Record<string, unknown>;
  provenance: Record<string, string>;
  readiness_assessment?: ReadinessAssessment | null;
  records: ScreeningRecord[];
  limitations: string[];
};

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

export function validateScreeningPayload(value: unknown): ScreeningPayload {
  if (typeof value !== "object" || value === null) {
    throw new Error("Analytical screening API returned an invalid response.");
  }
  const payload = value as Record<string, unknown>;
  if (
    payload.record_type !== "planning_area_analytical_screening_dataset" ||
    payload.geographic_unit !== "planning_area" ||
    payload.ward_equivalence_confirmed !== false ||
    typeof payload.schema_version !== "string" ||
    !["ready_for_review", "review_required", "hold"].includes(String(payload.overall_status)) ||
    typeof payload.area_id_field !== "string" || !payload.area_id_field.trim() ||
    !Number.isInteger(payload.area_count) || (payload.area_count as number) < 1 ||
    !Array.isArray(payload.records) ||
    payload.records.length !== payload.area_count ||
    typeof payload.grid !== "object" || payload.grid === null || Array.isArray(payload.grid) ||
    typeof payload.provenance !== "object" || payload.provenance === null || Array.isArray(payload.provenance) ||
    !Array.isArray(payload.limitations) || !payload.limitations.every(item => typeof item === "string")
  ) throw new Error("Analytical screening report metadata or record count failed validation.");

  const identifiers = payload.records.map((record, index) => {
    if (typeof record !== "object" || record === null || Array.isArray(record)) {
      throw new Error(`Analytical screening record ${index + 1} is invalid.`);
    }
    const identifier = (record as Record<string, unknown>)[payload.area_id_field as string];
    if (typeof identifier !== "string" || !identifier.trim()) {
      throw new Error(`Analytical screening record ${index + 1} has no valid area identifier.`);
    }
    return identifier;
  });
  if (new Set(identifiers).size !== identifiers.length) {
    throw new Error("Analytical screening report contains duplicate planning-area identifiers.");
  }

  const provenance = payload.provenance as Record<string, unknown>;
  if (
    Object.keys(provenance).length === 0 ||
    Object.values(provenance).some(hash => typeof hash !== "string" || !/^[a-f0-9]{64}$/i.test(hash))
  ) throw new Error("Analytical screening report contains missing or invalid SHA-256 provenance values.");

  if (payload.readiness_assessment !== null && payload.readiness_assessment !== undefined) {
    const readiness = payload.readiness_assessment as Record<string, unknown>;
    if (
      typeof readiness !== "object" || Array.isArray(readiness) ||
      typeof readiness.overall_status !== "string" ||
      typeof readiness.boundary_crs !== "string" ||
      !Number.isInteger(readiness.area_count) ||
      !Array.isArray(readiness.areas) || readiness.areas.length !== readiness.area_count ||
      !Array.isArray(readiness.limitations) ||
      typeof readiness.exact_grid_compatibility !== "object" ||
      readiness.exact_grid_compatibility === null || Array.isArray(readiness.exact_grid_compatibility)
    ) throw new Error("Spatial readiness assessment failed structural validation.");
    const readinessIds = readiness.areas.map(area =>
      typeof area === "object" && area !== null ? (area as Record<string, unknown>).area_id : null
    );
    if (
      readinessIds.some(id => typeof id !== "string" || !id.trim()) ||
      new Set(readinessIds).size !== readinessIds.length
    ) throw new Error("Spatial readiness assessment contains missing or duplicate area identifiers.");
  }
  return payload as unknown as ScreeningPayload;
}

function numberText(value: unknown, digits = 0): string {
  if (typeof value !== "number" || !Number.isFinite(value)) return "Not available";
  return new Intl.NumberFormat("en", {
    maximumFractionDigits: digits,
    minimumFractionDigits: digits,
  }).format(value);
}

function temperatureText(value: unknown): string {
  return typeof value === "number" && Number.isFinite(value)
    ? `${numberText(value, 1)} °C`
    : "Not available";
}

function percentageText(value: unknown): string {
  return typeof value === "number" && Number.isFinite(value)
    ? `${numberText(value * 100, 1)}%`
    : "Not available";
}

export default function SpatialIndicatorsWorkbench({ mode }: { mode: "heat" | "population" }) {
  const [payload, setPayload] = useState<ScreeningPayload | null>(null);
  const [message, setMessage] = useState("Loading validated analytical screening records…");
  const [query, setQuery] = useState("");
  const [retryKey, setRetryKey] = useState(0);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    setLoading(true);
    setPayload(null);
    setMessage("Loading validated analytical screening records…");
    fetch(`${API_BASE}/api/v1/analytical-screening`, { signal: controller.signal })
      .then(async response => {
        if (!response.ok) {
          const detail = response.status === 503
            ? "Landsat screening is withheld. The five selected scenes provide only 0.360% raw ST_B10 support and 0.138% post-QA support across Blantyre. The ST_EMIS mask matches the missing thermal support, consistent with the documented ASTER GED emissivity gap. Heat values and population-weighted LST are unavailable; Sentinel-3 at about 1 km is broad, review-required context only."
            : response.status === 409
              ? "The report uses a different boundary version and has been withheld."
              : response.status === 422
                ? "The published report failed validation and has been withheld."
                : "The analytical screening service is unavailable.";
          throw new Error(detail);
        }
        return response.json() as Promise<ScreeningPayload>;
      })
      .then(data => { if (active) setPayload(data); })
      .catch(error => {
        if (active && !controller.signal.aborted) setMessage(error instanceof Error ? error.message : "The analytical screening service is unavailable.");
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; controller.abort(); };
  }, [retryKey]);

  const records = useMemo(() => {
    if (!payload) return [];
    return payload.records
      .map(record => ({ ...record, areaId: record[payload.area_id_field] }))
      .filter(record => typeof record.areaId === "string")
      .sort((a, b) => String(a.areaId).localeCompare(String(b.areaId)));
  }, [payload]);

  const filtered = records.filter(record =>
    String(record.areaId).toLowerCase().includes(query.trim().toLowerCase())
  );
  const withTemperature = records.filter(record =>
    typeof record.lst_mean_celsius === "number" && Number.isFinite(record.lst_mean_celsius)
  ).length;
  const withPopulation = records.filter(record =>
    typeof record.population_estimate_people === "number" && Number.isFinite(record.population_estimate_people)
  ).length;
  const withWeighted = records.filter(record =>
    typeof record.population_weighted_lst_celsius === "number" && Number.isFinite(record.population_weighted_lst_celsius)
  ).length;

  return <section className="panel spatial-screening-workbench" aria-busy={loading}>
    <div className="spatial-screening-heading">
      <div>
        <h2>{mode === "heat" ? "Surface temperature indicators" : "Population indicators"}</h2>
        <p>{mode === "heat"
          ? "Explore satellite surface-temperature patterns and supporting spatial evidence."
          : "Review modelled population estimates by provisional planning area. These estimates describe population distribution, not individual heat exposure."}</p>
      </div>
      {payload && <a className="spatial-screening-export" href={`${API_BASE}/api/v1/analytical-screening.csv`}><Download size={14}/> Export CSV</a>}
    </div>
    {!payload ? <>
      <div className="spatial-screening-state spatial-screening-state--inline" role="status" aria-live="polite">
        <AlertCircle size={19}/>
        <div><strong>{loading ? "Loading analytical screening" : "Area statistics not loaded"}</strong><p>{message}</p>
          <button type="button" className="readiness-export" disabled={loading} onClick={() => setRetryKey(current => current + 1)}>{loading ? "Loading…" : "Retry data connection"}</button>
        </div>
      </div>
      <BoundaryMap initialMetric={mode === "heat" ? "lst_mean_celsius" : "population_estimate_people"}/>
      <WorldCoverIndicatorsWorkbench/>
      <VegetationIndicatorsWorkbench/>
      <OSMContextIndicators/>
      <CrossIndicatorEvidenceAlignment/>
    </> : <>
    <div className="spatial-screening-status" role="status"><ShieldCheck size={15}/><span>{payload.area_count} areas · {payload.overall_status.replaceAll("_", " ")} · screening indicators</span></div>
    <BoundaryMap initialMetric={mode === "heat" ? "lst_mean_celsius" : "population_estimate_people"}/>
    <WorldCoverIndicatorsWorkbench/>
    <VegetationIndicatorsWorkbench/>
    <div className="spatial-screening-summary" aria-live="polite">
      <div><small>Areas in report</small><strong>{numberText(payload.area_count)}</strong></div>
      <div><small>Areas with valid LST</small><strong>{numberText(withTemperature)}</strong></div>
      <div><small>{mode === "heat" ? "Areas with population-weighted LST" : "Areas with modelled population"}</small><strong>{numberText(mode === "heat" ? withWeighted : withPopulation)}</strong></div>
    </div>
    <label className="spatial-screening-search"><Search size={15}/><input value={query} onChange={event => setQuery(event.target.value)} placeholder="Filter by area ID" aria-label="Filter areas by identifier"/></label>
    <div className="spatial-screening-table-wrap" aria-busy={!payload}>
      <table className="spatial-screening-table">
        <thead><tr>
          <th>Area ID</th>
          {mode === "heat" ? <>
            <th>Mean LST</th><th>Median LST</th><th>P10–P90</th><th>Valid coverage</th>
          </> : <>
            <th>Population estimate</th><th>Population-weighted LST</th><th>Represented population</th><th>Population support</th>
          </>}
          <th>Status</th>
        </tr></thead>
        <tbody>{filtered.map(record => <tr key={String(record.areaId)}>
          <td>{String(record.areaId)}</td>
          {mode === "heat" ? <>
            <td>{temperatureText(record.lst_mean_celsius)}</td>
            <td>{temperatureText(record.lst_median_celsius)}</td>
            <td>{record.lst_p10_celsius == null || record.lst_p90_celsius == null
              ? "Not available"
              : `${numberText(record.lst_p10_celsius, 1)}–${numberText(record.lst_p90_celsius, 1)} °C`}</td>
            <td>{percentageText(record.lst_valid_fraction)}</td>
          </> : <>
            <td>{numberText(record.population_estimate_people)}</td>
            <td>{temperatureText(record.population_weighted_lst_celsius)}</td>
            <td>{numberText(record.represented_population_people)}</td>
            <td>{percentageText(record.population_support_fraction)}</td>
          </>}
          <td><span className={`spatial-record-status spatial-record-status--${String(record.record_status ?? "unknown")}`}>{String(record.record_status ?? "Not supplied").replaceAll("_", " ")}</span></td>
        </tr>)}</tbody>
      </table>
      {filtered.length === 0 && <p className="spatial-screening-empty">No area identifiers match your filter.</p>}
    </div>
    {payload.readiness_assessment && <details className="spatial-screening-provenance">
      <summary>Spatial readiness assessment · {payload.readiness_assessment.overall_status.replaceAll("_", " ")}</summary>
      <div className="spatial-provenance-meta">
        <span>Boundary CRS: {payload.readiness_assessment.boundary_crs}</span>
        <span>Areas assessed: {payload.readiness_assessment.area_count}</span>
        {Object.entries(payload.readiness_assessment.exact_grid_compatibility).map(([name, matches]) => <span key={name}>{name.replaceAll("_", " ")}: {matches ? "Grid matches" : "Grid mismatch"}</span>)}
      </div>
      <div className="spatial-screening-table-wrap">
        <table className="spatial-screening-table">
          <thead><tr><th>Area ID</th><th>Readiness</th><th>Grid cells</th><th>Population support</th><th>LST support</th></tr></thead>
          <tbody>{payload.readiness_assessment.areas.map(area => <tr key={area.area_id}>
            <td>{area.area_id}</td>
            <td>{area.status.replaceAll("_", " ")}</td>
            <td>{numberText(area.grid_cells)}</td>
            <td>{percentageText(area.population_valid_cell_fraction)}</td>
            <td>{percentageText(area.lst_valid_cell_fraction)}</td>
          </tr>)}</tbody>
        </table>
      </div>
    </details>}
    <details className="spatial-screening-provenance">
      <summary>Report provenance and source checksums</summary>
      <div className="spatial-provenance-meta">
        <span>Schema version: {payload.schema_version}</span>
        <span>Geographic unit: planning area</span>
        <span>Area identifier: {payload.area_id_field}</span>
        <span>Ward equivalence confirmed: No</span>
      </div>
      <div className="spatial-provenance-hashes">
        {Object.entries(payload.provenance).map(([key, value]) => <div key={key}>
          <span>{key.replaceAll("_", " ")}</span>
          <code>{value}</code>
        </div>)}
      </div>
      <p>SHA-256 values identify the exact input files used during compilation. The API also compares the report boundary checksum with the active boundary file before returning the report.</p>
    </details>
    <OSMContextIndicators />
    <CrossIndicatorEvidenceAlignment />
    </>}
  </section>;
}
