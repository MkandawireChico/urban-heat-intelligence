import { useEffect, useMemo, useState } from "react";
import { AlertCircle, RefreshCw, ShieldCheck } from "lucide-react";

type SourceKey = "screening" | "worldcover" | "vegetation" | "osm";
type SourceState = {
  key: SourceKey;
  title: string;
  endpoint: string;
  status: "loading" | "available" | "unavailable" | "invalid";
  detail: string;
  areaIds: string[];
  areaIdField?: string;
  planningAreasHash?: string;
  boundaryHash?: string;
  reference: string;
};

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";
const SOURCES: Omit<SourceState, "status" | "detail" | "areaIds" | "areaIdField" | "planningAreasHash" | "boundaryHash">[] = [
  { key: "screening", title: "Landsat surface temperature and WorldPop", endpoint: "/api/v1/analytical-screening", reference: "Report-specific dates and versions" },
  { key: "worldcover", title: "ESA WorldCover land cover", endpoint: "/api/v1/worldcover-indicators", reference: "2021 · v200" },
  { key: "vegetation", title: "Sentinel-2 vegetation greenness", endpoint: "/api/v1/vegetation-indicators", reference: "Single scene · acquisition date in report" },
  { key: "osm", title: "OpenStreetMap context", endpoint: "/api/v1/osm-area-indicators", reference: "Volunteered geographic information · completeness unknown" },
];

function digest(value: unknown): string | undefined {
  return typeof value === "string" && /^[a-f0-9]{64}$/i.test(value) ? value.toLowerCase() : undefined;
}

function inspectPayload(key: SourceKey, value: unknown): Pick<SourceState, "areaIds" | "areaIdField" | "planningAreasHash" | "boundaryHash" | "detail"> {
  if (typeof value !== "object" || value === null || Array.isArray(value)) throw new Error("Response is not a JSON object.");
  const report = value as Record<string, unknown>;
  const expectedTypes: Record<SourceKey, string> = {
    screening: "planning_area_analytical_screening_dataset",
    worldcover: "esa_worldcover_planning_area_summary",
    vegetation: "sentinel2_planning_area_ndvi_summary",
    osm: "planning_area_osm_context_indicators",
  };
  const records = report.records;
  const field = report.area_id_field;
  const provenance = report.provenance;
  if (
    report.record_type !== expectedTypes[key] ||
    report.geographic_unit !== "planning_area" ||
    typeof field !== "string" || !field.trim() ||
    !Array.isArray(records) || !Number.isInteger(report.area_count) || report.area_count !== records.length ||
    typeof provenance !== "object" || provenance === null || Array.isArray(provenance)
  ) throw new Error("Report type, geography, count or provenance structure failed validation.");

  const ids = records.map((item, index) => {
    if (typeof item !== "object" || item === null || Array.isArray(item)) throw new Error(`Record ${index + 1} is invalid.`);
    const id = (item as Record<string, unknown>)[field];
    if (typeof id !== "string" || !id.trim()) throw new Error(`Record ${index + 1} has no planning-area ID.`);
    return id;
  });
  if (new Set(ids).size !== ids.length) throw new Error("Duplicate planning-area identifiers were found.");

  const source = provenance as Record<string, unknown>;
  const planningHash = digest(source.planning_areas_sha256);
  const boundaryHash = digest(key === "osm" ? source.osm_study_boundary_sha256 : source.boundary_sha256);
  if (key !== "screening" && !planningHash) throw new Error("Planning-area geometry checksum is missing or invalid.");
  if (!boundaryHash) throw new Error("Study-boundary checksum is missing or invalid.");
  return {
    areaIds: ids,
    areaIdField: field,
    planningAreasHash: planningHash,
    boundaryHash,
    detail: `${ids.length} planning areas · provenance recorded · review required`,
  };
}

export default function CrossIndicatorEvidenceAlignment() {
  const [states, setStates] = useState<SourceState[]>(SOURCES.map(source => ({
    ...source, status: "loading", detail: "Checking published report…", areaIds: [],
  })));
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    setStates(SOURCES.map(source => ({
      ...source, status: "loading", detail: "Checking published report…", areaIds: [],
    })));
    Promise.all(SOURCES.map(async source => {
      try {
        const response = await fetch(`${API_BASE}${source.endpoint}`, { signal: controller.signal });
        if (!response.ok) {
          const reason = response.status === 503 ? "No report published" :
            response.status === 409 ? "Boundary or geometry version is stale" :
            response.status === 422 ? "Report failed server validation" : `Service returned HTTP ${response.status}`;
          return { ...source, status: "unavailable" as const, detail: reason, areaIds: [] };
        }
        const checked = inspectPayload(source.key, await response.json());
        return { ...source, ...checked, status: "available" as const };
      } catch (error) {
        if (controller.signal.aborted) {
          return { ...source, status: "loading" as const, detail: "Request cancelled.", areaIds: [] };
        }
        return {
          ...source,
          status: "invalid" as const,
          detail: error instanceof Error ? error.message : "Report validation failed.",
          areaIds: [],
        };
      }
    })).then(results => { if (active) setStates(results); });
    return () => { active = false; controller.abort(); };
  }, [retry]);

  const alignment = useMemo(() => {
    const available = states.filter(item => item.status === "available");
    if (available.length < 2) return { status: "insufficient", note: "At least two published reports are required to assess cross-source alignment." };
    const geometryRegistered = available.filter(item => item.planningAreasHash);
    if (geometryRegistered.length < 2) {
      return { status: "insufficient", note: "Fewer than two available reports expose a planning-area geometry checksum. Exact cross-source matching is not established. The analytical screening report has boundary lineage but does not expose a planning-area checksum in its current schema." };
    }
    const hashes = geometryRegistered.map(item => item.planningAreasHash);
    if (new Set(hashes).size !== 1) {
      return { status: "mismatch", note: "Planning-area geometry checksums differ across reports. Cross-source area matching is withheld." };
    }
    const baseline = [...geometryRegistered[0].areaIds].sort();
    const sameIds = geometryRegistered.every(item => {
      const ids = [...item.areaIds].sort();
      return ids.length === baseline.length && ids.every((id, index) => id === baseline[index]);
    });
    if (!sameIds) return { status: "mismatch", note: "Planning-area identifiers do not match exactly across geometry-registered reports. Cross-source matching is withheld." };
    return { status: "aligned", note: `Exact planning-area identifiers and geometry checksums match across ${geometryRegistered.length} geometry-registered reports. The analytical screening report is assessed separately because its current schema exposes no planning-area checksum. This confirms join compatibility only, not scientific comparability.` };
  }, [states]);

  const availableCount = states.filter(item => item.status === "available").length;
  const loading = states.some(item => item.status === "loading");
  return <section className="panel spatial-screening-workbench" aria-busy={loading}>
    <div className="spatial-screening-heading">
      <div>
        <h2>Cross-indicator evidence alignment</h2>
        <p>Independent source availability and planning-area lineage checks</p>
      </div>
      <button type="button" className="button button--secondary" disabled={loading} onClick={() => setRetry(value => value + 1)}>
        <RefreshCw size={14}/> {loading ? "Checking evidence…" : "Refresh evidence"}
      </button>
    </div>
    <div className="spatial-screening-status">
      <ShieldCheck size={15}/>
      <span>{availableCount} of {states.length} reports available. No indicators are combined into a score.</span>
    </div>
    <div className="spatial-screening-table-wrap">
      <table className="spatial-screening-table">
        <thead><tr><th>Evidence source</th><th>Reference</th><th>Publication status</th><th>Coverage and lineage</th></tr></thead>
        <tbody>{states.map(source => <tr key={source.key}>
          <td>{source.title}</td>
          <td>{source.reference}</td>
          <td><span className={`evidence-state evidence-state--${source.status}`}>{source.status.replaceAll("_", " ")}</span></td>
          <td>{source.detail}</td>
        </tr>)}</tbody>
      </table>
    </div>
    <div className="spatial-screening-limitations">
      <strong className={`alignment-state alignment-state--${alignment.status}`}>Planning-area join assessment: {alignment.status}</strong>
      <p>{alignment.note}</p>
      <p>Landsat surface temperature, modelled population, historical land-cover classes, Sentinel-2 NDVI and OpenStreetMap features measure different things. Matching identifiers do not establish common dates, compatible resolutions, statistical association, causation or intervention effects. Missing reports and values stay unavailable, not zero. OSM feature absence is not evidence of real-world absence.</p>
    </div>
    <div className="spatial-screening-status">
      <AlertCircle size={15}/>
      <span>All datasets remain provisional planning evidence. Planning areas are not confirmed NSO census wards.</span>
    </div>
  </section>;
}
